# Run in Windows PowerShell, including from WSL via powershell.exe -File.
# The existing mo2-lock.ps1 owns the lease. Never acquire/release it silently.
[CmdletBinding()]
param(
    [ValidateSet('Paths','Status','Start','Probe','Input')][string]$Action = 'Status',
    [string]$Profile,
    [string]$LockId,
    [int]$Mo2ProcessId,
    [string]$ExpectedGame,
    [switch]$Readiness,
    [string]$InputJson,
    [string]$Root = $env:SPS_MO2_ROOT
)
$ErrorActionPreference = 'Stop'
$pathFile = Join-Path $env:USERPROFILE '.codex-skills\paths.json'
$local = if ([IO.File]::Exists($pathFile)) {
    Get-Content -LiteralPath $pathFile -Raw -Encoding UTF8 | ConvertFrom-Json
}
if (!$Root) { $Root = $local.mo2_root }
if ($Root -notmatch '^[a-zA-Z]:[\\/]') { throw 'Specify an absolute Windows MO2 directory with -Root or configure paths.json.' }
$root = [IO.Path]::GetFullPath($Root).TrimEnd('\')
if ($root.Length -le 2) { throw 'Use the MO2 folder, not a drive root.' }
$lockTool = Join-Path $root 'TOOLS\mo2-lock.ps1'
$mo = Join-Path $root 'ModOrganizer.exe'
$bridge = Join-Path $root 'TOOLS\devbench-bridge\devbench-bridge.exe'
$state = Join-Path $env:LOCALAPPDATA 'devbench\se\runtime.json'
if ($Action -eq 'Paths') {
    [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
    $suggested = if ($root -eq $local.mo2_root) { $local.test_profile }
    [ordered]@{mo2_root=$root; lock=$lockTool; bridge=$bridge; test_profile=$suggested} | ConvertTo-Json -Compress
    exit 0
}
if (![IO.File]::Exists($lockTool)) { throw 'Shared TOOLS\mo2-lock.ps1 is missing. Stop before testing.' }

function Get-SharedStatus {
    $s = & $lockTool status | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0 -or $s.exit -ne 0) { throw 'Cannot read shared MO2 lock.' }
    return $s
}
function Assert-Lease {
    $s = Get-SharedStatus
    if (-not $LockId -or -not $s.locked -or $s.expired -or $s.lock.id -ne $LockId) {
        throw 'Need the unexpired lease acquired by this session.'
    }
    if (-not $Profile -or $Profile -ne $s.lock.profile -or
        $Profile -in @('.','..') -or $Profile.IndexOfAny([IO.Path]::GetInvalidFileNameChars()) -ge 0) {
        throw 'Supply the exact profile recorded at acquire.'
    }
    return $s.lock
}
function Get-GameProcesses {
    Get-Process -Name SkyrimSE,skse64_loader,ModOrganizer -ErrorAction SilentlyContinue |
        Select-Object ProcessName,Id
}
function Write-Check($fields) {
    if ($Action -eq 'Input' -and $fields.status -in @('waiting-for-game','waiting-for-current-runtime','waiting-for-listener','unverified-launch')) {
        throw "No input sent. Game state is $($fields.status)."
    }
    $fields | ConvertTo-Json -Depth 10 -Compress
}
function Test-LaunchLog($Manager, $Game) {
    # A later game at the same path may have been started by another player.
    # Require the first Skyrim process in this MO2 instance's own USVFS log.
    $logs = Get-ChildItem -LiteralPath (Join-Path $root 'logs') -File -Filter 'usvfs-*.log' |
        Where-Object { $_.CreationTime -ge $Manager.CreationDate -and $_.CreationTime -le $Game.StartTime } |
        Sort-Object CreationTime
    foreach ($file in $logs) {
        $lines = @(Get-Content -LiteralPath $file.FullName -Encoding UTF8 -TotalCount 1024)
        if (-not $lines.Count -or $lines[0] -notmatch ('initialized in process {0}$' -f $Manager.ProcessId)) { continue }
        $prefix = [regex]::Escape($Game.Path + ':')
        foreach ($line in $lines) {
            if ($line -match ($prefix + '([0-9]+)\b')) {
                if ([int]$Matches[1] -ne $Game.Id) { throw 'Different game in the original MO2 launch log.' }
                return $true
            }
        }
        return $false
    }
    return $false
}

if ($Action -eq 'Status') {
    $s = Get-SharedStatus
    Write-Check ([ordered]@{
        locked = $s.locked; expired = $s.expired; owner = $s.lock.owner
        profile = $s.lock.profile; expiresLocal = $s.lock.expiresLocal
        running = @(Get-GameProcesses); bridgePresent = [IO.File]::Exists($bridge)
    })
    exit 0
}

if ($Action -eq 'Input') {
    if (!$ExpectedGame -or !$InputJson) { throw 'Input requires the game stamp and -InputJson (use stdin for redirected JSON).' }
    if ($InputJson -eq 'stdin') {
        if (![Console]::IsInputRedirected) { throw 'Redirect JSON on stdin.' }
        $InputJson = [Console]::In.ReadToEnd()
    }
    $command = $InputJson | ConvertFrom-Json
    if ($command -is [array] -or $command.action -isnot [string]) { throw 'Expected one SPS input command.' }
    # Use the exact object checked below, even if the source had duplicate property names.
    $InputJson = $command | ConvertTo-Json -Depth 10 -Compress
} elseif ($InputJson) { throw 'Use Input with -InputJson.' }
$lease = Assert-Lease
if ($Action -eq 'Start') {
    if ($ExpectedGame -or $Mo2ProcessId -or $Readiness) { throw 'Probe parameters supplied to Start.' }
    $modlist = Join-Path $root "profiles\$Profile\modlist.txt"
    # MO2 folder names are user-defined. Check the actual file under each enabled mod.
    $invalid = [IO.Path]::GetInvalidFileNameChars()
    $providers = @(foreach ($line in [IO.File]::ReadLines($modlist)) {
        if (!$line.StartsWith('+') -or $line.Length -lt 2) { continue }
        $name = $line.Substring(1)
        if ($name.IndexOfAny($invalid) -ge 0 -or $name.EndsWith('.') -or $name.EndsWith(' ')) { continue }
        $candidate = [IO.Path]::Combine($root, 'mods', $name, 'SKSE\Plugins\devbench.dll')
        if ([IO.File]::Exists($candidate)) { $candidate }
    })
    if ($providers.Count -ne 1) {
        throw "Expected one enabled DevBench in this profile. Found $($providers.Count) providers of SKSE\Plugins\devbench.dll."
    }
    $dll = $providers[0]
    foreach ($f in @($mo,$bridge,$dll)) {
        if (-not [IO.File]::Exists($f)) { throw "File missing: $f" }
    }
    $target = '"{0}" -p "{1}" "moshortcut://:SKSE"' -f $mo,$Profile
    $null = Assert-Lease
    if (@(Get-GameProcesses).Count) { throw 'MO2 or the game is running. Do not hand off a launch.' }
    $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
        CommandLine = $target; CurrentDirectory = $root
    }
    if ($r.ReturnValue -ne 0) { throw "MO2 creation failed: $($r.ReturnValue)" }
    Write-Check ([ordered]@{profile=$Profile; mo2ProcessId=$r.ProcessId; status='launched'})
    exit 0
}

