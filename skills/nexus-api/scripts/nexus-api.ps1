#Requires -Version 7
# Windows Credential Manager에 저장한 Nexus Mods API 키를 사용한다.
$ErrorActionPreference = 'Stop'
$utf8 = [Text.UTF8Encoding]::new($false, $true)
[Console]::OutputEncoding = $utf8

# 네이티브 예외나 HTTP 오류에 요청 헤더, 본문, 경로가 섞여도 그대로 출력하지 않는다.
trap {
    [Console]::Error.WriteLine('Nexus API 헬퍼를 실행하는 중 오류가 발생했습니다.')
    exit 1
}

if (-not $IsWindows) {
    [Console]::Error.WriteLine('이 스크립트는 Windows용입니다.')
    exit 1
}

function Write-Usage {
    [Console]::Error.WriteLine('사용법은 nexus-api.ps1 check | get <경로> | run -- <실행 파일> [인자...] | set 입니다.')
}

function Write-InteractiveRequired {
    [Console]::Error.WriteLine('키를 저장하려면 대화형 터미널에서 nexus-api.ps1 set을 실행하세요.')
}

$target = 'nexusmods-api-key'
$baseUrl = 'https://api.nexusmods.com'
$validatePath = '/v1/users/validate.json'

# 매개변수를 선언하지 않으면 pwsh -File 뒤의 --와 -로 시작하는 인자도 $args에 들어온다.
if (!$args.Count) { Write-Usage; exit 64 }
$operation = $args[0]
switch -CaseSensitive ($operation) {
    { $_ -cin 'check', 'set' } {
        if ($args.Count -ne 1) { Write-Usage; exit 64 }
    }
    'get' {
        if ($args.Count -ne 2) { Write-Usage; exit 64 }
        $requestPath = $args[1]
        $decoded = [Uri]::UnescapeDataString($requestPath)
        $route = ($decoded -split '\?', 2)[0]
        if ($requestPath -cnotmatch '\A/v[0-9]+/' -or $requestPath -match '\s' -or
            $decoded -match '[\p{Cc}#\\]|%[0-9a-f]{2}|[?&;](?:api[_-]?key|key|token|authorization)=' -or
            $route -match '//|/\.\.?(?:/|\z)') {
            [Console]::Error.WriteLine('버전으로 시작하는 안전한 Nexus API 상대 경로를 사용하세요.')
            exit 64
        }
        if ($route -ieq $validatePath) { $operation = 'check' }
    }
    'run' {
        if ($args.Count -lt 3 -or $args[1] -cne '--' -or [string]::IsNullOrWhiteSpace($args[2])) {
            Write-Usage
            exit 64
        }
    }
    default { Write-Usage; exit 64 }
}

if ($operation -ceq 'set' -and ([Console]::IsInputRedirected -or -not [Environment]::UserInteractive)) {
    Write-InteractiveRequired
    exit 5
}

Add-Type -LiteralPath (Join-Path $PSScriptRoot 'CredentialStore.cs')

function Test-Key([string]$Key) {
    return $Key -cmatch '\A[\x21-\x7E]+\z'
}

function ConvertFrom-CredentialBlob([byte[]]$Blob) {
    $offset = 0
    $isUtf16 = $false
    if ($Blob.Length -ge 3 -and $Blob[0] -eq 0xef -and $Blob[1] -eq 0xbb -and $Blob[2] -eq 0xbf) {
        $offset = 3
    }
    elseif ($Blob.Length -ge 2 -and $Blob[0] -eq 0xff -and $Blob[1] -eq 0xfe) {
        $offset = 2
        $isUtf16 = $true
    }
    elseif ($Blob.Length -ge 2 -and $Blob.Length % 2 -eq 0) {
        $isUtf16 = $true
        for ($i = 1; $i -lt $Blob.Length; $i += 2) {
            if ($Blob[$i] -ne 0) {
                $isUtf16 = $false
                break
            }
        }
    }
    $encoding = if ($isUtf16) {
        [Text.UnicodeEncoding]::new($false, $false, $true)
    } else {
        [Text.UTF8Encoding]::new($false, $true)
    }
    return $encoding.GetString($Blob, $offset, $Blob.Length - $offset)
}

