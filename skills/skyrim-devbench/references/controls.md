# SPS Controls 사용과 업데이트 확인

Skyrim SE·AE용 별도 SKSE 플러그인이다. [v1.1.0 프리릴리스](https://github.com/servaltullius/SPS-DevBench-Controls/releases/tag/v1.1.0)는 단일 DLL로 14개 런타임을 대상으로 한다. 게임 버전에 맞는 SKSE와 Address Library, API 001을 제공하는 DevBench가 필요하다. 설치한 버전은 `Probe -Readiness`의 `controlsVersion`에서 확인한다. v1.1.0부터 `controlsRuntime`은 게임 버전, `controlsReadiness`는 입력 준비 상태와 대기 사유다. v1.0.0에서는 두 값이 비어 있다.

[공용 잠금과 실행](session.md) 절차로 직접 시작한 인스턴스만 조작한다. `Probe -Readiness`가 확인한 게임 PID와 `sps_input` 응답의 `pid`가 같아야 한다. `controlsReady=true`이면 기본 `keyboardReady=false`여도 이 도구를 쓸 수 있다. 기본 `input`과 동시에 누르거나 한쪽에서 누른 키를 다른 쪽에서 해제하지 않는다.

## 도구 선택

1. 현재 연결의 `sps_input`을 우선한다. `{"action":"capabilities"}`에서 `contract=1`, `ready=true`, `busy=false`와 지원하는 `actions`를 확인한다. `{"action":"status"}`에서 `held`, `client`, `state`를 읽는다. 로딩, 팝업과 열린 메뉴를 먼저 확인한다.
2. 게임을 켜기 전에 시작한 MCP 세션의 목록에 도구가 빠졌다면 아래처럼 Windows의 `session.ps1 Input`으로 호출한다. 이 명령도 같은 플러그인을 사용한다. 매번 잠금, 시작 시각, 리스너, 게임 PID, 메뉴, 응답 규격을 확인한다. 시간 초과 시 실제 상태부터 확인한다.
3. `ok`와 `completed`는 입력 처리 결과다. 게임에서 메뉴가 바뀌었는지, 실제 카메라가 돌아갔는지 따로 확인하고 마지막에 `held=[]`를 확인한다. 길게 누른 입력은 같은 `owner`로 `up`한다. 조작이 중단됐으면 본인 시험의 `releaseAll`을 사용한다.

[실행 단계](session.md)의 변수를 이어 쓴다. 다음은 읽기 전용 예시다.

```powershell
'{"action":"status"}' | powershell.exe -NoProfile -File $run Input @probeArgs -ExpectedGame $first.gameStamp -InputJson stdin
```

```bash
printf '%s\n' '{"action":"status"}' | "$ps" -NoProfile -File "$run" Input \
  -Profile "${profile:?}" -LockId "${lease_id:?}" -Mo2ProcessId "${mo_pid:?}" -ExpectedGame "${stamp:?}" -InputJson stdin
```

## 조작

| 동작 | JSON 인자 예시 | 판정 |
|---|---|---|
| 시점 회전 | `{"action":"look","dx":150,"dy":-60,"durationMs":200}` | 커서 메뉴를 닫고 실행한다. 값은 상대 마우스 이동량이다. 감도와 반전 설정의 영향을 받는다. 전후 `camera get`의 `camYaw`, `camPitch` 또는 `state.camera.forward`를 비교한다. |
| 휠 | `{"action":"wheel","steps":-3,"intervalMs":120}` | 양수는 위, 음수는 아래다. 1~64칸을 보낸다. 게임의 시점·줌 또는 메뉴의 페이지·선택 변화를 확인한다. |
| 메뉴 이동과 클릭 | `{"action":"move","x":880,"y":1795}` 후 `{"action":"click","button":"left"}` | 실제 창의 `client=[너비,높이]`에 맞춰 좌표를 고른다. 클릭 전에 화면이나 `gfx`로 강조 대상을 확인한다. 좌표를 클릭에 같이 넣어도 된다. |
| 드래그 | `{"action":"drag","button":"left","x":80,"y":120,"toX":360,"toY":120,"durationMs":350}` | 메뉴 커서 이동과 누름·해제를 조합한다. 운영체제 커서는 옮기지 않는다. |
| 키와 버튼 | `{"action":"tap","key":"tab"}`, `{"action":"down","key":"w","maxHoldMs":3000}`, `{"action":"up","key":"w"}` | DIK 키 이름이나 코드 1~255, `mouse1`~`mouse8` 또는 256~263이다. 기본 5초, 최대 15초 뒤 자동 해제한다. |
| 조합키 | `{"action":"chord","keys":["shift","w"],"durationMs":350}` | 최대 6개를 순서대로 누르고 역순으로 해제한다. |
| 연속 입력 | `{"action":"sequence","events":[{"action":"down","key":"w"},{"action":"look","dx":100,"durationMs":300},{"action":"wait","durationMs":80},{"action":"up","key":"w"}]}` | 64개 이하의 동작에서 누름과 해제를 맞춘다. 합계 12초, 내부 단계 256개 한도다. |

## DevBench를 교체할 때

- `SPS Controls - DevBench Input` 모드를 별도로 유지하고 `SKSE\Plugins\SPSControls.dll`의 실제 제공자를 확인한다. 이전 DevBench DLL을 새 버전에 덮어쓰지 않는다. 게임과 MO2를 종료한 상태에서만 교체한다.
- 게임 실행 후 `SPSControls.log`의 API 등록과 첫 입력 처리, `controlsHost`와 `controlsReady`를 확인한다. `sps_input`이 없으면 DevBench의 활성화, API 001, 런타임 버전, 브리지의 실제 도구 목록을 확인한다. `input`에는 그 경로가 지원하고 준비된 기능만 보낸다.
- 개발 기준은 [SPS DevBench Controls](https://github.com/servaltullius/SPS-DevBench-Controls)다. 게임 실행 파일이나 SKSE, API 001의 호환성이 바뀌면 재검증한다.

## 실게임 확인 예시

2027-01-01에 Skyrim 1.6.1170과 공식 DevBench 1.46.0에서 SPS Controls v1.1.0의 등록과 `controlsReady=true`를 확인했다. Tab으로 메뉴를 열고 `client=[3840,2160]`의 (880, 1795)를 클릭해 인벤토리에 진입했다. 3인칭에서 `look`의 `dx=180`은 시점을 85.5°, `dy=-95`는 4.2° 돌렸고, 반대 입력 뒤 시작 각도와 0.3° 이내로 맞았다. 휠을 아래로 세 칸, 위로 세 칸 보내니 줌 값은 -0.2 → 0.025 → -0.2, 인벤토리 목록의 `scrollPosition`은 0 → 6 → 0이었다. 끝난 뒤 `held=[]`였다. 드래그는 이 버전에서 시험하지 않았다. 기본 `input`은 1.46.0에서도 준비되지 않았다.

2026-12-12에 Skyrim 1.6.1170, SKSE 2.2.8, 공식 DevBench 1.41.0에서 SPS Controls v1.1.0 프리릴리스의 입력을 확인했다. Windows MCP와 WSL에서 같은 게임의 `ready=true`를 읽었다. Tab으로 메뉴를 열고 마우스로 가방을 클릭해 인벤토리에 진입했다. 3인칭에서 시점 회전과 휠 줌을 확인했고, 휠을 아래로 세 칸, 위로 세 칸 보낸 뒤 줌 값은 0.2534 → 0.4784 → 0.2534로 돌아왔다. 종료 전 `held=[]`였다. 다른 런타임의 [오프라인 검사 결과](https://github.com/servaltullius/SPS-DevBench-Controls/blob/v1.1.0/docs/validation.md)는 실게임 확인과 구분한다.

2026-12-12에 Skyrim 1.6.1170에서 DevBench 1.40.0 수정본과 공식 1.41.0 DLL에 동일한 시험 세이브와 SPS Controls v1.0.0을 사용했다. 기본 입력은 1.41.0에서 준비되지 않았지만 확장 입력은 양쪽에서 작동했다. 카메라 감도와 메뉴 구성은 프로필별로 다를 수 있다.

- HUD 상태에서 `look`의 `dx=180`과 `dy=-95`를 따로 적용해 `camera get`으로 각 축의 변화를 확인한다. 반대 입력으로 복원되는지도 본다.
- 3인칭에서 `wheel`의 `steps=-3`과 `steps=3`을 차례로 적용한 뒤 `thirdPersonState.currentZoomOffset`을 비교한다.
- `maxScrollPosition`이 0이면 소지품이 적어 목록이 굴러가지 않으므로 저장하지 않는 시험 게임에서 아이템을 먼저 넣는다. 인벤토리의 아이템 목록 위에 커서를 고정한 뒤 휠 입력 전후의 `_root.Menu_mc.inventoryLists.itemList.scrollPosition`과 `_root.Menu_mc.inventoryLists.itemList._selectedIndex`를 `gfx`로 읽는다.
- [v1.0.0 검증 기록](https://github.com/servaltullius/SPS-DevBench-Controls/blob/v1.0.0/docs/validation.md)과 [검증본 설치 ZIP](https://github.com/servaltullius/SPS-DevBench-Controls/releases/tag/v1.0.0)을 참고한다.
