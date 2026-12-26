<#
Shared lock for the MO2 instance containing this TOOLS directory and the game it launches.

Several sessions (and the user, by hand) use one MO2 instance. MO2 runs once: a second launch is handed to the
instance already running, with its profile. Before a session launches MO2 or the game, or temporarily changes a
profile, an INI or a mod file for a test, it takes this lock; it releases the lock after the game and MO2 have exited
and its temporary changes are undone. The lock is advisory: only tools that call this script honour it.

Claude and Codex line up for the game in one queue. Take a turn first, then acquire. Do not wait for the lock itself:
a watcher that grabs a freed lock blocks the session whose turn has come. An owner whose name starts with "Codex"
must pass the turn's ticket id; other owners may. Such a lock can be renewed only during that turn or a later one taken
with --mo2-id. No lock can be renewed once it has expired and another session has the turn. Rules: %USERPROFILE%\.claude\skills\pc-queue\SKILL.md
  python "$HOME\.claude\skills\pc-queue\scripts\pcq.py" take --game --minutes 30 --name <what>

  mo2-lock.ps1 acquire -Owner <session or tool> -Purpose <what> [-Profile <name>] [-LeaseMinutes 30] [-Turn <ticket id>]
  mo2-lock.ps1 renew -Id <id> [-LeaseMinutes 30]
  mo2-lock.ps1 add-change -Id <id> -Path <changed file> -Backup <backup copy> [-Note <text>]
  mo2-lock.ps1 release -Id <id> [-Restored]
  mo2-lock.ps1 status

Each prints one JSON line. Exit codes:
  0 done, 2 bad arguments,
  3 held by another owner (or expired while the game still runs),
  4 the game or MO2 runs without a lock (treat it as the user playing; do not touch it),
  5 an expired lock lists changes that may not be undone (show them to the user),
  6 the id is not the lock's, 7 the game or MO2 still runs (close it before release),
  8 release without -Restored while changes are listed,
  9 no running game turn in the queue (acquire: take one first; renew: finish and release).
#>
param(
    [Parameter(Position = 0)][string]$Action = 'status',
    [string]$Owner,
    [string]$Purpose,
    [string]$Profile = '',
    [int]$LeaseMinutes = 30,
    [string]$Id,
    [string]$Path,
    [string]$Backup,
    [string]$Note = '',
    [string]$Turn,
    [switch]$Restored,
    [string]$LockPath,
    [string[]]$ProcessNames = @('SkyrimSE', 'skse64_loader', 'ModOrganizer')
)
$ErrorActionPreference = 'Stop'
if (!$LockPath) { $LockPath = Join-Path (Split-Path -Parent $PSScriptRoot) '.mo2-lock.json' }
$utf8 = New-Object System.Text.UTF8Encoding($false)

function Out-Result([int]$code, [hashtable]$fields) {
    $fields.exit = $code
    Write-Output ($fields | ConvertTo-Json -Compress -Depth 6)
    exit $code
}

function Get-Running {
    @(Get-Process -Name $ProcessNames -ErrorAction SilentlyContinue | ForEach-Object { "$($_.ProcessName):$($_.Id)" })
}

function Read-Lock {
    if (-not [IO.File]::Exists($LockPath)) { return $null }
    $text = [IO.File]::ReadAllText($LockPath, $utf8)
    if ([string]::IsNullOrWhiteSpace($text)) { return $null }
    $text | ConvertFrom-Json
}

