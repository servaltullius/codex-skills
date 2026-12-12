# Skyrim 증거 위치와 판독 기준

MO2 인스턴스와 프로필을 먼저 확인한다. Windows와 WSL에서 같은 자료를 볼 때는 링크 대상과 실제 경로를 대조한다. 로컬 경로 힌트는 Windows의 `%USERPROFILE%\.codex-skills\paths.json`에 둘 수 있다.

## 로그 경로

Windows PowerShell에서 문서 폴더 리디렉션을 반영한다.

```powershell
$documents = [Environment]::GetFolderPath('MyDocuments')
$skse = Join-Path $documents 'My Games\Skyrim Special Edition\SKSE'
```

WSL에서는 Windows 사용자의 문서 폴더를 조회하고 실제 마운트 경로로 변환한다.

```bash
documents="$(powershell.exe -NoProfile -Command "[Environment]::GetFolderPath('MyDocuments')" | tr -d '\r')"
skse="$(wslpath -u "$documents")/My Games/Skyrim Special Edition/SKSE"
# MO2가 설정된 경우에만 사용한다.
root="$(powershell.exe -NoProfile -Command 'Get-Content -LiteralPath "$HOME\.codex-skills\paths.json" -Encoding UTF8 -Raw | ConvertFrom-Json | Select-Object -ExpandProperty mo2_root' | tr -d '\r')"
if [ -n "$root" ]; then mo2="$(wslpath -u "$root")"; fi
```

경로가 비었거나 자료가 없으면 Windows 쪽에서 확인한다. 예전 로그나 다른 프로필의 최신 파일을 현재 사건에 섞지 않는다.

| 확인할 사항 | 우선 볼 곳 | 판독할 때 주의할 점 |
|---|---|---|
| 어느 게임 실행인가 | MO2의 `logs\mo_interface.log`, 해당 시각의 `usvfs-*.log`, SKSE의 `skse64.log` | 실행 시 지정한 프로필과 현재 선택된 프로필이 다를 수 있다. UTC와 현지 시각을 맞추고 시작 시각과 버전을 대조한다. |
| 그때 로드한 DLL과 실제 오류 | SKSE의 `crash-*.log`, `CrashLogger.log`, 개별 플러그인 로그 | 스택에 나온 모듈은 후보로 둔다. 예외 발생 지점, 호출 관계, 프레임 신뢰도와 실제 배포 버전을 구분한다. 로드 목록만으로 ESP·자산 충돌을 판단하지 않는다. |
| CTD와 종료 경과 | MO2의 `overwrite\SKSE\Plugins\Tullius Ctd Logs\` 아래 `crash_history.json`, `SkyrimDiag_CleanExitEvidence_*.json`, 보존된 보고서 | 기록 시각과 세션을 맞춘다. 자동 분석기의 후보는 별도 근거로 확인한다. 종료 기록 하나로 원인을 단정하지 않는다. |
| 현재 모드 구성 | `housecarl_load_order_status`, `housecarl_skse`, MO2의 `profiles\프로필명\modlist.txt`, `plugins.txt`, `loadorder.txt` | 지금 활성인 모드와 당시 구성을 구분한다. 가상 파일과 실제 제공자의 경로가 다를 수 있다. |
| 게임 안에서의 이벤트·화면·타이밍 | 같은 실행의 `devbench.log`, 기존 캡처 및 관련 로그. 재검증은 `skyrim-devbench` | 브리지의 도구 목록, 게임 내 서버 응답, 개별 기능 성공을 각각 확인한다. 예를 들어 서버가 응답해도 키보드 입력 지원 여부는 별개다. |

덤프 분석기와 성능 자료가 있다면 `dump_tool`과 `perf_probe` 경로를 확인하고 대상 버전에 맞는 자료만 사용한다. 현재 디스크의 실행 파일이나 DLL을 읽어 보완한 결과라면 사건 당시의 파일과 일치하는지 버전·타임스탬프·가능한 해시로 확인한다. 일치 여부가 불명확하면 추정으로 남긴다.
