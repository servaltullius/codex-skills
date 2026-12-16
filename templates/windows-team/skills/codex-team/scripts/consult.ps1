#requires -Version 7.3
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('opus','neon')][string]$Advisor,
    [ValidateSet('medium','high')][string]$Effort='medium',
    [switch]$Approved,
    [switch]$Check,
    [Parameter(ValueFromPipeline)][string]$Brief
)
begin {
    $ErrorActionPreference='Stop'
    $lines=[Collections.Generic.List[string]]::new()
}
process { $lines.Add($Brief) }
end {
    if ($Advisor -eq 'opus') {
        $exe=(Get-Command claude.ps1 -CommandType ExternalScript).Source
        $model='claude-opus-5-5'
        $role='독립 검토자로 요구와 근거를 대조하고 회귀 위험, 재현 조건, 영향과 검증법을 중요도순으로 제시한다.'
        $options=@('--print','--model',$model,'--effort',$Effort,'--no-session-persistence','--strict-mcp-config','--tools','','--permission-mode','dontAsk')
    } else {
        $exe=(Get-Command agy.exe -CommandType Application).Source
        $model="gemini-4-neon-$Effort"
        $role='기존 접근과 대안을 같은 기준으로 비교하고 예상 효과, 반례, 비용과 최소 판별 실험을 제시한다.'
        $options=@('--model',$model,'--mode','plan','--print')
    }
    $policy=Join-Path $PSScriptRoot '../../../auto-consult.txt'
    $auto=(Test-Path -LiteralPath $policy -PathType Leaf) -and
          ((Get-Content -LiteralPath $policy -Raw).Trim() -ceq 'opus neon')
    if ($Check -or (!$auto -and !$Approved)) {
        return [pscustomobject]@{Model=$model;Effort=$Effort;Executable=$exe;AutoConsult=$auto;Sent=$false}
    }
    $body=($lines -join "`n").Trim()
    if (!$body) { throw '승인된 자문 내용이 비어 있습니다.' }
    $folder=New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ("codex-advice-"+[guid]::NewGuid()))
    $inputFile=Join-Path $folder.FullName "brief.txt"
    Push-Location -LiteralPath $folder.FullName
    try {
        $OutputEncoding=[Text.UTF8Encoding]::new($false)
        $prompt="$role 한국어로 간결히 답하고 사실과 가설을 구분한다. 아래 자료만 사용하고 도구 호출, 재위임, 파일 변경을 하지 않는다.`n$body"
        if ($Advisor -eq "neon") {
            Set-Content -LiteralPath $inputFile -Value $prompt -Encoding utf8
            $answer=& $exe @options "현재 폴더의 brief.txt만 읽고 요청에 답해라. 그 외 도구 사용이나 파일 변경은 하지 마라."
        } else {
            $answer=$prompt | & $exe @options
        }
        if ($LASTEXITCODE -ne 0 -or !($answer -join '').Trim()) { throw "자문 실패 ($model, exit $LASTEXITCODE)" }
        $answer
    } finally {
        Pop-Location
        if (Test-Path -LiteralPath $inputFile) { Remove-Item -LiteralPath $inputFile }
        if (!(Get-ChildItem -LiteralPath $folder.FullName -Force)) { Remove-Item -LiteralPath $folder.FullName }
    }
}
