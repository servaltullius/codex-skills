# 게임 상태 확인

## 실제 연결

Windows와 WSL에서 `devbench-se`는 MO2 루트의 `TOOLS\devbench-bridge\devbench-bridge.exe`를 `--game se`로 실행한다. WSL에서는 `wslpath -u`로 Windows 경로를 변환한다. 모드 업데이트 뒤에는 실제 제공 브리지와 이 파일의 해시를 대조한다. `Stock Game\Data`의 가상 경로는 앱에서 직접 보이지 않을 수 있다.

- Codex 등록 확인은 `codex mcp get devbench-se --json`으로 한다. 클라이언트가 읽어 둔 도구 목록에는 게임이 꺼져 있을 때 제공한 기본 목록도 포함될 수 있다.
- [공용 잠금과 실행](session.md)의 `Probe`에서 이번 실행의 `connected`가 확인된 뒤 현재 등록된 MCP 도구를 조회한다. 호출 이름은 클라이언트가 제공하는 실제 이름을 쓴다. 게임 연결은 `ping`의 `pong`과 `inspect`의 `kind=health` 또는 같은 PID의 `/api/health`로 확인한다. 브리지 목록이 보여도 `game not running`이면 게임 동작은 미확인이다.
- 필요한 기능이 다르면 `GET /api/tools`의 실제 스키마를 확인한다. 브리지 도구가 없는 환경은 검증된 인스턴스에 한해 Windows 측 REST `POST /api/tool/도구명`에 JSON 인자를 보낸다. 포트는 매번 `Probe`가 확인한 값을 쓴다. WSL에서 Windows 루프백은 `curl.exe` 또는 Windows PowerShell을 사용한다. 다른 호스트에 공개하지 않는다.
- `Probe -Readiness`는 상태·메뉴와 두 입력 경로를 조회한다. `keyboardReady`는 기본 `input`, `controlsReady`는 별도 [SPS Controls](controls.md)의 준비 상태다. `inputTool`이 현재 권장 도구다. `menuError`, `keyboardError`, `controlsError`는 각각 해당 항목이 미확인임을 뜻한다. 초기 로딩의 504나 일시적 지연은 프로세스와 프레임 진행을 먼저 확인한다. 시간 초과가 난 조작은 이미 수행됐을 수 있으므로 다시 보내기 전에 결과부터 확인한다.

## 판정 기준

| 검사 | 확인할 내용 |
|---|---|
| 메인 메뉴 | `menu`에 `{"action":"list"}`를 보낸다. `Main Menu`가 열리고 `Loading Menu`가 사라지고 `messageBoxOpen=false`인지 확인한다. `blockedBy`에는 TrueHUD 등 지속 오버레이도 포함된다. 실제 로딩·팝업은 무시하거나 일괄 닫지 않는다. |
| 사용자 동작 | 대상 메뉴·세이브·효과·이벤트를 먼저 특정한다. 시험용 세이브를 불러올 때는 `wait`의 `until=playerLoaded`와 플레이어·메뉴 상태를 교차 확인한다. `postLoadGame` 한 번으로 로드 완료를 판정하지 않는다. 그 이벤트의 `loaded`가 `false`면 로드가 실패한 것이다. `game action=load`에 `requirePlugins:true`를 주면 플러그인이 빠진 세이브를 로드 전에 거절한다. 누락 모드 경고 등은 읽고 의미를 확인한다. |
| 입력 | `controlsReady=true`이면 [SPS Controls](controls.md)의 `sps_input`을 쓰고 응답의 `pid`·`ready`·`held`를 확인한다. 기본 `input`을 쓸 때는 `capabilities.keyboard.ready`와 `{"action":"status","device":"keyboard"}`의 `ready`가 모두 참이어야 한다. 준비 안 된 경로로 입력하지 않는다. |
| 결과 증거 | 필요한 상태, 프레임, 이벤트 순서와 전후 화면을 비교한다. `capture`가 완료되면 반환 경로와 MO2 `overwrite\SKSE\Plugins\devbench\captures`에서 이번 캡처의 파일, 시각, 내용을 확인한다. 임의 세이브 덮어쓰기·삭제는 피한다. |
| 간헐적 문제 | 조건을 고정하고 재현 횟수와 시도 횟수를 기록한다. 안전하게 초기화 가능한 동작만 횟수를 제한해 반복한다. 멈춤 의심 시 `health`의 프레임과 `/api/events`의 진행, 같은 실행의 로그를 비교한다. |