function Test-SensitiveResponse([string]$Json, [string]$Key) {
    # 중첩된 URL 인코딩도 검사한다. 해석이 끝나지 않는 응답은 내보내지 않는다.
    $base64 = [Convert]::ToBase64String($utf8.GetBytes($Key)).TrimEnd('=')
    $url64 = $base64.Replace('+', '-').Replace('/', '_')
    $quoted = $Key.Replace('\', '\\').Replace('"', '\"')
    for ($i = 0; $i -lt 4; $i++) {
        if ($Json -match '"(?:key|api[_-]?key|authorization|email|password|secret|[a-z_-]*token)"\s*:') {
            return $true
        }
        foreach ($value in $Key, $quoted, $base64, $url64) {
            if ($Json.Contains($value, [StringComparison]::OrdinalIgnoreCase)) { return $true }
        }
        $decoded = [Uri]::UnescapeDataString($Json)
        if ($decoded -ceq $Json) { return $false }
        $Json = $decoded
    }
    return $true
}

function Invoke-NexusGet([string]$Path, [string]$Key, [switch]$Validate) {
    $handler = [Net.Http.HttpClientHandler]::new()
    $handler.AllowAutoRedirect = $false
    $handler.UseCookies = $false
    $client = [Net.Http.HttpClient]::new($handler)
    $client.Timeout = [TimeSpan]::FromSeconds(30)
    $response = $null
    try {
        $client.DefaultRequestHeaders.Add('apikey', $Key)
        $client.DefaultRequestHeaders.Accept.ParseAdd('application/json')
        $client.DefaultRequestHeaders.UserAgent.ParseAdd('codex-skills-nexus-api/1.0')
        $response = $client.GetAsync($baseUrl + $Path).GetAwaiter().GetResult()
        $code = [int]$response.StatusCode
        foreach ($period in 'Daily', 'Hourly') {
            [Collections.Generic.IEnumerable[string]]$values = $null
            if ($response.Headers.TryGetValues("X-RL-$period-Remaining", [ref]$values) -and
                ($values -join ',') -cmatch '\A[0-9]{1,9}\z') {
                [Console]::Error.WriteLine(('RATE_{0}={1}' -f $period.ToUpperInvariant(), ($values -join '')))
            }
        }
        if (!$response.IsSuccessStatusCode) {
            [Console]::Error.WriteLine("HTTP=$code")
            if ($code -in 401, 403) {
                if ($Validate) { [Console]::WriteLine('NEXUS_KEY=rejected') }
                return 3
            }
            return 1
        }

        $body = $utf8.GetString($response.Content.ReadAsByteArrayAsync().GetAwaiter().GetResult())
        $body = $body.TrimStart([char]0xfeff)
        if ($Validate) {
            # validate 응답 자체에 API 키와 사용자 정보가 들어 있다.
            $document = [Text.Json.JsonDocument]::Parse($body)
            try { $premium = $document.RootElement.GetProperty('is_premium').GetBoolean() }
            finally { $document.Dispose() }
            [Console]::WriteLine('NEXUS_KEY=ok')
            [Console]::WriteLine('PREMIUM=' + $premium.ToString().ToLowerInvariant())
            return 0
        }

        if ([string]::IsNullOrWhiteSpace($body)) { return 1 }
        $data = ConvertFrom-Json -InputObject $body -AsHashtable -NoEnumerate -Depth 100
        $json = ConvertTo-Json -InputObject $data -Compress -Depth 100 -WarningAction Stop
        if (Test-SensitiveResponse $json $Key) {
            [Console]::Error.WriteLine('민감한 내용이 포함된 응답을 차단했습니다.')
            return 1
        }
        [Console]::WriteLine($json)
        return 0
    }
    catch [System.OperationCanceledException], [Net.Http.HttpRequestException] {
        [Console]::Error.WriteLine('Nexus API에 연결하지 못했습니다.')
        if ($Validate) { [Console]::WriteLine('NEXUS_KEY=unreachable') }
        return 4
    }
    finally {
        if ($null -ne $response) { $response.Dispose() }
        $client.Dispose()
    }
}

function Invoke-Child([string[]]$Command, [string]$Key) {
    $toWsl = $Command[0] -ieq 'wsl.exe'
    if ($toWsl) { $Command[0] = Join-Path ([Environment]::SystemDirectory) 'wsl.exe' }
    $start = [Diagnostics.ProcessStartInfo]::new($Command[0])
    $start.UseShellExecute = $false
    $start.CreateNoWindow = $true
    $start.RedirectStandardInput = $true
    $start.RedirectStandardOutput = $true
    $start.RedirectStandardError = $true
    foreach ($argument in ($Command | Select-Object -Skip 1)) {
        $start.ArgumentList.Add($argument)
    }

    $start.Environment['NEXUSMODS_API_KEY'] = $Key
    if ($toWsl) {
        $entries = $start.Environment['WSLENV'] -split ':' | Where-Object {
            $_ -and ($_ -split '/', 2)[0] -ine 'NEXUSMODS_API_KEY'
        }
        $start.Environment['WSLENV'] = (@($entries) + 'NEXUSMODS_API_KEY/u') -join ':'
    }

    try { $child = [Diagnostics.Process]::Start($start) }
    catch [ComponentModel.Win32Exception] {
        if ($_.Exception.NativeErrorCode -in 2, 3) {
            [Console]::Error.WriteLine('실행 파일을 찾지 못했습니다.')
            return 127
        }
        throw
    }
    try {
        # 조각나거나 인코딩된 키도 출력되지 않도록 두 스트림을 동시에 버린다.
        $child.StandardInput.Close()
        $stdout = $child.StandardOutput.BaseStream.CopyToAsync([IO.Stream]::Null)
        $stderr = $child.StandardError.BaseStream.CopyToAsync([IO.Stream]::Null)
        $child.WaitForExit()
        [Threading.Tasks.Task]::WaitAll([Threading.Tasks.Task[]]@($stdout, $stderr))
        [Console]::WriteLine('NEXUS_RUN_EXIT=' + $child.ExitCode)
        return $child.ExitCode
    }
    finally { $child.Dispose() }
}

function Invoke-Set {
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        try {
            $secureKey = Read-Host -AsSecureString -Prompt 'Nexus Mods API 키를 입력하세요. 빈 입력으로 취소할 수 있습니다'
        }
        catch {
            Write-InteractiveRequired
            return 5
        }
        try {
            if ($secureKey.Length -eq 0) { return 1 }
            $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureKey)
            try { $enteredKey = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer) }
            finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer) }
        }
        finally { $secureKey.Dispose() }

        if (-not (Test-Key $enteredKey)) {
            [Console]::Error.WriteLine('키에 공백 또는 출력 가능한 ASCII 범위 밖의 문자가 있습니다. 다시 입력하세요.')
            $failureCode = 1
            continue
        }
        $failureCode = Invoke-NexusGet $validatePath $enteredKey -Validate
        if ($failureCode -eq 3) { continue }
        if ($failureCode -ne 0) { return $failureCode }

        $blob = $utf8.GetBytes($enteredKey)
        try { [NexusApi.CredentialStore]::Write($target, $blob) }
        finally { [Array]::Clear($blob, 0, $blob.Length) }
        [Console]::WriteLine('Nexus Mods API 키를 Windows 자격 증명 관리자에 저장했습니다.')
        return 0
    }
    return $failureCode
}

if ($operation -ceq 'set') { exit (Invoke-Set) }

$blob = [NexusApi.CredentialStore]::Read($target)
if ($null -eq $blob) {
    [Console]::WriteLine('NEXUS_KEY=missing')
    [Console]::Error.WriteLine('저장된 Nexus Mods API 키가 없습니다.')
    Write-InteractiveRequired
    exit 2
}
try { $key = ConvertFrom-CredentialBlob $blob }
catch [Text.DecoderFallbackException] {
    [Console]::Error.WriteLine('저장된 키를 UTF-8 또는 UTF-16LE로 읽지 못했습니다.')
    exit 1
}
finally { [Array]::Clear($blob, 0, $blob.Length) }
if (-not (Test-Key $key)) {
    [Console]::Error.WriteLine('저장된 키가 비어 있거나 공백 또는 출력 가능한 ASCII 범위 밖의 문자가 있습니다.')
    exit 1
}

switch -CaseSensitive ($operation) {
    'check' { exit (Invoke-NexusGet $validatePath $key -Validate) }
    'get' { exit (Invoke-NexusGet $requestPath $key) }
    'run' { exit (Invoke-Child $args[2..($args.Count - 1)] $key) }
}
