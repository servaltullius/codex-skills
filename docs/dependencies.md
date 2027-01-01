# 복원 기준과 외부 구성 요소

2026-12-12의 Windows + Ubuntu 24.04 WSL 구성에서 2026-12-19에 Codex와 houseCARL 기준을 갱신했다. 추가 버전과 경로는 [구성 요소 목록](../templates/components.json)에 기록했다. 해시는 선택한 파일의 상대 경로와 바이트를 기준으로 계산한다.

| 구성 | 기준 | 복원 방법 |
| --- | --- | --- |
| Codex | Windows 앱 26.1215.4371.0, 양쪽 CLI 0.179.0 | 각 OS에서 별도 설치하고 로그인한다. WSL의 비대화형 실행기는 nvm 기본 버전의 CLI를 사용한다. |
| [houseCARL](https://github.com/Avick3110/houseCARL/releases/tag/v2.2.3) | 2.2.3 | 배포 ZIP의 서버와 전문 스킬 8개, 로컬 진입 스킬 1개를 `prepare-windows.ps1 -InstallTools`로 설치할 수 있다. MO2 연동은 해당 인스턴스에서 확인한다. |
| [Cua Driver](https://github.com/trycua/cua/tree/main/libs/cua-driver/rust) | 0.73.1 | Windows 드라이버는 별도 설치한다. 복구 폴더는 스킬과 정션을 복원한다. 기본 Computer Use를 우선한다. |
| [GhidraMCP](https://github.com/LaurieWired/GhidraMCP/releases/tag/2.0) | 2.0.0 | uv 도구는 배포 ZIP의 wheel과 pyghidra 3.1.0을 사용한다. [지연 연결](ghidra.md)에 필요한 Ghidra 12.1.4, Java, 확장, 사용자 분석 프로젝트는 별도 준비한다. |
| [DevBench](https://github.com/alandtse/devbench/releases/tag/v1.46.0) | 공식 1.46.0 | 같은 릴리스의 모드와 Windows 브리지를 사용한다. |
| [SPS Controls](https://github.com/servaltullius/SPS-DevBench-Controls/releases/tag/v1.1.0) | 1.1.0 프리릴리스 | `SPSControls-1.1.0-candidate.zip`을 DevBench와 별도 모드로 설치한다. [대상 런타임](https://github.com/servaltullius/SPS-DevBench-Controls/tree/v1.1.0)에 맞는 SKSE와 Address Library가 필요하다. 이전 버전과 동시에 활성화하지 않는다. |

[houseCARL용 로컬 지침](../templates/housecarl)은 배포본에서 빠진 진입 스킬을 제공하고 KID의 버전별 사용법을 구분한다. KID 진입 문서에 모든 버전이 공유하는 검증 절차를 두고, 4.1.0 본문은 `kid-authoring/guide.md`로 옮겨 해당 버전의 배포 확인법을 보완한다. KID 3.4.0에는 [4.0.0에서 도입한 ExclusiveGroup](https://github.com/powerof3/Keyword-Item-Distributor/releases/tag/v4.0.0)을 적용하지 않는다. 나머지 전문 스킬은 Codex 검사를 위해 YAML의 `compatibility`를 `metadata.compatibility`로 옮긴다. 구성 요소 목록의 해시는 이 변환을 마친 설치본 기준이다.

[짧은 설명 7개](../templates/housecarl/descriptions.json)를 적용한 뒤 [외부 스킬 수정 내역](../templates/skill-updates)으로 전문 스킬 6개를 갱신한다. `refactor`는 WSL 복구본을 바탕으로 양쪽에 별도로 적용한다. 원본 ZIP과 백업은 그대로 둔다.

[구성 요소 목록](../templates/components.json)의 `base_sha256`은 기존 설치본, `sha256`은 배포할 최종 폴더의 지문이다. 백업은 자체 명세와 두 기준값 중 하나에 일치해야 한다. 수정 파일마다 원본 바이트의 SHA-256이 맞을 때만 원본 1행부터 세는 `start`에서 `remove`줄을 `text`로 교체한다. 아래쪽부터 적용하고 기존 줄바꿈을 유지한다. 설치 도중 일부 파일만 새 버전이어도 최종 폴더 전체가 기준과 일치해야 쓰기 계획을 만든다. 외부 버전이 바뀌면 파일의 내용과 위치, 보존할 동작을 검토한 뒤 수정 내역과 기준 해시를 함께 갱신한다.

## 복구 폴더가 없을 때

기본 프로필과 직접 관리하는 스킬은 공개 저장소만으로 복원할 수 있다. `fetch-deps.py`로 houseCARL, GhidraMCP, DevBench와 SPS Controls의 원본 배포 파일을 받을 수 있다. Windows에서 필요한 프로그램을 먼저 설치하고 각 설치기에서 `--full`을 사용하면 로컬에 존재하는 MCP와 외부 스킬을 연결하고 누락된 구성 요소를 보고한다.

출처가 확인된 WSL 스킬은 `components.json`의 원본 경로에서 해당 스킬 디렉터리를 `~/.agents/skills/<이름>`으로 가져올 수 있다. 업스트림 최신 버전은 과거 사본과 다를 수 있다. `browser`, `code-review-workflows`, `codeagent`, `harness`, `codeagent-wrapper`는 로컬 사본이 정확한 복원 기준이다. Windows의 비활성 `karpathy-guidelines`와 로컬 Ghidra 실행기 2개 및 WSL 중계 스크립트도 복구 폴더에서 가져온다. 이 저장소는 외부 스킬이나 실행 파일 전체를 재배포하지 않는다.

`refactor`의 경우 출처만 같아서는 복구할 수 없다. [기준 지문](../templates/components.json)의 `wsl.refactor`에 등록된 구판 또는 개선판만 사용한다. 업스트림 최신본이 다르면 `--skills-only`와 `--current-profile`은 적용 전에 멈춘다. 개인용 스킬 복구 폴더의 `wsl/refactor`나 일치하는 설치 사본을 사용한다. 지문이 다른 사본은 별도 보관하고, 검증할 원본이 없으면 직접 관리하는 스킬만 기본 프로필로 연결한다.

## MCP와 앱

| 이름 | Windows 앱과 CLI | WSL |
| --- | --- | --- |
| `openaiDeveloperDocs` | HTTPS | 기본 등록 없음 |
| `housecarl` | 사용자 로컬 서버 | 같은 Windows 서버, `--contentRoot`와 작업 폴더 지정 |
| `ghidra` | Windows 실행 파일 | 같은 실행 파일을 WSL 경로로 호출 |
| `ghidra-se`, `ghidra-ae17` | 운영 프로필은 지연 연결, 일반 `--full`은 8091·8092 직접 연결 | Windows Python 사용. 운영 프로필은 공용 지연 중계기, 일반 `--full`은 기존 브리지 |
| `devbench-se` | MO2의 브리지를 `--game se`로 호출 | 같은 파일의 WSL 마운트 경로 |
| `node_repl` | 앱이 만든 런타임과 파이프 | 복원 대상에서 제외 |

[앱 플러그인 선택](../templates/plugins.toml)은 앱 설치와 계정에서 제공하는 기능에 따라 달라진다. 앱 실행 후 Computer Use와 문서 도구를 확인한다. 프로젝트별 신뢰 설정, 인증, 앱별 접근 허용은 새 기기에서 직접 결정한다.

## 디자인 검사 도구

2026-12-18에 확인한 선택 구성이다. 저장소의 배색·대비 계산에는 Python 표준 라이브러리만 필요하다. 아래 도구는 복원기가 자동으로 설치하지 않는다. 각 OS에서 Node.js 20 이상과 npm을 준비하고, 전용 폴더에 설치한다. PowerShell에서 npm 스크립트 실행이 제한된 경우 `npm.cmd`를 쓴다.

```text
npm install --prefix "$HOME/.codex-skills/design-tools" --ignore-scripts --save-exact @google/design.md@0.5.0 korean-report-skills@1.20.1 axe-core@4.11.1
```

- [Google DESIGN.md](https://github.com/google-labs-code/design.md)는 같은 형식의 명세에 사용한다. 기존 프로젝트의 명세를 자동으로 변환하지 않는다.
- [Korean Report Skills](https://github.com/JangHyun-bin/korean-report-skills)의 문체 검사에서는 `kiwipiepy`를 사용한다. Windows는 Python 3.13과 기존 0.21.0, WSL은 전용 가상 환경의 0.24.0에서 확인했다. `uv`가 있는 WSL에서는 아래처럼 준비할 수 있다. 일반 문서에서 전용 표시가 없는 문장은 검사를 통과해도 수동으로 확인한다.
- [axe-core](https://github.com/dequelabs/axe-core)는 프로젝트의 Playwright 테스트에서 별도 로컬 페이지를 검사할 때 쓴다. 브라우저와 Playwright는 이 명령에 포함되지 않는다. 실제 동작과 명암, 화면 잘림은 렌더링 후 확인한다.

```bash
uv venv "$HOME/.codex-skills/design-tools/.venv"
uv pip install --python "$HOME/.codex-skills/design-tools/.venv/bin/python" kiwipiepy==0.24.0
```

[실행 예시와 결과 해석](../skills/design-direction/references/system.md#선택-검사-도구)을 참고한다. npm의 설치 폴더와 잠금 파일은 사용자 환경에 남는다. 이 구성은 Figma 연결이나 외부 파일 생성을 요구하지 않는다.