## 기본 input 도구의 마우스 확인

- `input`의 `capabilities.mouse`로 동작과 버튼을 확인한다. 버튼은 키보드와 입력 큐를 공유하므로 두 키보드 준비 상태가 모두 참일 때 사용한다. 입력 뒤에는 `device=keyboard`의 `status.held`에서 합성 버튼이 해제됐는지 확인한다.
- `device=mouse`의 `status.client`로 실제 게임 창 크기를 읽고 그 픽셀 좌표로 `move`한다. 기본값은 `focusWindow=false`다. OS 커서를 읽는 오버레이를 시험할 때만 포커스 전환과 시스템 커서 이동을 고려한다. `click`은 현재 위치를 누르므로 이동과 클릭은 나눠 보낸다.
- 이동 검증은 클릭 **전에** 화면의 강조 표시나 해당 메뉴의 `gfx` 읽기 결과로 한다. 예를 들어 시험 프로필의 `TweenMenu`에서는 `_root._xmouse`, `_root._ymouse`, `_root.TweenMenu_mc.iCurrentOption`을 본다. 게임 창과 메뉴의 좌표계가 다를 수 있다. 로컬 수정본의 `cursorEventQueued`는 이동 이벤트를 큐에 넣었는지만 나타낸다. 클릭 후에는 새로 열린 메뉴나 동작 결과를 별도로 확인한다.

## 이 환경에서 주의할 점

- 시험 프로필에서 공식 DevBench가 `unexpected input polling prologue`를 기록하면 기본 `input`의 합성 키와 버튼은 사용할 수 없다. `SPSControls.log`의 `registered sps_input`, `first input poll, ready`와 `Probe -Readiness`의 `controlsReady`를 확인한다. [SPS Controls](controls.md)가 준비되면 키보드·마우스는 `sps_input`으로 보낸다.
- 모드 업데이트 후에는 MO2의 실제 DLL과 브리지, 두 플러그인의 로그를 확인한다. 독립 입력 모드는 계속 활성화하고 이전 수정 DLL을 설치하지 않는다. 키 입력을 검증할 때는 실제 키를 보낸 뒤 메뉴 변화와 `held` 해제를 확인한다. 메뉴를 직접 여는 API 호출은 키 입력 검증에서 제외한다.
- 오버레이 안내를 숨기기 위해 MCP에 스키마에 없는 `noNotices`를 넣지 않는다. 현재 스키마로 확인한 옵션만 쓴다. 작업 성공은 요청이 큐에 들어간 시점이 아니라 실제 상태가 바뀐 뒤에 판정한다.
- 장면 전환은 알려진 테스트 세이브를 우선한다. `coc`·`cow`는 DevBench 1.44.0 이상에서, 8시간 이상의 게임 내 대기는 1.45.0 이상에서만 쓴다. 그 전 버전에서는 교착이나 크래시가 날 수 있다. Skyrim 1.6.1170에서 `inspect kind=player`는 [드물게 게임을 종료시킨다](https://github.com/alandtse/devbench/issues/222). 1.46.0에도 남아 있으므로 되풀이해 부르지 않는다. 게임 시작·종료와 테스트 후 정리는 [공용 세션 절차](session.md)를 따른다.

이 절차는 기존 Claude `evidence-debug/references/skyrim.md`의 로컬 운영 경험과 실제 DevBench 응답을 토대로 정리했다. 실행에 Claude는 필요하지 않다.
