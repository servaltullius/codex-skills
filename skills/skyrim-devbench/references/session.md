# 공용 잠금과 실행

## 환경

Windows MO2 루트 아래 `Stock Game\SkyrimSE.exe`와 `TOOLS\mo2-lock.ps1`을 사용한다. Windows와 WSL에서 이 스킬 디렉터리를 기준으로 실행한다. `Paths`는 Windows의 `%USERPROFILE%\.codex-skills\paths.json` 또는 명시한 `-Root`, `SPS_MO2_ROOT`를 읽는다. 실제 인스턴스와 잠금 도구를 확인한다. 별도의 잠금 파일을 만들지 않는다.

PowerShell에서 경로를 설정하고 상태부터 읽는다.

```powershell
$run = (Resolve-Path -LiteralPath '.\scripts\session.ps1').ProviderPath
$paths = powershell.exe -NoProfile -File $run Paths | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$paths.lock) { throw "Check MO2 configuration" }
$lock = $paths.lock
powershell.exe -NoProfile -File $run Status
```

WSL Bash에서는 같은 인자 순서로 다음 두 명령을 사용한다. 아래 예시의 `$run`과 `$lock`은 Windows 경로다.

```bash
ps=powershell.exe
run="$(wslpath -w "$(realpath ./scripts/session.ps1)")"
paths="$("$ps" -NoProfile -File "$run" Paths)" || exit 1
lock="$(python3 -c 'import sys,json; print(json.load(sys.stdin)["lock"])' <<< "$paths")" || exit 1
"$ps" -NoProfile -File "$run" Status
"$ps" -NoProfile -File "$lock" status
```

## 획득과 시작

1. 사용자가 지정한 프로필을 따른다. 연결 검증에 한해 `test_profile`을 후보로 쓰고 실제 대상 모드와 프로필을 확인한다. `-Profile`은 잠금에 이름을 기록할 뿐 MO2 선택을 바꾸지 않는다. 상태가 비어 있어도 `acquire`의 성공과 **이번 호출이 반환한 ID**가 있어야 한다. 다른 세션의 ID는 사용하지 않는다.
2. 잠금 도구 출력은 한 줄의 JSON이다. 아래 예시는 PowerShell이다. 별도 셸 호출 사이에는 변수가 유지되지 않을 수 있어 ID와 MO2 PID를 해당 작업 안에서만 보관한다.

```powershell
$profileName = $paths.test_profile  # 확인한 프로필로 지정한다.
if (!$profileName) { throw "Select a verified profile" }
$lease = powershell.exe -NoProfile -File $lock acquire -Owner "Codex-$PID" -Purpose 'DevBench main menu verification' -Profile $profileName | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$lease.acquired) { throw "Lease rejected ($($lease.exit))" }
$leaseId = $lease.lock.id
```

3. 다른 세션 사용 중(3), 사용자 게임·MO2 실행 중(4), 만료된 잠금에 미복구 변경이 남음(5)이면 실행하지 않는다. 5는 변경 내역을 보고한다. `renew -Id`로 30분 만료 전에 연장한다. 다른 세션의 잠금은 해제하지 않는다.
4. 잠금을 보유한 채 대상 파일·프로필·자동 실행 설정을 다시 확인한다. 승인 범위 안에서 시험용 변경이 필요하면 원본과 해시를 백업하고 변경 **전에** 공용 도구에 `add-change -Id <id> -Path <대상> -Backup <백업>`을 기록한다. WSL에서도 Windows 절대 경로를 넘긴다. 기존 사용자 변경과 최종 배포 대상은 임시 변경에서 제외한다.
5. `Start`는 실행 중인 인스턴스가 있으면 거부한다. 프로필의 활성 모드(`+`) 중 폴더 이름과 관계없이 `SKSE\Plugins\devbench.dll`을 제공하는 모드가 정확히 하나일 때 MO2를 명시적 `-p`와 SKSE 바로가기로 시작한다. 제공자가 없거나 둘 이상이면 실행을 중단하고 프로필과 파일 제공자를 확인한다. 호출에 실패하면 프로세스와 MO2 로그를 확인한 후 판단한다. 중복 실행하지 않는다.