# Probe only the instance started by the caller. A port number alone is not ownership.
if ($Mo2ProcessId -le 0) { throw 'Pass the MO2 process ID returned by Start.' }
$manager = Get-CimInstance -ClassName Win32_Process -Filter "ProcessId=$Mo2ProcessId"
if (-not $manager -or $manager.ExecutablePath -ne $mo -or
    -not $manager.CommandLine.Contains(('-p "{0}"' -f $Profile)) -or
    ([DateTimeOffset]$manager.CreationDate).ToUnixTimeSeconds() -lt $lease.startedUnix) {
    throw 'MO2 process, launch time or profile does not match the lease.'
}
$games = @(Get-Process -Name SkyrimSE -ErrorAction SilentlyContinue)
if (-not $games.Count) {
    if ($ExpectedGame) { throw 'The original game is no longer running.' }
    Write-Check @{status='waiting-for-game'}; exit 0
}
if ($games.Count -ne 1 -or $games[0].Path -ne (Join-Path $root 'Stock Game\SkyrimSE.exe') -or
    $games[0].StartTime -lt $manager.CreationDate) { throw 'Cannot verify the Skyrim process.' }
$game = $games[0]
$stamp = '{0}-{1}-{2}' -f $manager.CreationDate.ToUniversalTime().Ticks,$game.Id,$game.StartTime.ToUniversalTime().Ticks
if ($ExpectedGame -and $stamp -cne $ExpectedGame) { throw 'Game instance changed. Stop before sending a command.' }
if (-not (Test-LaunchLog $manager $game)) {
    Write-Check @{status='unverified-launch'; gameProcessId=$game.Id}; exit 0
}
if (-not [IO.File]::Exists($state) -or [IO.File]::GetLastWriteTime($state) -lt $game.StartTime) {
    Write-Check @{status='waiting-for-current-runtime'; gameProcessId=$game.Id}; exit 0
}
$port = [int](Get-Content -LiteralPath $state -Raw -Encoding UTF8 | ConvertFrom-Json).port
if ($port -lt 1 -or $port -gt 65535) { throw 'Invalid port in runtime.json.' }
$listener = @(Get-NetTCPConnection -State Listen -LocalAddress 127.0.0.1 -LocalPort $port -ErrorAction SilentlyContinue)
if (-not $listener.Count) { Write-Check @{status='waiting-for-listener'; gameProcessId=$game.Id}; exit 0 }
if ($listener.Count -ne 1 -or $listener[0].OwningProcess -ne $game.Id) { throw 'Different process owns this port.' }
function Invoke-GameRequest([string]$Route, [string]$Body, [int]$TimeoutMs=5000) {
    $req = [System.Net.WebRequest]::Create("http://127.0.0.1:$port/api/$Route")
    $req.Proxy = $null
    $req.AllowAutoRedirect = $false
    $req.Timeout = $TimeoutMs
    $req.ReadWriteTimeout = $TimeoutMs
    if ($Body) {
        $req.Method = 'POST'
        $req.ContentType = 'application/json'
        $bytes = [Text.Encoding]::UTF8.GetBytes($Body)
        $req.ContentLength = $bytes.Length
        $stream = $req.GetRequestStream()
        try { $stream.Write($bytes,0,$bytes.Length) } finally { $stream.Dispose() }
    }
    $response = $req.GetResponse()
    try {
        if ([int]$response.StatusCode -ne 200) { throw "Unexpected status from $Route" }
        $reader = [IO.StreamReader]::new($response.GetResponseStream())
        try { return ($reader.ReadToEnd() | ConvertFrom-Json) } finally { $reader.Dispose() }
    } finally { $response.Dispose() }
}
$health = Invoke-GameRequest 'health'
if ($health.ok -ne $true -or $health.pid -ne $game.Id -or $health.exe -ne 'SkyrimSE.exe') {
    throw 'Invalid game health response.'
}
$report = [ordered]@{
    status='connected'; profile=$Profile; mo2ProcessId=$Mo2ProcessId; gameProcessId=$game.Id
    gameStamp=$stamp; port=$port; health=$health
}
if ($Readiness -or $Action -eq 'Input') {
    try {
        $menu = Invoke-GameRequest 'tool/menu' '{"action":"list"}'
        if ($null -eq $menu.openMenus) { throw 'Menu response incomplete.' }
        $report.openMenus = @($menu.openMenus)
        $report.atMainMenu = ($menu.openMenus -contains 'Main Menu' -and
            $menu.openMenus -notcontains 'Loading Menu' -and $menu.messageBoxOpen -eq $false)
        $report.messageBoxOpen = $menu.messageBoxOpen
    } catch { $report.menuError = $_.Exception.Message }
    $report.controlsReady = $false
    try {
        $sps = Invoke-GameRequest 'tool/sps_input' '{"action":"capabilities"}'
        if ($sps.ok -ne $true -or $sps.pid -ne $game.Id -or $sps.contract -ne 1) { throw 'Unexpected SPS Controls response.' }
        $report.controlsVersion = $sps.version
        $report.controlsRuntime = $sps.runtime
        $report.controlsReadiness = $sps.readiness
        $report.controlsHost = $sps.devbenchBuild
        $report.controlsReady = ($sps.ready -eq $true -and $sps.busy -eq $false)
        $report.controlsHeld = @($sps.held)
    } catch { $report.controlsError = $_.Exception.Message }
    if ($Action -eq 'Input') {
        if ($report.controlsError) { throw $report.controlsError }
        if ($command.action -ceq 'capabilities') { Write-Check $sps; exit 0 }
        if (($command.action -cne 'releaseAll' -and !$report.controlsReady) -or $sps.ready -ne $true -or
            $sps.actions -cnotcontains $command.action) { throw 'SPS input unavailable, busy or unsupported.' }
        if ($command.action -cnotin @('status','releaseAll','up') -and
            ($report.menuError -or $report.messageBoxOpen -ne $false -or $report.openMenus -contains 'Loading Menu')) {
            throw 'Check menus, loading and open dialogs before input.'
        }
        $null = Assert-Lease
        if ($lease.expiresUnix -lt [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()+25) { throw 'Renew the lease first.' }
        $fresh = Invoke-GameRequest 'health'
        if ($fresh.ok -ne $true -or $fresh.pid -ne $game.Id -or $game.HasExited) { throw 'Game changed.' }
        $answer = Invoke-GameRequest 'tool/sps_input' $InputJson 22000
        Write-Check $answer
        if ($answer.ok -ne $true -or $answer.pid -ne $game.Id) { exit 1 }
        exit 0
    }
    try {
        $caps = Invoke-GameRequest 'tool/input' '{"action":"capabilities"}'
        $kbd = Invoke-GameRequest 'tool/input' '{"action":"status","device":"keyboard"}'
        if ($null -eq $kbd.ready -or $null -eq $caps.capabilities.keyboard.ready) { throw 'Input response incomplete.' }
        $report.keyboardAvailable = $caps.capabilities.keyboard.available
        $report.keyboardReady = ($report.keyboardAvailable -eq $true -and
            $caps.capabilities.keyboard.ready -eq $true -and $kbd.ready -eq $true)
    } catch { $report.keyboardError = $_.Exception.Message }
    $report.inputTool = if ($report.controlsReady) { 'sps_input' } elseif ($report.keyboardReady) { 'input' } else { $null }
    $report.inputReady = [bool]$report.inputTool
}
Write-Check $report
