# Optional. Extract verified packages to a fresh profile without launching the game.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Bundle,
    [string]$HomeRoot = $HOME,
    [switch]$InstallTools
)
$ErrorActionPreference = 'Stop'
$Bundle = (Resolve-Path -LiteralPath $Bundle).ProviderPath
$HomeRoot = [IO.Path]::GetFullPath($HomeRoot)
& python.exe -B -X utf8 (Join-Path $PSScriptRoot 'fetch-deps.py') $Bundle --check
if ($LASTEXITCODE) { throw "Package validation failed." }
$packages = Join-Path $Bundle 'packages'
$house = Join-Path $packages 'houseCARL-2.1.2.zip'
$ghidra = Join-Path $packages 'GhidraMCP-release-2-0.zip'
$tools = Join-Path $Bundle 'staged'
$seven = Get-Command 7z.exe -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Source
if (!$seven) { $seven = Join-Path $env:ProgramFiles '7-Zip\7z.exe' }
$dest = Join-Path $tools 'TOOLS'
$bridge = Join-Path $dest 'devbench-bridge\devbench-bridge.exe'
if (!(Test-Path -LiteralPath $bridge)) {
    if (!(Test-Path -LiteralPath $seven)) { throw 'Install 7-Zip first.' }
    $folder = Split-Path -Parent $bridge
    & $seven e (Join-Path $packages 'devbench-v1.41.0.7z') "-o$folder" '-aos' 'devbench-v1.41.0\SKSE\Plugins\devbench\devbench-bridge.exe' | Out-Null
    if ($LASTEXITCODE) { throw 'Bridge extraction failed.' }
}
if ((Get-FileHash -LiteralPath $bridge).Hash -ne '728DF43FC340BF86146F6AEFD3C7143F9A6F2D1EA9BBF1A4660163C50E61B5BF') {
    throw 'Unexpected DevBench bridge. Check the staging directory.'
}
$lock = Join-Path $dest 'mo2-lock.ps1'
if (!(Test-Path -LiteralPath $lock)) {
    [IO.File]::Copy((Join-Path $PSScriptRoot '..\templates\mo2-lock.ps1'), $lock, $false)
}
Write-Output "Review staged MO2 tools in $dest. No game files changed."
if (!$InstallTools) { return }
$server = Join-Path $HomeRoot 'AppData\Local\houseCARL\server'
if (!(Test-Path -LiteralPath $server)) {
    $parent = Split-Path -Parent $server
    New-Item -ItemType Directory -Path $parent -Force | Out-Null
    & tar.exe -xf $house --strip-components=2 -C $parent houseCARL/housecarl/server
    if ($LASTEXITCODE) { throw 'houseCARL extraction failed.' }
}
if (!(Test-Path -LiteralPath (Join-Path $server 'housecarl-mcp.exe'))) {
    throw 'Incomplete houseCARL installation. Check the existing server directory.'
}
$agents = Join-Path $HomeRoot '.agents\skills'
New-Item -ItemType Directory -Path $agents -Force | Out-Null
$names = 'housecarl','kid-authoring','mutagen-reference','open-animation-replacer','papyrus-reference','skse-plugin-authoring','skypatcher-authoring','spid-authoring'
foreach ($name in $names) {
    if (Test-Path -LiteralPath (Join-Path $agents $name)) { continue }
    $source = if ($name -eq 'housecarl') { 'codex' } else { 'housecarl' }
    & tar.exe -xf $house --strip-components=3 -C $agents "houseCARL/$source/skills/$name"
    if ($LASTEXITCODE) { throw "Skill extraction failed: $name" }
}
$bin = Join-Path $HomeRoot '.local\bin'
$uv = Join-Path $HomeRoot 'AppData\Roaming\uv\tools'
if (!(Test-Path -LiteralPath (Join-Path $bin 'ghidra-mcp.exe'))) {
    if (Test-Path -LiteralPath (Join-Path $uv 'ghidra-mcp')) { throw 'Review existing uv tool first.' }
    $wheel = 'GhidraMCP-release-2-0/ghidra_mcp-2.0.0-py3-none-any.whl'
    $tmp = New-Item -ItemType Directory -Path (Join-Path $tools ([guid]::NewGuid().ToString('N')))
    & tar.exe -xf $ghidra -C $tmp.FullName $wheel
    if ($LASTEXITCODE) { throw 'GhidraMCP extraction failed.' }
    $priorBin = $env:UV_TOOL_BIN_DIR
    $priorDir = $env:UV_TOOL_DIR
    try {
        $env:UV_TOOL_BIN_DIR = $bin
        $env:UV_TOOL_DIR = $uv
        & uv.exe tool install --python 3.13 (Join-Path $tmp.FullName $wheel)
        if ($LASTEXITCODE) { throw 'GhidraMCP installation failed.' }
    } finally {
        $env:UV_TOOL_BIN_DIR = $priorBin
        $env:UV_TOOL_DIR = $priorDir
    }
}
Write-Output 'houseCARL server, eight skills and GhidraMCP checked. External game and app setup is separate.'