```powershell
$runArgs = @('-Profile', $profileName, '-LockId', $leaseId)
$launch = powershell.exe -NoProfile -File $run Start @runArgs | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$launch.mo2ProcessId) { throw 'Inspect launch status' }
$probeArgs = $runArgs + @('-Mo2ProcessId', $launch.mo2ProcessId)
$first = powershell.exe -NoProfile -File $run Probe @probeArgs | ConvertFrom-Json
$first
```

6. `waiting-for-game`, `waiting-for-current-runtime`, `waiting-for-listener`는 아직 연결 전이다. 몇 초 간격으로 위의 마지막 두 줄만 반복한다. `unverified-launch`는 이번 MO2의 USVFS 로그에서 첫 Skyrim PID를 확인하지 못했다는 뜻이다. 로딩이 길면 `mo_interface.log`, `skse64.log`, `devbench.log`의 현재 실행 시각과 진행을 함께 본다. 소유권 불일치, 조기 종료, 진행 정지 시 무한 대기하지 않는다.
7. 첫 `connected` 결과의 `gameStamp`를 해당 작업에서 보관한다. 이후 조작 전, 재연결 시, 종료 직전에 **처음 받은 값**으로 다시 검증한다. 새 값으로 바꿔서 검사를 통과시키지 않는다. 아래의 `$first`는 최초 연결 결과를 `ConvertFrom-Json`으로 읽은 객체다.

```powershell
if ($first.status -ne 'connected' -or !$first.gameStamp) { throw 'No confirmed game' }
$ownedArgs = $probeArgs + @('-ExpectedGame', $first.gameStamp)
$check = powershell.exe -NoProfile -File $run Probe @ownedArgs -Readiness | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$first.gameStamp -or $check.status -ne 'connected') { throw 'Stop before acting' }
```

WSL에서 독립적으로 시험을 시작한다면 다음 예시를 한 단계씩 실행한다. Windows 쪽에서 이미 시작한 시험은 같은 작업자가 기존 값으로 조회만 한다. 각 단계의 성공과 반환값을 먼저 확인하고, 오류가 난 뒤에는 다음 줄을 실행하지 않는다.

```bash
profile="$(python3 -c 'import sys,json; print(json.load(sys.stdin).get("test_profile") or "")' <<< "$paths")"
: "${profile:?Select a verified profile}"
"$ps" -NoProfile -File "$lock" acquire -Owner "Codex-WSL-$$" -Purpose 'DevBench check' -Profile "$profile"
# 이번 acquire가 반환한 lock.id를 lease_id에 보관한 뒤 프로필을 재확인한다.
"$ps" -NoProfile -File "$run" Start -Profile "$profile" -LockId "${lease_id:?}"
# 이번 Start의 mo2ProcessId를 mo_pid에 보관한다.
"$ps" -NoProfile -File "$run" Probe -Profile "$profile" -LockId "$lease_id" -Mo2ProcessId "${mo_pid:?}"
# 첫 connected 응답의 gameStamp를 stamp에 보관한다.
"$ps" -NoProfile -File "$run" Probe -Profile "${profile:?}" -LockId "${lease_id:?}" \
  -Mo2ProcessId "${mo_pid:?}" -ExpectedGame "${stamp:?}" -Readiness
```

## 종료 및 복구

- 소유권과 게임 상태를 다시 확인한다. 이번 작업이 시작한 게임만, 명시적인 저장 요청이 없으면 저장 없이 `console`의 `command="qqq"`로 한 번 종료한다. 응답이 끊겨도 프로세스 종료부터 확인한다. 세이브 삭제, 팝업 일괄 승인, 강제 종료를 기본값으로 쓰지 않는다.
- 게임·로더·MO2가 모두 종료되고 Root Builder의 자동 정리가 끝나는지 본다. 시험용 변경은 원본 해시와 비교·복구한다. 중간에 생긴 다른 변경이나 새 사용자 파일은 덮어쓰지 않는다.
- `powershell.exe -NoProfile -File $lock release -Id $leaseId`를 실행한다. 변경을 기록했다면 모두 복구한 증거가 있을 때만 `-Restored`를 덧붙인다. 6은 ID 불일치, 7은 실행 중, 8은 복구 확인이 필요하다. 해결 전에는 강제로 잠금 파일을 삭제하지 않는다. 마지막으로 `Status`를 다시 확인한다.
