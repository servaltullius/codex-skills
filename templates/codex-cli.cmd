@echo off
setlocal
set "CODEX_HOME=%USERPROFILE%\.codex-cli"
"@NODE@" "@CODEX_JS@" %*
exit /b %ERRORLEVEL%
