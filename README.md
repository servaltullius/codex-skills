# Codex Skills · Windows + WSL

한 번 복제한 저장소에서 Windows와 WSL이 같은 스킬을 읽는다. 한국어 전역 지침과 두 환경의 Codex 설정, Skyrim SE 검증 절차를 함께 관리한다.

| 환경 | 설정 위치 | 공유 방식 |
| --- | --- | --- |
| Windows 앱과 CLI | `%USERPROFILE%\.codex` | `.agents\skills`에 디렉터리 정션을 만든다. |
| WSL 네이티브 CLI | `~/.codex` | 자체 설정을 유지하고 Windows의 전역 지침과 스킬에 심볼릭 링크를 건다. |

[전역 지침만 복원](docs/recovery.md#전역-지침만-복원) · [개인 역할만 복원](docs/recovery.md#개인-역할만-복원) · [스킬 9개만 복원](docs/recovery.md#스킬-9개만-복원) · [전체 복원 순서](docs/recovery.md) · [버전과 외부 의존성](docs/dependencies.md) · [변경 기록](CHANGELOG.md)

## 작업 기본값

**[현재 운영 환경 복원](docs/recovery.md#현재-운영-환경-복원)**에는 양쪽 모두 `--current-profile`을 쓴다. Windows와 WSL에 GPT-6.3 Astra XHigh, 같은 커스텀 스킬 17개, 프로젝트 지침과 선별적 메모리를 적용한다. 이 옵션은 전체 파일 접근과 요청 시 자동 검토까지 적용하므로 개인 복구 폴더와 설치 대상을 먼저 확인한다.

기존 환경은 [운영 설정 갱신](docs/recovery.md#기존-운영-설정-갱신)의 `--runtime-only`를 쓴다. 컨텍스트 크기·자동 압축·승인 정책은 유지한다. [다단계 비교](docs/runtime.md)에서 측정한 비용과 추가 검사에서 발견한 한계를 함께 확인한다.

기본 설치는 Windows에서 Astra Medium을, WSL에서 High를 쓴다. 장기 작업의 Persistent 모드는 사용자가 선택한다. 기존 프로필의 모델과 추론 강도는 설치기가 보존한다.

기본 Windows 설치에는 [codex-team](templates/windows-team/skills/codex-team/SKILL.md)과 [개인 에이전트 세 개](templates/windows-team/agents)가 포함된다. 현재 운영 환경에서는 개인 에이전트만 설치하고 `codex-team`은 비활성화한다.

Windows와 WSL은 [전역 지침](templates/AGENTS.md)을 공유하고 운영 프로필에서 같은 [개인 역할 세 개](templates/windows-team/agents)를 각자 설치한다. 메인은 시간 절약이나 정확도 향상에 도움이 될 때만 위임한다. 문제 정의부터 다시 살펴야 하면 목표·제약·관찰된 실패와 원자료를 먼저 전달해 독립적인 판단을 받는다. GPT-6.3 Astra의 `sol_deep`은 전제와 대안을 조사하고, `astra_review`는 검사를 통과해도 실제로 실패하는 조건을 찾으며, `sol_worker`는 맡은 경로 안에서 구현한다.

구현과 자체 검증을 마치고 관련 문서와 작업물을 정리한 뒤, 메인만 [opus-final-review](skills/opus-final-review/SKILL.md)로 Claude Opus 5.6 XHigh에 독립 검수를 한 번 요청한다. 진행 보고와 최종 답변의 기본 언어는 한국어다.

### 개선 폭이 열려 있을 때

사용자가 제시한 예시와 반드시 지킬 조건을 구분한다. “캐시를 없애면 될까?”라면 그 제안이 없었어도 의심했을 원인을 함께 조사한다. “캐시만 꺼서 확인해 줘”라면 지정한 실험 범위를 지킨다. 후속 요청에서도 바뀌지 않은 목표와 기존 성공 사례를 유지한다. 수치만 개선되거나 같은 불편이 반복되면 평가 기준과 실제 결과부터 다시 대조한다.

[전역 지침](templates/AGENTS.md)은 첫 해법의 한계가 실제 제약인지 시험하도록 한다. 예를 들어 로그 처리를 빠르게 해 달라는 요청이라면 같은 결과를 100배 빠르게 내려면 어떤 반복을 아예 없앨 수 있는지 살핀다. 사용자가 매회 60초 이내를 요구했다면 그 조건으로 판정한다. 코드 길이만 줄이거나 필요한 일을 건너뛴 결과는 채택하지 않는다.

조사 중 자료가 빠졌다면 그 상태에서도 증명할 수 있는 범위를 확인한다. 회귀 테스트라면 같은 원인으로 실패할 수 있는 다른 순서와 입력을 찾는다. 교정처럼 범위가 고정된 요청은 지정한 부분만 처리한다. 이 원칙은 운영 프로필에서 `work`가 꺼져 있어도 적용된다.

### 스킬에서 방법을 고를 때

[인터뷰](skills/interview-me/SKILL.md)는 중요한 목표나 취향이 불분명할 때 쓴다. 추천이나 판단을 맡기면 근거를 비교해 직접 선택한다. [디자인](skills/design-direction/SKILL.md)에서는 시안 수·형식, 기본 키와 복구 방식을 요청과 제품에 맞춘다. `refactor`는 테스트가 부족할 때 기존 동작을 먼저 기록하고 중복된 판단을 줄이는 방법을 비교한다. 여러 호출자가 같은 규칙을 쓰면 우선순위가 갈리는 입력과 호출자별 예외를 함께 검사한다.

[외부 스킬 수정 내역](templates/skill-updates)은 기존 빌드 체계와 버전을 존중하고 검증이 막힌 작업을 분리한다. 배포 규칙은 개수가 같아도 빠지거나 잘못 포함된 대상을 확인한다. OAR은 파일 제공자와 조건, 우선순위, 실제 재생을 구분한다. [다단계 비교](docs/task-scope.md#스킬-9개-변경-전후)는 전역 지침을 고정하고 확인한 결과다.

### 프로젝트를 이어서 작업할 때

[work](skills/work/SKILL.md)는 여러 단계의 구현과 인수인계, 성능 실험, 설치·복구에 적용한다. 단순한 수정은 해당 동작만 검증한다. 프로젝트의 합의된 판정 기준을 유지하고 [성능 비교](skills/work/references/performance.md)와 [설치·복구](skills/work/references/operations.md)를 구분한다. 후속 변경으로 검증본을 혼동할 수 있으면 [체크포인트 검사](skills/work/references/checkpoint.md)로 Git 상태와 지정한 산출물을 대조한다. 자동 커밋이나 파일 정리는 하지 않는다.

[동작 검증](skills/work/references/verification.md)은 같은 검사로 버그 수정 전 실패와 수정 후 통과를 확인한다. [리팩터링](skills/work/references/refactoring.md) 전에 유지할 동작을 고정한다. [중단한 작업을 재개](skills/work/references/lifecycle.md)할 때는 실제로 반영된 단계를 먼저 확인한다.

지침이나 스킬의 동작을 바꿀 때는 [행동 비교](skills/work/references/evaluation.md)를 따른다. 스킬명을 알려주지 않은 과제와 적용 대상이 아닌 과제를 함께 비교하고, 실제로 읽은 문서와 최종 판단을 따로 확인한다. Windows와 WSL이 같은 원본을 읽으므로 전역 변경은 공유 경로 밖에서 검수한다.

실제 작업에서 필요한 스킬을 제때 선택했는지 비교할 때는 [스킬 자동 선택률과 누락률 측정 기준](docs/skill-selection.md)을 참고한다.

사용자가 다시 짚어야 했던 문제와 독립 검수에서 발견한 문제는 [주변 작업 누락과 터널 시야의 측정 기준](docs/task-scope.md)에 따라 따로 비교한다.

새 프로젝트에서 첫 구현을 하거나 기존 프로젝트의 기록을 찾기 어려울 때는 루트 `AGENTS.md`에 읽을 문서의 상대 경로와 우선순위, 검증 방법을 연결한다. 별도 기록이 없는 작은 프로젝트라면 여기에 간략히 적는다. 질문이나 단발성 수정만으로 파일을 만들지 않는다.

현황은 한 곳에서 갱신한다. 예를 들어 가져오기 단계를 마치고 내보내기로 넘어가면 기존 일지와 링크를 그대로 두고, 현황에서 내보내기 기록을 연결한다. 다음에 내보내기를 고치면 그 기록을 갱신한다. 실패한 접근은 관측 근거와 다시 시도할 조건을 함께 남긴다. 파일명과 폴더는 각 프로젝트의 기존 관례를 따른다.

### 디자인을 만들거나 검토할 때

조작이나 선택이 있는 작업은 [제작 중에 지킬 동작](skills/design-direction/SKILL.md#제작-중에-지킬-동작)을 정하고, 마감 후 같은 경로로 다시 확인한다. 예를 들어 검색 중 숨은 상대를 대조하고 돌아오는 과정이나, 추천을 받은 뒤 조건을 바꿨을 때 남아야 할 정보까지 살핀다.

[design-direction](skills/design-direction/SKILL.md)은 [HTML 글 꾸미기](skills/design-direction/references/publications.md#html-글-꾸미기)에서 독자가 왕복하며 대조하던 내용을 한자리에 모은다. 사진은 판단할 곳에 놓고 수치 곁에는 무엇을 잰 값인지 밝힌다. [선택 기준](skills/design-direction/references/publications.md#선택-기준과-행동-연결하기)과 주의사항은 처음 행동을 권하기 전에 보여 준다. 게시용 본문과 미리보기의 사실·링크를 원문과 대조한다. 짧은 요청에도 스킬을 지정하려면 `$design-direction 이 글을 HTML로 예쁘게 꾸며 줘.`처럼 쓴다.

[업무·관리 GUI](skills/design-direction/references/interfaces.md#작업용-gui의-설계-순서)는 사용자가 고른 기준 화면의 구조와 동작에서 시작한다. 여러 문제의 원인과 조치, 다른 항목에 생기는 영향을 함께 보여 준다. 평소에도 어떤 값이 왜 적용됐는지 양쪽 항목에서 확인하고 그 자리에서 바꿀 수 있게 한다. [실제 조작](skills/design-direction/references/interfaces.md#핵심-작업을-끝까지-해-보기)은 검색과 변경, 잘못 바꾼 한 건의 복구까지 확인한 뒤 같은 작업 공간 안에서 시각적으로 다듬는다.

[결과를 확인하는 도구](skills/design-direction/references/interfaces.md#실행-결과와-다음-행동)는 사용자가 돌아왔을 때 가장 궁금한 결과를 앞세운다. 실행 전후, 대상 전환, 일부 처리와 복구에서 제목·근거·주요 명령을 대조한다. 화면을 보지 못한 시험에서는 확인한 동작과 구조만 보고한다.

반복 제작 시 [본문 순서 검사](skills/design-direction/scripts/check-order.py)의 `--scan`으로 실행 뒤에 밀린 제한·제외 표현을 찾는다. 처음 신청과 기존 신청 변경 등 경로마다 `--before`로 조건과 실행 순서를 검사한다. `--entry`로 상위 제목부터 다시 읽고 `--alias`로 다른 표현의 권유도 확인한다. 한 절 안에서만 확인할 때는 `--section`을 쓴다. 유지를 고른 사람에게 초기화를 권하는 등 서로 모순되는 표현은 `--avoid`로 지정하고 문맥을 읽는다. 첫 링크 전에는 선택 조건과 대표 결과가 함께 남는지 본다. `--literal`로 경로·명령의 공백과 구분자까지 원문과 대조한다.

[화면 문구 검사](skills/design-direction/scripts/check-copy.cjs)의 `--scan`은 기존 오류 원문과 화면 전달 경로의 후보를 보여 준다. 두 도구의 검색 결과는 직접 읽고 실제 조건으로 검사한다. `checkStates`는 주제목 중복과 비활성 명령 지시, 강조와 기본 키가 각각 잘못 연결된 경우를 찾는다. `expectedEnter`를 생략하면 기존처럼 주 명령을 따르고, 별도로 지정하면 검색창처럼 다른 동작을 검사할 수 있다. `null`은 기본 동작이 없다는 뜻이다. `explicit:true`일 때는 자동 실행을 금지한다. `checkCases`는 미리 정한 복합 상태와 전달한 출력을 대조하고 누락된 상태와 최소 행 수 미달을 표시한다. 구별할 상태를 `distinctFrom`, 주제목에 남길 정보를 `requireTitle`, 제목·안내에서 확인할 대상을 `requireInfo`로 지정할 수 있다. 한 조건만 바꾼 반례와 이전에 잘되던 경로를 최종 파일에서 함께 검사한다.

편집기는 대상에 따라 쓸 수 없는 필드와 값을 입력한 뒤에야 알 수 있는 오류를 구분한다. 계산·신청 결과에 필요한 수정 방법은 원자료로 정하고 `checkFeedback`으로 갱신된 안내에서 확인한다. 취소 후 다시 실행할 때 새 입력이 복원값과 같아져도 남는지 확인한다. 외부 기록에 옮긴 값도 다시 맞추도록 안내한다. 코드와 자산은 제출 파일 그대로 검증하며 컴파일과 화면 검사를 구분한다.

[장면과 움직임](skills/design-direction/references/scenes.md)은 HTML 실시간 장면과 Blender 영상에서 빛과 재질, 접지, 행동 이후 주변 변화, 카메라와 소리를 연결한다. 가장 어색한 순간을 고친 뒤 전후와 최종 재생을 다시 확인한다.

직접 비교한 자료가 있으면 외형과 사용성에서 각각 고른 원본을 대조한다. [재시험](skills/work/references/evaluation.md#개인-비교작을-기준으로-시각-결과를-다시-시험할-때)에서는 과거 선호와 동일 조건으로 새로 제작한 결과를 구분한다. 전역 지침과 디자인 스킬의 제작 절차는 `work`가 비활성인 환경에서도 쓸 수 있다.

확정된 시안은 그대로 따르고 문구나 기능만 수정할 때는 기존 디자인을 보존한다. 실제 크기의 가독성과 한글 인쇄 결과를 매체별로 확인한다. Figma 시안을 구현하거나 편집 가능한 Figma 파일이 필요한 경우에 해당 전문 도구를 연결한다.

[프로젝트 디자인 기준](skills/design-direction/references/system.md)은 기존 컴포넌트와 토큰의 출처를 확인하고, 새 명세가 필요할 때의 예시와 검증 방법을 설명한다. [선택 도구 준비](docs/dependencies.md#디자인-검사-도구)는 각 환경에서 따로 한다.

## 처음 설치할 때

Windows에서 Git, Python 3.11 이상, Node.js와 npm을 준비한다. WSL에도 Linux용 Python 3.11 이상과 Node.js, npm이 필요하다. Windows와 WSL에서 각각 해당 환경의 npm으로 CLI를 설치한다. 검증한 CLI는 `0.179.0`이다. 기존 CLI를 유지하려면 npm 설치 단계는 건너뛴다.

Windows PowerShell에서 다음을 실행한다. 예시 경로는 옮겨도 된다. WSL에서도 읽을 수 있는 Windows 로컬 드라이브에 복제한다.

```powershell
npm.cmd install -g @openai/codex@0.179.0
git clone https://github.com/servaltullius/codex-skills.git
Set-Location codex-skills
.\scripts\install-windows.ps1 plan
.\scripts\install-windows.ps1 apply
.\scripts\install-windows.ps1 check
```

WSL 터미널에서 같은 복제본으로 이동한다. `command -v node npm`이 Linux 실행 파일을 가리키는지 확인한다. Windows 저장소 안에서 `wsl.exe`를 실행하면 같은 위치에서 시작할 수 있다.

```bash
command -v node npm
npm install -g @openai/codex@0.179.0
bash scripts/install-wsl.sh plan
bash scripts/install-wsl.sh apply
bash scripts/install-wsl.sh check
```

위 명령은 아래 공용 스킬과 전역 지침, 프로필, 실행기를 설치한다. **기존 PC와 같은 환경을 한 번에 복원하려면 먼저 [전체 복원](docs/recovery.md)을 읽는다.** 계정에 기본 모델이 없으면 양쪽 명령에 `--model`과 사용 가능한 모델명을 붙인다. 기존 설정값과 실제 폴더는 보존한다. 다른 값을 발견하면 `REVIEW`로 표시한다.

- [design-direction](skills/design-direction/SKILL.md)은 웹·데스크톱·게임 UI와 문서·슬라이드에서 용도에 맞는 배색과 구성을 정하고 한글 가독성을 점검한다. 예를 들어 `$design-direction 파일 비교 도구의 첫 화면을 디자인해 줘`로 호출한다. [배색 도구](skills/design-direction/scripts/palettes.py)는 Python 표준 라이브러리만 사용하며 이력을 저장하지 않는다.
- [evidence-debug](skills/evidence-debug/SKILL.md)는 로그·덤프·반복 실험을 통해 간헐적 충돌과 멈춤의 원인을 좁힌다.
- [interview-me](skills/interview-me/SKILL.md)는 새 기능이나 기존 기능의 개선 방향이 모호할 때 한 번에 한 가지씩 물어 성공 기준과 제외 범위를 정리한다. “전투를 더 묵직하게”, “UI를 더 편하게” 같은 요청이나 반복 수정 후에도 무엇이 아쉬운지 불분명한 경우에 쓴다. 현황 분석·오류 진단·명확한 수정·즉시 실행에는 자동으로 개입하지 않는다. 직접 부르려면 `$interview-me 작업 기록 도구로 뭘 해결하고 싶은지 같이 정리해 줘`처럼 요청한다. [원저작물과 MIT 고지](skills/interview-me/LICENSE-original.txt)
- [jungbung-voice](skills/jungbung-voice/SKILL.md)는 “이 후기를 징빙이 말투로 고쳐줘”나 “갸짐비 말투로 써주”처럼 요청하면 낱말과 말끝, 호흡을 함께 다듬는다. [게시글 용례](skills/jungbung-voice/references/usage.md)를 참고해 특갤에서는 특붕이·특빙이, 툴챈에서는 툴붕이·틸빙이처럼 호칭을 고른다. 사용자가 지정한 이름, 제보자 소속, 실제 인용과 수치, 실험 조건은 유지한다. 직접 부를 때는 `$jungbung-voice`를 쓴다.
- [nexus-api](skills/nexus-api/SKILL.md)는 Windows 자격 증명 관리자에 저장한 키로 두 환경에서 Nexus Mods 인증과 API 조회를 수행한다. Windows용 PowerShell 7이 필요하다. 새 PC에서는 [키 등록 절차](docs/recovery.md#nexus-mods-api)를 확인한다.
- [opus-final-review](skills/opus-final-review/SKILL.md)는 구현과 자체 검증을 마친 뒤 Claude Opus 5.6 XHigh에 읽기 전용 검수를 한 번 요청한다. 해당 환경에 PowerShell 7.3 이상과 로그인된 Claude Code CLI 2.1.354 이상이 필요하다. 외부 검수가 허용된 프로젝트에서 사용한다.
- [skyrim-devbench](skills/skyrim-devbench/SKILL.md)는 Claude와 함께 쓰는 대기열에서 차례를 받고, MO2 공용 잠금과 실행 소유권, DevBench 상태를 확인한 뒤 게임 동작을 시험한다. 대기열 도구는 `~/.claude/skills/pc-queue`에 따로 설치하며, 없으면 잠금만 쓴다. 키보드, 마우스, 휠과 카메라 입력은 [SPS DevBench Controls](https://github.com/servaltullius/SPS-DevBench-Controls)에서 별도 관리한다.

## 선택 훅

설치기는 훅을 켜지 않는다. 쓰려면 `%USERPROFILE%\.codex\hooks.json`(WSL은 `~/.codex/hooks.json`)에 등록한 뒤 Codex 앱의 Settings > Hooks나 CLI의 `/hooks`에서 검토하고 신뢰한다. 신뢰하기 전에는 실행되지 않는다. 세 훅 모두 Python 표준 라이브러리만 사용한다.

- [language_guard.py](scripts/hooks/language_guard.py)는 최종 답변을 보낼 때 한 턴에 한 번만 재검토를 요청한다. 진행 중에 이미 보낸 메시지는 검사하지 못한다.
  - 같은 턴의 마지막 요청이 “계속 진행해 줘” 같은 짧은 진행 지시이고 답변에 다음 단계 제안이 보이면, 원래 승인 범위에서 미완료 작업이 남았는지 다시 판단하게 한다. 새 권한을 주지 않는다. 대화 기록이나 턴 식별자가 없으면 이 점검을 건너뛴다. 문구로 판별하므로 놓치거나 불필요하게 다시 확인할 수 있다.
  - 코드·URL 밖에 한자가 세 글자 이상 이어지면 한국어로 다시 쓰게 한다. 답에 일본어 가나가 있거나, 사용자가 그 턴에 한자를 쓰거나 중국어·일본어·한자·번역을 요청했으면 언어 검사를 통과시킨다.
- [publish_gate.py](scripts/hooks/publish_gate.py)는 `Bash`와 context-mode의 `ctx_execute`·`ctx_batch`(MCP 접두사 포함)에 적용하는 PreToolUse 훅이다. GitHub 릴리스, 저장소 공개 생성·공개 범위 변경·삭제·포크, 공개 gist, 이슈·PR 쓰기, 워크플로 실행, `gh api` 쓰기와 GraphQL mutation, 태그·강제·삭제 푸시, Nexus Mods 게시를 실행 전에 막고 승인 확인과 독립 검토를 요구한다.
  - 셸과 배치에서는 `bash -c`, `pwsh -Command`, `cmd /c`, `wsl`로 감싼 명령도 본다. 일반 브랜치 푸시, 조회용 `gh` 명령, 따옴표 안의 명령을 출력·검색하는 `echo`·`rg`는 통과한다. 배치는 `commands` 전체를 검사하고 검색용 `queries`는 제외한다.
  - Python·JavaScript 등에서는 명령 문자열, 인자 배열, `api.nexusmods.com` 대상 쓰기 요청을 찾는다. 코드를 실행하지 않고 판별하므로 동적으로 조립한 명령은 놓치거나 예시 문자열을 차단할 수 있다.
  - 검토 후 거부 사유에 나온 `CODEX_PUBLISH_REVIEWED=<해시>`를 명령 앞에 붙인다. PowerShell은 `$env:CODEX_PUBLISH_REVIEWED='<해시>';`, 스크립트는 첫 줄에 `# CODEX_PUBLISH_REVIEWED=<해시>` 또는 `// CODEX_PUBLISH_REVIEWED=<해시>`를 쓴다. 배치는 한 명령에 표시한다. 코드나 배치의 명령·순서가 바뀌면 다시 검토한다.

- `hold_for_measurement.py`는 다른 세션이 공용 대기열에서 단독 측정(`pcq.py --alone`)을 하는 동안 새 셸 명령을 붙잡고, 측정이 끝나면 시작하게 하는 PreToolUse 훅이다. Claude와 함께 쓰는 파일이라 이 저장소가 아니라 `~/.claude/skills/global/hooks`에 있다. 명령 하나를 한 시간까지 붙잡으므로 `timeout`을 3700으로 적는다. 대기열 도구가 없는 PC에는 등록하지 않는다.

저장소를 `G:\projects\codex-skills`에 복제했다면 다음처럼 등록한다. `<사용자>`는 Windows 사용자 폴더 이름으로 바꾼다. Windows는 `commandWindows`, WSL은 `command`를 사용하므로 WSL의 `~/.codex/hooks.json`은 Windows 파일에 심볼릭 링크로 연결해도 된다.

```json
{
  "hooks": {
    "Stop": [{"hooks": [{"type": "command", "timeout": 10,
      "command": "python3 -I /mnt/g/projects/codex-skills/scripts/hooks/language_guard.py",
      "commandWindows": "py -3 -I \"G:\\projects\\codex-skills\\scripts\\hooks\\language_guard.py\""}]}],
    "PreToolUse": [{"matcher": "^(Bash|(.*__)?ctx_(execute|batch))$", "hooks": [{"type": "command", "timeout": 10,
      "command": "python3 -I /mnt/g/projects/codex-skills/scripts/hooks/publish_gate.py",
      "commandWindows": "py -3 -I \"G:\\projects\\codex-skills\\scripts\\hooks\\publish_gate.py\""}]},
      {"matcher": "^Bash$", "hooks": [{"type": "command", "timeout": 3700, "statusMessage": "다른 세션의 측정이 끝나기를 기다림",
      "command": "python3 -I /mnt/c/Users/<사용자>/.claude/skills/global/hooks/hold_for_measurement.py",
      "commandWindows": "py -3 -I \"C:\\Users\\<사용자>\\.claude\\skills\\global\\hooks\\hold_for_measurement.py\""}]}]
  }
}
```

## 설치를 검사할 때

```powershell
.\scripts\validate.ps1 -WithWsl
.\scripts\validate.ps1 -WithWsl -Live -CurrentProfile
```

첫 명령은 배색 후보와 명암비를 검사하고, 임시 홈에서 설치, 재실행, 설정 보존, 충돌 차단, 링크 복구와 Windows 잠금 스크립트를 검사한다. PowerShell 7이 있으면 Nexus 헬퍼도 가짜 키로 시험한다. `-Live -CurrentProfile`은 현재 운영 구성까지 검사한다. 기존 전체 설치 기준을 검사하려면 `-CurrentProfile`만 빼고, 기본 설치만 했다면 각 설치기의 `check`를 쓴다. 검사는 게임을 실행하거나 실제 Nexus 키를 읽지 않는다.

## 공개 범위

공개 저장소에는 직접 관리하는 스킬, 설정 템플릿, 설치 코드와 외부 구성 요소의 출처·해시가 있다. `fetch-deps.py`로 공식 배포 파일 네 개를 다시 받을 수 있다. 이전 PC의 외부 스킬과 전용 보조 도구를 그대로 되살리려면 별도 보관한 복구 폴더가 필요하다.

로그인 정보, API 키, 세션·메모리 데이터베이스, 실제 프로젝트 목록, 앱 승인 내역, 게임·세이브·모드 구성은 포함하지 않는다. 각 계정은 새 기기에서 로그인한다. 공개 기본 설치는 Windows 새 프로필에 `workspace-write`와 `on-request`를 사용한다.
