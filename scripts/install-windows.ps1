# Forward all CLI options to Python, including --home for isolated tests.
$ErrorActionPreference = 'Stop'
& python.exe -B -X utf8 (Join-Path $PSScriptRoot 'restore.py') @args
exit $LASTEXITCODE
