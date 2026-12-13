# Codex Skills · Windows + WSL

한 번 복제한 저장소에서 Windows와 WSL이 같은 스킬을 읽는다. 한국어 전역 지침과 세 가지 Codex 설정, Skyrim SE 검증 절차를 함께 관리한다.

| 환경 | 설정 위치 | 공유 방식 |
| --- | --- | --- |
| Windows 앱과 일반 CLI | `%USERPROFILE%\.codex` | `.agents\skills`에 디렉터리 정션을 만든다. |
| Windows 격리 CLI | `%USERPROFILE%\.codex-cli` | 별도 설정과 쓰기 범위를 사용한다. 사용자 스킬은 공유한다. |
| WSL 네이티브 CLI | `~/.codex` | 자체 설정을 유지하고 Windows의 전역 지침과 스킬에 심볼릭 링크를 건다. |

[전체 복원 순서](docs/recovery.md) · [버전과 외부 의존성](docs/dependencies.md) · [변경 기록](CHANGELOG.md)

## 처음 설치할 때

Windows에서 Git, Python 3.11 이상, Node.js와 npm을 준비한다. WSL에도 Linux용 Python 3.11 이상과 Node.js, npm이 필요하다. Windows의 일반 CLI와 WSL의 Linux CLI는 각 환경에서 따로 설치한다. 검증한 CLI는 `0.177.1`이다. 기존 CLI를 유지하려면 npm 설치 단계는 건너뛴다.

Windows PowerShell에서 다음을 실행한다. 예시 경로는 옮겨도 된다. WSL에서도 읽을 수 있는 Windows 로컬 드라이브에 복제한다.

```powershell
npm.cmd install -g @openai/codex@0.177.1
git clone https://github.com/servaltullius/codex-skills.git
Set-Location codex-skills
.\scripts\install-windows.ps1 plan
.\scripts\install-windows.ps1 apply
.\scripts\install-windows.ps1 check
```

WSL 터미널에서 같은 복제본으로 이동한다. `command -v node npm`이 Linux 실행 파일을 가리키는지 확인한다. Windows 저장소 안에서 `wsl.exe`를 실행하면 같은 위치에서 시작할 수 있다.

```bash
command -v node npm
npm install -g @openai/codex@0.177.1
bash scripts/install-wsl.sh plan
bash scripts/install-wsl.sh apply
bash scripts/install-wsl.sh check
```

위 명령은 아래 공용 스킬과 전역 지침, 프로필, 실행기를 설치한다. **기존 PC와 같은 환경을 한 번에 복원하려면 먼저 [전체 복원](docs/recovery.md)을 읽는다.** 계정에 기본 모델이 없으면 양쪽 명령에 `--model`과 사용 가능한 모델명을 붙인다. 기존 설정값과 실제 폴더는 보존한다. 다른 값을 발견하면 `REVIEW`로 표시한다.

- [design-direction](skills/design-direction/SKILL.md)은 웹·데스크톱·게임 UI와 문서·슬라이드에서 용도에 맞는 배색과 구성을 정하고 한글 가독성을 점검한다. 예를 들어 `$design-direction 파일 비교 도구의 첫 화면을 디자인해 줘`로 호출한다. [배색 도구](skills/design-direction/scripts/palettes.py)는 Python 표준 라이브러리만 사용하며 이력을 저장하지 않는다.
- [evidence-debug](skills/evidence-debug/SKILL.md)는 로그·덤프·반복 실험을 통해 간헐적 충돌과 멈춤의 원인을 좁힌다.
- [nexus-api](skills/nexus-api/SKILL.md)는 Windows 자격 증명 관리자에 저장한 키로 두 환경에서 Nexus Mods 인증과 API 조회를 수행한다. Windows용 PowerShell 7이 필요하다. 새 PC에서는 [키 등록 절차](docs/recovery.md#nexus-mods-api)를 확인한다.
- [skyrim-devbench](skills/skyrim-devbench/SKILL.md)는 MO2 공용 잠금, 실행 소유권과 DevBench 상태를 확인한 뒤 게임 동작을 시험한다. 키보드, 마우스, 휠과 카메라 입력은 [SPS DevBench Controls](https://github.com/servaltullius/SPS-DevBench-Controls)에서 별도 관리한다.

## 설치를 검사할 때

```powershell
.\scripts\validate.ps1 -WithWsl
.\scripts\validate.ps1 -WithWsl -Live
```

첫 명령은 배색 후보와 명암비를 검사하고, 임시 홈에서 설치, 재실행, 설정 보존, 충돌 차단, 링크 복구와 Windows 잠금 스크립트를 검사한다. PowerShell 7이 있으면 Nexus 헬퍼도 가짜 키로 시험한다. `-Live`는 전체 구성의 실제 설치 상태도 읽는다. 기본 설치만 했다면 각 설치기의 `check`를 쓴다. 검사는 게임을 실행하거나 실제 Nexus 키를 읽지 않는다.

## 공개 범위

공개 저장소에는 직접 관리하는 스킬, 설정 템플릿, 설치 코드와 외부 구성 요소의 출처·해시가 있다. `fetch-deps.py`로 공식 배포 파일 네 개를 다시 받을 수 있다. 이전 PC의 외부 스킬과 전용 보조 도구를 그대로 되살리려면 별도 보관한 복구 폴더가 필요하다.

로그인 정보, API 키, 세션·메모리 데이터베이스, 실제 프로젝트 목록, 앱 승인 내역, 게임·세이브·모드 구성은 포함하지 않는다. 각 계정은 새 기기에서 로그인한다. 공개 기본 설치는 Windows 새 프로필에 `workspace-write`와 `on-request`를 사용한다.
