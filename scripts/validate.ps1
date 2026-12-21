param([switch]$WithWsl, [switch]$Live, [switch]$CurrentProfile)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $repo
try {
    $profileOptions = if ($CurrentProfile) { '--current-profile' } else { '--full' }
    & python.exe -B -X utf8 -m unittest discover -s tests -v
    if ($LASTEXITCODE) { throw 'Windows tests failed.' }
    $validator = Join-Path $HOME '.codex\skills\.system\skill-creator\scripts\quick_validate.py'
    if (Test-Path -LiteralPath $validator) {
        & python.exe -c "import importlib.util; exit(0 if importlib.util.find_spec('yaml') else 1)"
        if (!$LASTEXITCODE) {
            foreach ($skill in Get-ChildItem -LiteralPath 'skills','templates/windows-team/skills' -Directory) {
                & python.exe -B -X utf8 $validator $skill.FullName
                if ($LASTEXITCODE) { throw "Skill failed: $($skill.Name)" }
            }
        } else { Write-Warning "Skipping optional skill-creator validation. PyYAML missing." }
    }
    foreach ($file in Get-ChildItem -LiteralPath 'skills','templates','scripts' -Recurse -File -Filter '*.ps1') {
        $issues = $null
        $null = [Management.Automation.Language.Parser]::ParseFile($file.FullName, [ref]$null, [ref]$issues)
        if ($issues.Count) { throw "PowerShell parse failed: $($file.Name)" }
    }
    if ($Live) {
        & python.exe -B -X utf8 scripts/restore.py check $profileOptions
        if ($LASTEXITCODE) { throw 'Windows configuration needs review.' }
    }
    if ($WithWsl) {
        & wsl.exe --exec python3 -B -X utf8 -m unittest discover -s tests -v
        if ($LASTEXITCODE) { throw 'WSL tests failed.' }
        if ($Live) {
            & wsl.exe --exec bash scripts/install-wsl.sh check $profileOptions
            if ($LASTEXITCODE) { throw 'WSL configuration needs review.' }
        }
    }
} finally {
    Pop-Location
}