# Times are kept as Unix seconds for the logic: PowerShell 7's ConvertFrom-Json turns ISO date strings into DateTime
# values, whose culture and kind would make a round trip unreliable. The *Local strings are for people only.
function Get-Now { [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() }
function Get-Time { ([datetime]::UtcNow - [datetime]'1970-01-01').TotalSeconds }  # with fractions, as the queue compares
function Format-Local([long]$unix) { [DateTimeOffset]::FromUnixTimeSeconds($unix).ToLocalTime().ToString('yyyy-MM-dd HH:mm:ss zzz') }

function Test-Expired($lock) {
    [long]$lock.expiresUnix -le (Get-Time)
}

function Invoke-WhenFree([scriptblock]$change, $seconds = 2) {
    # Every waiting queue process reads the lock every few seconds, and Windows refuses to replace a file while it is read.
    $end = (Get-Time) + $seconds
    while ($true) {
        try { return & $change } catch [IO.IOException] { if ((Get-Time) -ge $end) { throw } }
        Start-Sleep -Milliseconds 20
    }
}

$queueState = $env:PCQ_STATE
if (-not $queueState) { $queueState = Join-Path $env:USERPROFILE '.claude\pc-queue' }

function Enter-Queue {
    # pcq.py starts a turn only while it holds this byte (queue_lock). Without it, a turn could start between our check and write.
    if (-not [IO.Directory]::Exists($queueState)) { return }
    $gate = [IO.File]::Open((Join-Path $queueState 'queue.lock'), [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite,
        [IO.FileShare]'ReadWrite, Delete')
    try { Invoke-WhenFree { $gate.Lock(0, 1) } 10 } catch { $gate.Dispose(); throw }
    $gate
}

function Read-Ticket($file) {
    if (-not [IO.File]::Exists($file)) { return }
    try {
        # The queue keeps the ticket open for writing.
        $stream = Invoke-WhenFree { [IO.File]::Open($file, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]'ReadWrite, Delete') }
    } catch { return [pscustomobject]@{ unread = $true } }
    try {
        $ticket = (New-Object IO.StreamReader($stream, $utf8)).ReadToEnd() | ConvertFrom-Json
        $over = $ticket.ended -or ($ticket.until -and $ticket.until -le (Get-Time))
        if ($ticket.started -and -not $over -and -not $ticket.until) {
            # A run ticket has no end time. Its process locks this byte (ALIVE_BYTE in pcq.py) for as long as it lives.
            try { $stream.Lock(1GB, 1); $over = $true } catch [IO.IOException] { }
        }
        $ticket | Add-Member over ([bool]$over) -PassThru
    } catch { } finally { $stream.Dispose() }
}

function Get-TurnProblem {
    if (-not [IO.File]::Exists((Join-Path $env:USERPROFILE '.claude\skills\pc-queue\SKILL.md'))) { return }  # no queue here
    if (-not $Turn -and $env:PCQ_HELD) {  # inside pcq.py run
        $outer = $env:PCQ_HELD | ConvertFrom-Json
        if ($outer.game -and -not $outer.id) { return }  # a queue version that does not pass the ticket id
        $script:Turn = $outer.id
    }
    if (-not $Turn) { return 'take a game turn in the queue first' }
    if ($Turn -notmatch '^[0-9a-f]{6}$') { return 'not a ticket id' }
    $ticket = Read-Ticket (Join-Path $queueState "$Turn.ticket")
    if (-not $ticket) { return 'no such ticket' }
    if ($ticket.unread) { return 'the ticket cannot be read' }
    if (-not $ticket.need.game) { return 'the ticket is not for the game' }
    if (-not $ticket.started) { return 'the ticket is still waiting for its turn' }
    if ($ticket.over) { return 'the turn is over' }
}

function Get-RenewProblem($lock) {
    if (-not [IO.Directory]::Exists($queueState)) { return }
    if ($lock.turn) { $problem = 'the turn is over' } elseif (Test-Expired $lock) { $problem = '' } else { return }
    foreach ($file in [IO.Directory]::GetFiles($queueState, '*.ticket')) {
        $ticket = Read-Ticket $file
        if ($ticket.unread) { $problem = 'a queue ticket cannot be read'; continue }
        if (-not $ticket.need.game -or -not $ticket.started -or $ticket.over) { continue }
        if ([IO.Path]::GetFileNameWithoutExtension($file) -eq $lock.turn -or $ticket.need.mo2 -eq $lock.id) { return }  # its own turn
        # The queue starts no other game while a lock is valid, so a turn that began later belongs to the next session.
        if ($ticket.started -ge $lock.expiresUnix) { $problem = 'the lock expired and another session has the game turn' }
    }
    $problem
}

function Write-LockAtomic($lock) {
    # Replace in one step so a reader never sees a half-written lock.
    $temp = "$LockPath.$PID.tmp"
    [IO.File]::WriteAllText($temp, ($lock | ConvertTo-Json -Depth 6), $utf8)
    # [NullString]::Value: PowerShell would pass $null to a string parameter as "", an invalid backup path.
    try { Invoke-WhenFree { [IO.File]::Replace($temp, $LockPath, [NullString]::Value) } } finally { [IO.File]::Delete($temp) }
}

function Get-OwnedLock {
    if (-not $Id) { Out-Result 2 @{ error = '-Id is required' } }
    $lock = Read-Lock
    if (-not $lock) { Out-Result 6 @{ error = 'no lock'; id = $Id } }
    if ($lock.id -ne $Id) { Out-Result 6 @{ error = 'the lock belongs to another id'; lock = $lock } }
    $lock
}

# One call at a time per lock path: a read followed by a move or a write (taking over an expired lock, renew,
# add-change) must not interleave with another caller's, or a fresh lock could be moved away as stale.
$pathKey = [IO.Path]::GetFullPath($LockPath).ToUpperInvariant()
$sha = [Security.Cryptography.SHA256]::Create()
$hash = [BitConverter]::ToString($sha.ComputeHash($utf8.GetBytes($pathKey))).Replace('-', '').Substring(0, 16)
$sha.Dispose()
$mutex = New-Object System.Threading.Mutex($false, "Global\mo2-lock-$hash")
$held = $false
try { $held = $mutex.WaitOne(15000) } catch [System.Threading.AbandonedMutexException] { $held = $true }
if (-not $held) { $mutex.Dispose(); Out-Result 3 @{ error = 'another mo2-lock call is still running' } }
try {
if ($Action -in 'acquire', 'renew') { $queue = Enter-Queue }
switch ($Action.ToLowerInvariant()) {
    'status' {
        $lock = Read-Lock
        $expired = $false
        if ($lock) { $expired = Test-Expired $lock }
        Out-Result 0 @{ locked = [bool]$lock; expired = $expired; lock = $lock; running = (Get-Running) }
    }
    'acquire' {
        if (-not $Owner -or -not $Purpose) { Out-Result 2 @{ error = '-Owner and -Purpose are required' } }
        if ($Turn -or $Owner -like 'Codex*') {
            $problem = Get-TurnProblem
            if ($problem) {
                Out-Result 9 @{ error = $problem; turn = $Turn
                    next = 'If you hold a game turn, acquire with -Turn and its ticket id (pcq.py status lists them). Otherwise run ' +
                        'python "$HOME\.claude\skills\pc-queue\scripts\pcq.py" take --game --minutes 30 --name DevBench' +
                        ' to wait for a turn; it prints the id. Do not watch the lock file.' }
            }
        }
        $running = Get-Running
        $lock = Read-Lock
        if ($lock) {
            if (-not (Test-Expired $lock)) { Out-Result 3 @{ error = 'held'; lock = $lock; running = $running } }
            if ($running.Count) { Out-Result 3 @{ error = 'expired, but the game or MO2 still runs'; lock = $lock; running = $running } }
            if (@($lock.changes).Count) { Out-Result 5 @{ error = 'expired lock lists changes that may not be undone'; lock = $lock } }
            $stale = [IO.Path]::Combine([IO.Path]::GetDirectoryName($LockPath),
                '.mo2-lock.stale-' + [datetime]::UtcNow.ToString('yyyyMMddHHmmss') + '.json')
            Invoke-WhenFree { [IO.File]::Move($LockPath, $stale) }
        } elseif ($running.Count) {
            Out-Result 4 @{ error = 'the game or MO2 runs without a lock (the user may be playing)'; running = $running }
        }
        $now = Get-Now
        $expires = $now + 60 * $LeaseMinutes
        $new = [ordered]@{
            id = [guid]::NewGuid().ToString('N').Substring(0, 12)
            owner = $Owner; purpose = $Purpose; profile = $Profile
            startedUnix = $now; expiresUnix = $expires
            startedLocal = (Format-Local $now); expiresLocal = (Format-Local $expires)
            changes = @()
        }
        if ($Turn) { $new.turn = $Turn }
        $bytes = $utf8.GetBytes(($new | ConvertTo-Json -Depth 6))
        try {
            # CreateNew fails when another caller created the lock first, so only one acquire wins.
            $stream = [IO.File]::Open($LockPath, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
        } catch [System.IO.IOException] {
            Out-Result 3 @{ error = 'held (lost the race)'; lock = (Read-Lock) }
        }
        try { $stream.Write($bytes, 0, $bytes.Length) } finally { $stream.Dispose() }
        Out-Result 0 @{ acquired = $true; lock = $new }
    }
    'renew' {
        $lock = Get-OwnedLock
        $problem = Get-RenewProblem $lock
        if ($problem) {
            Out-Result 9 @{ error = $problem; lock = $lock
                next = 'Close the game and MO2, undo the listed changes and release this lock. Then take a new turn.' }
        }
        $lock.expiresUnix = (Get-Now) + 60 * $LeaseMinutes
        $lock.expiresLocal = Format-Local $lock.expiresUnix
        Write-LockAtomic $lock
        Out-Result 0 @{ renewed = $true; lock = $lock }
    }
    'add-change' {
        if (-not $Path -or -not $Backup) { Out-Result 2 @{ error = '-Path and -Backup are required' } }
        $lock = Get-OwnedLock
        $changes = @($lock.changes) + @([ordered]@{ path = $Path; backup = $Backup; note = $Note; atLocal = (Format-Local (Get-Now)) })
        $lock.changes = $changes
        Write-LockAtomic $lock
        Out-Result 0 @{ added = $true; lock = $lock }
    }
    'release' {
        $lock = Get-OwnedLock
        $running = Get-Running
        if ($running.Count) { Out-Result 7 @{ error = 'close the game and MO2 first'; running = $running } }
        if (@($lock.changes).Count -and -not $Restored) {
            Out-Result 8 @{ error = 'undo the listed changes, then release with -Restored'; changes = $lock.changes }
        }
        Invoke-WhenFree { [IO.File]::Delete($LockPath) }
        Out-Result 0 @{ released = $true; id = $Id }
    }
    default { Out-Result 2 @{ error = "unknown action '$Action' (acquire, renew, add-change, release, status)" } }
}
} finally {
    if ($queue) { $queue.Dispose() }
    $mutex.ReleaseMutex()
    $mutex.Dispose()
}
