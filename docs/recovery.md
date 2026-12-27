# Windows와 WSL 복원

## 전역 지침만 복원

저장소와 Python 3.11 이상만 있으면 [전역 지침 원본](../templates/AGENTS.md)을 복원할 수 있다. Windows PowerShell에서 복원할 커밋의 저장소 루트로 이동해 실행한다. `--guidance-only`는 설정, 권한, 스킬, MCP, 실행기를 변경하지 않는다.

```powershell
python -B -X utf8 scripts\restore.py plan --guidance-only --replace-guidance
python -B -X utf8 scripts\restore.py apply --guidance-only --replace-guidance
python -B -X utf8 scripts\restore.py check --guidance-only --replace-guidance
```

`--replace-guidance`를 쓰면 내용이 다른 기존 `%USERPROFILE%\.codex\AGENTS.md`를 `%USERPROFILE%\.codex-skills\backups\<시각>\.codex\AGENTS.md`에 백업하고 교체한다. 이 옵션을 빼면 기존 파일을 보존한다. Skyrim 빌드 경로는 기본적으로 `G:\skyrim-build\<프로젝트>`다. `%USERPROFILE%\.codex-skills\paths.json`에 `skyrim_build_root`가 있으면 해당 Windows 절대 경로를 사용한다. 빌드 폴더는 만들거나 옮기지 않는다.

WSL에서 이미 Windows 지침을 링크했다면 변경이 바로 반영된다. 링크가 없으면 Windows 복원 후 WSL에서 같은 저장소로 이동해 실행한다.

```bash
bash scripts/install-wsl.sh apply --guidance-only
bash scripts/install-wsl.sh check --guidance-only
```

WSL의 `~/.codex/AGENTS.md`에 별도 파일이나 다른 연결이 있으면 덮어쓰지 않고 중단한다. 기존 파일을 확인해 따로 보관한 뒤 다시 실행한다. 끊어진 링크만 복구할 때는 `apply`에 `--repair-links`를 추가한다. 지침에서 호출하는 [opus-final-review](../skills/opus-final-review/SKILL.md) 스킬과 Claude CLI는 별도로 준비해야 한다.

## 개인 역할만 복원

[역할 원본](../templates/windows-team/agents)은 한 곳에서 관리한다. 전역 지침과 달리 `~/.codex/agents`에는 환경별로 사본을 두므로 다음 명령을 양쪽에서 실행한다. 기존 모델 설정, 권한, 전역 지침, 스킬과 다른 이름의 역할은 건드리지 않는다.

```powershell
python -B -X utf8 scripts/restore.py plan --agents-only --replace-agents
python -B -X utf8 scripts/restore.py apply --agents-only --replace-agents
python -B -X utf8 scripts/restore.py check --agents-only --replace-agents
```

```bash
bash scripts/install-wsl.sh plan --agents-only --replace-agents
bash scripts/install-wsl.sh apply --agents-only --replace-agents
bash scripts/install-wsl.sh check --agents-only --replace-agents
```

`--replace-agents`를 붙이면 변경된 사본을 `UPDATE`로 표시한다. `apply`에서만 기존 파일을 각 홈의 `.codex-skills/backups/<시각>/.codex/agents/`에 보관하고 교체한다. 원본과 일치하는지 확인하려면 `check`에도 이 옵션을 준다. 옵션을 빼면 누락된 역할만 추가하고 내용이 다른 파일은 `KEEP`으로 보존한다. 전역 지침도 바꿀 때는 위의 지침 복원과 별도로 실행한다.

## 스킬 9개만 복원

현재 저장소를 고정 경로에 두고 **Windows에서 먼저**, 이어 WSL에서 실행한다. 모델·권한·전역 지침·개인 역할·활성화 설정은 건드리지 않는다. 기존 설치를 갱신할 때는 복구 폴더가 없어도 된다.

```powershell
.\scripts\install-windows.ps1 plan --skills-only
.\scripts\install-windows.ps1 apply --skills-only
.\scripts\install-windows.ps1 check --skills-only
```

```bash
bash scripts/install-wsl.sh plan --skills-only
bash scripts/install-wsl.sh apply --skills-only
bash scripts/install-wsl.sh check --skills-only
```

처음 설치하거나 파일이 빠졌다면 각 환경의 `plan`과 `apply`에 `--bundle <복구 폴더>`를 붙인다. Windows는 `windows/`의 전문 스킬 6개와 `wsl/refactor`를 읽고 WSL은 `wsl/refactor`를 읽는다. 각 폴더에 해당 `sha256.json`이 필요하다. WSL에서는 같은 복구 폴더의 마운트 경로를 쓴다. 설치 후 `check`는 복구 폴더 없이도 가능하다.

- `design-direction`과 `interview-me`는 양쪽에서 이 저장소를 참조한다. 이미 올바르게 연결했다면 저장소를 갱신하는 즉시 바뀐다.
- Windows의 `skse-plugin-authoring`, `open-animation-replacer`, `skypatcher-authoring`, `kid-authoring`, `mutagen-reference`, `spid-authoring`은 WSL과 공유한다. `refactor`는 각 홈에 별도 설치한다. 게임 파일·DLL·모드 설정은 변경하지 않는다.
- [기준 해시](../templates/components.json)에 등록된 구판과 개선판을 지원한다. 구판은 [수정 내역](../templates/skill-updates)을 적용해 최종 해시를 검증한다. 개인 수정이나 잘못된 링크가 있으면 `--skills-only`는 쓰기 전에 멈춘다. 교체 전 파일은 각 홈의 `.codex-skills/backups/<시각>/.agents/skills/`에 남긴다. 구판·개선판 파일이 섞였거나 일부가 빠졌다면 검증된 복구 폴더를 지정해 같은 명령으로 재개한다. 새 파일을 쓰다가 끊겨 내용이 잘렸다면 개인 수정과 구별할 수 없어 중단한다. 해당 스킬 폴더를 설치 경로 밖에 보관한 뒤 빈 대상에 복원하고 보관본의 변경을 대조한다.
- 예전 백업 안의 설치기는 그때의 지침을 복원한다. 개선판으로 복구할 때는 이 변경이 포함된 저장소의 설치기에 기존 복구 폴더를 지정한다. 스킬 전용 사본에는 전체 운영 환경용 외부 실행 파일과 패키지가 필요 없다.

## 기존 운영 설정 갱신

기존 설치를 유지하며 [운영 설정](../templates/current.toml)만 맞출 때 쓴다. Windows에서 먼저 실행한다. 프로젝트 파일 읽기 한도와 도구 결과의 한도를 조정하며 모델의 컨텍스트 크기와 자동 압축, 기존 접근·승인 정책은 건드리지 않는다. 일반 설치와 달리 기존의 알려진 값도 갱신한다. 별도 설정이나 다른 Ghidra 등록이 있으면 적용을 중단하므로 해당 값을 확인한다.

```powershell
python -B -X utf8 scripts/restore.py plan --runtime-only
python -B -X utf8 scripts/restore.py apply --runtime-only
python -B -X utf8 scripts/restore.py check --runtime-only
wsl.exe -d Ubuntu --exec bash scripts/install-wsl.sh plan --runtime-only
wsl.exe -d Ubuntu --exec bash scripts/install-wsl.sh apply --runtime-only
wsl.exe -d Ubuntu --exec bash scripts/install-wsl.sh check --runtime-only
```

- 위 명령과 함께 [전역 지침](#전역-지침만-복원)과 [역할 파일](#개인-역할만-복원)도 갱신한다. 설치된 Ghidra SE·AE17은 [지연 연결](ghidra.md)로 전환한다. 다른 MCP를 추가하지 않는다. WSL에만 전용 서버가 있거나 중계기 파일이 달라졌다면 Windows의 세 명령에 `--replace-relay`를 붙인다. 변경 내역을 검토하고 적용하면 기존 파일을 백업하고 `~/.codex/bin/ghidra_lazy.py`를 설치한다. Windows에 별도 서버 등록은 생성하지 않는다.
- Windows의 구형 `[computer_use.windows.always_allowed_app_ids]`가 무시된다는 경고를 확인했다면 Windows 쪽 세 명령에만 `--archive-legacy-app-ids`를 붙일 수 있다. 참인 항목만 있는 기존 표를 주석으로 보관한다. 앱 권한을 부여하지 않는다. 필요한 앱은 Codex에서 개별 확인한다.
- 이전 파일은 각 홈의 `.codex-skills/backups/<시각>` 아래 원래 상대 경로에 저장된다. 되돌릴 때는 변경 후에 추가한 값이 없는지 먼저 비교한다. 편집 중인 세션을 마친 뒤 해당 갱신 전 설정과 역할 파일, Windows의 전역 지침을 각각 복구한다. WSL 지침은 Windows 파일을 가리킨다. 새로 만든 중계기는 기존 등록을 복구하면 사용하지 않는다. 메모리 파일은 설정 복구와 별개로 보존된다.
- 새 대화에서 해당 프로젝트의 `codex debug prompt-input`으로 지침을 점검한다. 민감한 대화에서 메모리를 쓰지 않으려면 `/memories`에서 조정한다. [조건과 확인 결과](runtime.md)를 참고한다.

## 현재 운영 환경 복원

2026-12-21 복원 구성을 기준으로 12월 27일에 서브에이전트·전역 지침과 스킬 9개를 갱신했다. 이번 운영 백업처럼 `commit.txt`가 없는 작업 사본은 동봉된 `source`를 Windows와 WSL이 계속 읽을 수 있는 **고정 폴더**에 따로 복사한다. 예전 백업의 커밋에는 새 설치 모듈이 없다. 커밋이 명시된 백업은 해당 커밋을 복제해도 된다. 이 사본에는 Git 이력이 없다. 양쪽에서 스킬을 이 위치로 연결하므로 설치 후에도 옮기거나 지우지 않는다.

고정 폴더에서 [Windows 준비](#1-windows에서-준비)를 마치고, 기존 2·3단계의 설치 명령 대신 다음 명령을 사용한다. WSL에도 Linux용 Node.js와 Codex CLI를 준비한다.

**권한을 확인한다.** [운영 프로필](../templates/current.toml)은 Windows와 WSL 모두에 `danger-full-access`, `on-request`, `auto_review`를 지정한다. 파일 접근 제한이 풀리며 승인 검토가 필요한 경우 자동 검토를 사용한다. 모든 작업이 승인된다는 보장은 없다. 외부 자문 사전 승인은 추가하지 않는다.

| 항목 | Windows | WSL |
| --- | --- | --- |
| 메인 추론 강도 | XHigh | XHigh |
| 기본·sol_worker / astra_review / sol_deep | High / XHigh / Max | Windows와 동일 |
| 동시 하위 스레드 설정 | 6 | 6 |
| 메모리 사용·생성 | 켬, 외부 맥락 사용 시 생성 제외 | Windows와 동일 |
| 프로젝트 지침 / 도구 결과 | 32,768바이트 / 16,000토큰 | Windows와 동일 |
| 전역 지침, 스킬 설명 | 켬 | Windows와 동일 |
| 활성 커스텀 스킬 | 저장소 7개, houseCARL 계열 9개, refactor | 같은 17개 |
| 메인·기본 서브에이전트 모델 | GPT-6.3 Astra | GPT-6.3 Astra |
| 개인 에이전트 | 3개 설치, codex-team 비활성 | 같은 3개 설치, 일반 WSL 설치에서는 생략 |

전역 지침만 복원하면 모델 설정은 유지된다. 예전 프로필에서 옮길 때는 양쪽 `config.toml`의 `[agents].default_subagent_model`과 각 환경의 [개인 역할 파일](../templates/windows-team/agents)별 `model`을 확인한다. 설치기가 기존 값을 보존하므로 `Local override`나 `KEEP`이 나오면 백업 후 해당 항목을 대조한다. `sol_worker`와 `sol_deep`은 호환을 위해 유지한 호출명이며 실제 모델은 `gpt-6.3-astra`다.

모델이 같아도 역할 지침이 다를 수 있다. `check --current-profile`은 기존 역할 사본에 `KEEP`을 표시하고 이 차이만으로 실패하지 않는다. 양쪽에서 `check --agents-only --replace-agents`로 파일 전체를 대조한다. 변경할 사본을 확인한 뒤 [개인 역할만 복원](#개인-역할만-복원)의 `apply --agents-only --replace-agents`로 갱신한다.

Windows PowerShell에서 두 환경을 순서대로 복원한다. `$bundle`은 Windows와 WSL 자료가 모두 들어 있는 폴더이고 `$mo2`는 확인한 MO2 루트다. 복원 전에 각 `plan` 결과를 검토한다.

```powershell
$options = @('--current-profile', '--bundle', $bundle, '--mo2-root', $mo2)
.\scripts\install-windows.ps1 plan @options
.\scripts\install-windows.ps1 apply @options
.\scripts\install-windows.ps1 check @options
```

Windows 검사에서 미해결 항목이 없을 때 WSL로 넘어간다.

```powershell
$previousEncoding = [Console]::OutputEncoding
try {
    [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
    $linuxBundle = wsl.exe --exec wslpath -u $bundle
    if ($LASTEXITCODE -or !$linuxBundle) { throw 'WSL 경로 변환 실패' }
} finally { [Console]::OutputEncoding = $previousEncoding }
wsl.exe --exec bash scripts/install-wsl.sh plan --current-profile --bundle $linuxBundle
wsl.exe --exec bash scripts/install-wsl.sh apply --current-profile --bundle $linuxBundle
wsl.exe --exec bash scripts/install-wsl.sh check --current-profile --bundle $linuxBundle
.\scripts\validate.ps1 -WithWsl -Live -CurrentProfile
```

- `--current-profile`은 `--full`을 포함한다. `--match-access`, `--auto-consult`, `--guidance-only`, `--agents-only`, `snapshot`과 함께 쓸 수 없다. Windows의 `refactor`도 같은 복구 폴더의 `wsl/refactor`에서 해시 확인 후 설치한다.
- 운영 프로필의 `apply`는 `REVIEW`나 `BLOCKED`가 하나라도 있으면 쓰기 전에 중단한다. 기존 설정이 암묵적 권한 기본값을 사용하거나 명시된 값이 다르면 먼저 충돌을 검토한다. 원래 전역 지침을 바꾸려면 [전역 지침만 복원](#전역-지침만-복원)을 따른다.
- 이전 프로필에서 `Active skill disabled: jungbung-voice`가 나오면 해당 환경의 `~/.codex/config.toml`을 백업한다. 현재 운영 구성으로 맞추려면 `jungbung-voice`를 끈 `[[skills.config]]` 블록만 제거하고 `plan`을 다시 실행한다.
- 앱이 먼저 만든 설정에서 `Existing profile has no explicit`이 나오면 기존 `config.toml`을 백업한다. 전체 접근을 원할 때만 [운영 프로필](../templates/current.toml)의 권한 키 3개를 각 OS의 `config.toml` 최상단에 중복 없이 명시하고 다시 `plan`을 실행한다. 기존 권한을 유지하려면 기본 설치를 사용한다.
- 운영 프로필 복사 중 중단되면 같은 복구 폴더로 다시 `plan`한다. 이미 복사된 외부 스킬 파일이 검증된 원본과 같으면 빠진 파일만 채운다. 수정되거나 일부만 기록된 파일이 있으면 기존 폴더를 별도 보관한 뒤 빈 대상에 다시 설치한다.
- 로그인·키·개인 대화·메모리·앱이 발급하는 신뢰 값은 옮기지 않는다. `before`에 보관한 로컬 경로와 훅은 새 PC의 경로에 맞게 [선택 훅](../README.md#선택-훅)과 대조한 뒤 직접 신뢰한다. 별도 설치한 프로그램과 게임 환경은 [외부 의존성](dependencies.md)을 따른다.

## 전체 복원

기존 PC에서 만든 **복구 폴더**와 이 저장소의 같은 시점 커밋을 준비한다. 복구 폴더의 루트에 `windows`, `wsl`, `packages`가 있어야 한다. ZIP으로 보관했다면 먼저 압축을 푼다. 복구 폴더에는 로컬 실행 파일이 있을 수 있다. 신뢰할 수 있는 본인 사본만 사용하고 Git 저장소 밖에 둔다.

## 1. Windows에서 준비

Windows용 Codex 앱, Git, Python 3.13, Node.js 22와 npm, uv, 7-Zip을 설치한다. 기본 설치는 Python 3.11 이상으로도 된다. Windows CLI는 `npm.cmd install -g @openai/codex@0.179.0`로 준비한다. 복제한 폴더에서 실행한다. 아래 변수를 현재 PC에 맞춘다.

```powershell
$bundle = Join-Path $HOME 'CodexRecovery\restore'
$mo2 = Read-Host 'Windows MO2 root'
python scripts\fetch-deps.py $bundle --check
.\scripts\prepare-windows.ps1 -Bundle $bundle -InstallTools
```

`--check`는 오프라인 해시 검사다. 패키지가 누락되었으면 `python scripts\fetch-deps.py $bundle`로 받는다. 기존 파일이 다르면 해당 경로를 보고하고 멈춘다. `prepare-windows.ps1`은 브리지와 잠금 템플릿을 `staged\TOOLS`에 준비한다. `-InstallTools`를 붙이면 비어 있는 사용자 경로에 houseCARL 2.2.3 서버와 스킬 9개를 설치하고 uv로 GhidraMCP를 설치한다. uv 의존성 설치에는 인터넷이 필요할 수 있다. 이 과정에서 MO2와 게임을 시작하거나 수정하지 않는다.

houseCARL은 Windows x64 .NET 10 런타임을 사용한다. 새 설치의 기본 경로는 %LOCALAPPDATA% 아래의 `houseCARL\server`다. 기존 세션을 유지하며 별도 설치한 `houseCARL\server-2.2.3`에 실행 파일이 있으면 양쪽 복원기가 그 폴더를 우선한다. 기존 설정은 자동으로 교체하지 않으므로 Windows의 명령과 WSL의 명령·작업 폴더·`--contentRoot`가 같은 서버를 가리키는지 확인한다. 검증된 구판 스킬은 준비 단계에서 백업 후 갱신한다. 알 수 없는 기존 서버나 스킬 변경은 덮어쓰지 않는다.

설치와 복귀 후 양쪽에서 `codex mcp get housecarl`과 `codex debug prompt-input`으로 경로와 스킬 노출을 확인한다. 새 연결에서 `housecarl_load_order_status`로 서버 버전과 프로필을 점검한다. 실행 중인 연결은 이전 서버를 계속 쓸 수 있다.

**MO2를 복원한 환경**에서 먼저 실제 인스턴스, 기존 공용 잠금, 다른 사용자의 실행 여부를 확인한다. `staged\TOOLS\mo2-lock.ps1`을 MO2 루트의 `TOOLS`에 배치한다. 기존 스크립트가 이 파일과 다르면 백업한 뒤 바꾼다. 잠금 파일의 위치와 형식이 같아 이미 잡은 잠금은 유지된다. 공유 환경에서는 게임·MO2 시험 전에 [공용 잠금 절차](../skills/skyrim-devbench/references/session.md)를 따른다. 해당 버전의 DevBench 브리지를 `TOOLS\devbench-bridge\devbench-bridge.exe`에 두고 MO2 프로필에서 공식 DevBench와 SPS Controls를 각각 설치한다. `Stock Game\SkyrimSE.exe`를 쓰는 구조가 기준이다.

[외부 구성 요소](dependencies.md)에서 Cua Driver, Ghidra와 필요한 런타임을 확인한다. Codex 앱이 이미 실행 중이면 편집 중인 작업을 마친 뒤 설정을 복원한다. 실행 중 다른 프로세스가 같은 파일을 바꾸면 재검사한다.

## 2. Windows 프로필과 스킬 복원

전체 복원은 양쪽에 [opus-final-review](../skills/opus-final-review/SKILL.md)를 연결하고 Windows 프로필에 [codex-team](../templates/windows-team/skills/codex-team/SKILL.md)과 [에이전트 정의](../templates/windows-team/agents)를 복사한다. 기존 파일은 보존하므로 `KEEP`이 표시되면 템플릿과 대조한다. 전역 지침의 최종 검수는 `codex-team`과 독립적으로 실행된다.

이 절은 기존 팀 구성을 위한 선택 사항이다. 이전 Full Access와 외부 자문 사전 승인을 모두 복원하려면 아래 첫 줄의 `$options` 배열에 `'--match-access', '--auto-consult'`를 추가하고 check에도 같은 옵션을 적용한다. 두 옵션은 독립적이다. 복원 과정에서 외부 AI를 호출하지 않는다.

- `--auto-consult`는 Windows 개인 프로필의 `~/.codex/auto-consult.txt`에 `opus neon`을 기록한다. 이후 작업에 필요한 코드·로그 발췌를 Claude Opus와 Gemini Neon에 매번 확인 없이 보낼 수 있다. 사전 승인을 해제하려면 파일 내용을 `off`로 바꾼다. 기존 파일은 설치기가 덮어쓰지 않는다.
- [Opus 감독](../templates/windows-team/skills/codex-team/SKILL.md#작업-전체에-대한-opus-감독)의 Full Access를 명시적으로 승인한 경우에만 위 사전 승인과 함께 Windows 개인 프로필의 `~/.codex/opus-full-access.txt`에 `enabled`를 기록한다. 설치 옵션은 이 파일을 만들지 않는다. 이 파일만 `off`로 바꾸면 일회성 자문은 유지된다. `bypassPermissions`는 파일·명령마다 확인을 받지 않으며 작업 폴더 밖도 기술적으로 접근 가능하다. 프로젝트의 로컬 Claude 설정과 훅도 이 권한으로 실행될 수 있어 신뢰할 수 있는 작업 폴더에서만 사용한다. Claude CLI는 재개용 세션을 로컬에 저장한다.
- `& "$HOME/.codex/skills/codex-team/scripts/consult.ps1" -Advisor opus -Stage start -Check`로 전송 없이 `OpusFullAccess`를 확인한다. WSL은 공유 지침에서 연결한 Windows 프로필과 PowerShell 7을 사용한다. 실행 파일은 공백을 포함한 전체 경로를 한 인수로 넘기고, Windows 쪽 스크립트와 프로젝트에는 `wslpath -m`으로 변환한 절대 경로를 쓴다.
- PowerShell 7.3 이상에서 Claude Code와 Antigravity CLI를 각각 설치하고 로그인한다. `& "$HOME/.codex/skills/codex-team/scripts/consult.ps1" -Advisor opus -Check`로 실행 파일과 AutoConsult를 확인한다. Neon은 `-Advisor neon`으로 바꾼다. 로그인 정보는 저장소에 포함되지 않는다.
- Windows Codex에서 `paseo-advisor`, `paseo-committee`, `paseo-plugin`을 비활성화한다. `paseo`와 `paseo-help`는 유지한다. 파세오 설치 후 복원 명령을 다시 실행하면 `$paseo-handoff`를 수동 호출로 설정한다. 기존 `agents/openai.yaml`이 있으면 [정책](../templates/windows-team/handoff.yaml)을 대조한다.

```powershell
$options = @('--bundle', $bundle, '--mo2-root', $mo2)
.\scripts\install-windows.ps1 plan @options
.\scripts\install-windows.ps1 apply @options
.\scripts\install-windows.ps1 check --bundle $bundle
Get-Command codex -All
codex --version
```

- `Get-Command`의 첫 경로가 Windows npm으로 설치한 실행기를 가리키는지 확인한다. 설치기는 기존 PATH를 바꾸거나 다른 프로필을 삭제하지 않는다.
- `--bundle`은 `--full`을 포함한다. 기본 Windows 설정에 외부 스킬, 플러그인 선택, 로컬 MCP를 추가한다. 계정과 설치 경로별로 앱이 생성하는 `node_repl`, 알림 실행 파일, 임시 파이프와 신뢰 해시는 새 앱에서 다시 만든다. 앱과 CLI의 로그인 상태는 직접 확인한다.
- `--test-profile`은 확인한 시험 프로필 이름을 저장한다. 자동으로 선택하거나 실행하지 않는다. `%USERPROFILE%\.codex-skills\paths.json`의 선택 항목은 [예시](../templates/paths.example.json)를 참고한다. 기존 백업의 `before\paths.json`이 있으면 경로를 대조하고 필요한 항목만 옮긴다. 기존 루트를 변경할 때는 양쪽 MCP 경로도 함께 검토한다.
- Windows의 이전 권한 설정까지 의도적으로 재현할 때에만 **최초 설치 전에** `$options += '--match-access'`를 실행한다. Windows 앱과 CLI에서 `danger-full-access`, `approval_policy = "never"`가 적용되므로 파일 접근 제한과 승인 확인이 사라진다. 이미 설정한 값이 있으면 보존한다.

공용 빌드 경로를 지정하거나 기존 지침을 갱신하려면 [전역 지침만 복원](#전역-지침만-복원)을 참고한다.

### houseCARL 2.1.2에서 병행 설치하거나 되돌리기

양쪽 `~/.codex/config.toml`, Windows의 `%LOCALAPPDATA%\houseCARL`, 기존 스킬 8개와 WSL 링크 대상을 먼저 백업한다. 스킬 폴더를 보관할 때는 탐색 경로인 `~/.agents/skills` 밖으로 옮긴다. 기존 세션이 결과를 추가했다면 최신 파일도 별도로 보존한다.

1. **병행 설치** 시에는 Windows에서 새 임시 홈을 `$tempHome`으로 지정하고 `python -B scripts\prepare_housecarl.py "$bundle\packages\houseCARL-2.2.3.zip" $tempHome`을 실행한다. 임시 홈의 `AppData\Local\houseCARL\server`를 실제 `%LOCALAPPDATA%\houseCARL\server-2.2.3`으로 복사한다. 대상이 이미 있으면 상태를 확인하고 기존 폴더에 섞어 쓰지 않는다. 기존 `server`의 `houseCARL.user.json`과 `results`도 새 서버에 복사한다.
2. Windows에서 기존 houseCARL 계열 스킬 8개를 보관하고 임시 홈의 `.agents\skills`에 있는 9개를 같은 위치에 설치한다. `installed-skills.txt`가 있으면 목록에 `texture-reference`를 추가한다. WSL의 기존 8개 링크를 유지하고 `~/.agents/skills/texture-reference`도 Windows의 같은 이름 폴더에 연결한다.
3. 양쪽 설정의 `[mcp_servers.housecarl]`에서 `command`의 서버 폴더를 `server-2.2.3`으로 바꾼다. WSL은 `cwd`와 `--contentRoot` 인자도 바꾼다. 검증 후 새 버전의 저장소, 배포 파일과 백업을 함께 보관한다.
4. **2.1.2로 복귀**할 때는 먼저 WSL의 `texture-reference`가 링크인지 확인하고 링크만 분리한다. Windows의 새 스킬 9개를 보관하고 이전 스킬 8개와 기존 설치 목록을 복원한다. 3단계에서 바꾼 경로는 모두 원래 `server`로 되돌린다. 새 서버를 쓰는 작업이 끝난 뒤 `server-2.2.3`을 별도 보관 위치로 옮겨 자동 선택을 막는다. 이전 백업을 복원기로 점검할 때는 같은 시점의 저장소를 사용한다. 다른 설정 변경을 보존하려면 설정 파일 전체를 덮어쓰지 않는다.

## 3. WSL 복원

WSL에서 Windows와 같은 저장소를 연다. Windows PowerShell 호출과 `wslpath`가 동작해야 한다. WSL의 Node.js 및 npm을 사용한다. nvm을 사용하면 기본 Node 버전을 지정한다. WSL용 실행기는 비대화형 셸에서도 nvm 기본 버전을 찾는다.

```bash
npm install -g @openai/codex@0.179.0
winhome="$(powershell.exe -NoProfile -Command '$env:USERPROFILE' | tr -d '\r')"
bundle="$(wslpath -u "$winhome")/CodexRecovery/restore"
bash scripts/install-wsl.sh plan --bundle "$bundle"
bash scripts/install-wsl.sh apply --bundle "$bundle"
bash scripts/install-wsl.sh check --bundle "$bundle"
export PATH="$HOME/.local/bin:$PATH"
type -a codex
codex --version
```

자동 감지에 실패하면 `--windows-home`에 Windows 사용자 폴더의 WSL 마운트 경로를 준다. 새 셸에서도 `~/.local/bin`이 Windows npm보다 앞에 있어야 한다. WSL은 Windows의 `AGENTS.md`와 houseCARL 계열 9개를 링크하고 [자체 제작 스킬](../skills)은 같은 복제본에 직접 연결한다. WSL 복구 폴더에 포함된 스킬 9개는 Linux 홈에 복원한다.

### Windows와 WSL에서 `refactor` 사본 확인하기

기존 파일이 있으면 덮어쓰기 전에 내용을 비교한다. 복구 폴더가 없으면 [구성 요소 목록](../templates/components.json)의 `wsl.refactor`에서 원본 위치를 확인한다. 목록에 기록된 해시는 파일의 상대 경로까지 포함한 폴더 기준이다.

1. **WSL**에서 `~/.agents/skills/refactor/SKILL.md`를 확인한다. 위의 `--bundle` 복원을 마쳤다면 이 파일을 그대로 쓴다. 구판을 수동으로 복사했다면 [스킬 9개만 복원](#스킬-9개만-복원) 절차로 갱신한다.
2. **Windows**에서 운영 프로필을 복원했다면 이미 설치돼 있다. 수동 복원 시 `%USERPROFILE%\.agents\skills\refactor` 폴더를 만들고 WSL에서 확인한 `SKILL.md`를 복사한다.
3. 각 환경의 `~/.codex/config.toml`에서 `name = "refactor"`와 `enabled = false`가 함께 있는 `[[skills.config]]` 항목만 삭제한다. 해당 항목이 없으면 설정을 그대로 둔다.
4. Windows와 WSL에서 각각 `codex debug prompt-input`을 실행해 스킬 목록에 `refactor` 설명이 한 번씩 표시되는지 확인한다.

## 4. 확인과 복구

```powershell
.\scripts\validate.ps1 -WithWsl -Live
codex mcp list
wsl.exe --exec bash -lc 'codex mcp list'
powershell.exe -NoProfile -File .\skills\skyrim-devbench\scripts\session.ps1 Paths
powershell.exe -NoProfile -File .\skills\skyrim-devbench\scripts\session.ps1 Status
```

`codex debug prompt-input`에서 스킬 이름과 지침이 실제로 보이는지 확인한다. 출력에는 개인 경로와 지침이 들어갈 수 있어 외부에 붙여넣지 않는다. MCP 등록 검사는 실제 서버 연결, 게임 실행, 입력 검증과 별개다.

| 표시 | 의미와 대응 |
| --- | --- |
| `KEEP` | 기존 사본을 유지했다. 역할 파일은 `check --agents-only --replace-agents`로 대조하고 교체할 때만 `apply --agents-only --replace-agents`를 쓴다. Windows 지침을 의도적으로 교체할 때만 `--replace-guidance`를 쓴다. `codex-team` 파일이면 [템플릿](../templates/windows-team/skills/codex-team)과 대조한다. 직접 고친 내용이 있으면 보존하고, 옛 버전일 때만 백업한 뒤 바꾼다. `--current-profile`은 꺼 둔 `codex-team`도 대조해 알리지만 복원을 막지 않는다. `not compared`가 붙으면 파일을 읽지 못한 것이다. |
| `REVIEW` | 사용자 설정 차이나 외부 의존성 누락이 있다. `--skills-only`와 `--current-profile`은 쓰기 전에 중단한다. 일반 `apply`는 충돌 없는 항목을 적용하고 미해결 항목이 남으면 종료 코드 1을 반환한다. |
| `BLOCKED` | 실제 디렉터리·다른 대상 링크·깨진 링크가 있어 쓰기 전에 중단했다. 관리하는 깨진 링크만 `plan --repair-links`로 보고 `apply --repair-links`로 다시 만든다. |
| `BACKUP` / `PREVIOUS LINK` | 기존 파일과 교체 전 링크는 각 홈의 `.codex-skills/backups/<시각>`에 남는다. 복구할 때는 변경 이후의 작업을 먼저 비교한다. |

설치기는 설정에 없는 키를 추가하고 원래 TOML을 다시 파싱해 결과를 비교한다. 기존 MCP 등록은 하나의 단위로 유지한다. 파일 충돌을 발견하면 기존 값을 강제로 바꾸지 않는다. 쓰기 도중 중단되면 이미 생성된 파일과 백업을 확인하고 `plan`부터 다시 실행한다.

## Nexus Mods API

[nexus-api](../skills/nexus-api/SKILL.md)를 쓰려면 Windows에 PowerShell 7을 설치한다. WSL에서는 Windows 실행 파일 호출과 `wslpath`가 필요하다. 두 환경이 Windows 자격 증명 관리자에 저장한 키 한 개를 쓴다. 키는 Git과 복구 폴더에서 제외된다.

Windows 터미널에서 먼저 인증 상태를 확인한다. 기존에 `nexusmods-api-key`를 등록했다면 그대로 사용할 수 있다.

```powershell
$nx = "$HOME/.agents/skills/nexus-api/scripts/nexus-api.ps1"
pwsh.exe -NoProfile -NonInteractive -File $nx check
```

키가 없거나 거부된 경우에만 사용자가 같은 터미널에서 `pwsh.exe -NoProfile -File $nx set`을 실행하고 가려진 입력란에 직접 입력한다. 키를 명령에 붙이지 않는다. WSL에서는 `bash "$HOME/.agents/skills/nexus-api/scripts/nexus-api.sh" check`로 확인한다. 양쪽 모두 `NEXUS_KEY=ok`이면 준비가 끝난다.

## 다음 PC를 위한 백업 갱신

```powershell
$next = Join-Path $HOME ("CodexRecovery\" + (Get-Date -Format yyyyMMdd-HHmmss))
.\scripts\install-windows.ps1 snapshot --bundle $next
$previousEncoding = [Console]::OutputEncoding
try {
    [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
    $linuxNext = wsl.exe --exec wslpath -u $next
    if ($LASTEXITCODE -or !$linuxNext) { throw 'WSL 경로 변환 실패' }
} finally { [Console]::OutputEncoding = $previousEncoding }
wsl.exe --exec bash scripts/install-wsl.sh snapshot --bundle $linuxNext
python scripts\fetch-deps.py $next
python scripts\fetch-deps.py $next --check
.\scripts\install-windows.ps1 check --current-profile --bundle $next
wsl.exe --exec bash scripts/install-wsl.sh check --current-profile --bundle $linuxNext
if (git status --porcelain --untracked-files=all) { throw "변경 및 신규 파일을 확인하고 커밋한 뒤 커밋 번호를 기록하세요." }
git rev-parse HEAD | Set-Content -Encoding ascii (Join-Path $next 'commit.txt')
```

같은 시점의 설치 원본도 보관하려면 변경 사항을 커밋하고 작업 트리가 깨끗한 상태에서 `git checkout-index --all --prefix="$($next.Replace('\','/'))/source/"`를 실행한다. 복구 폴더 전체를 ZIP으로 보관할 때는 ZIP을 폴더 밖에 만들고 SHA-256을 별도로 기록한다. 예전 백업은 당시의 저장소 버전과 함께 유지한다.

선택 사항인 `before`는 자동 생성하지 않는다. 이전 경로와 훅 등을 대조하려면 `$next\before`를 만들고 민감한 값이 없는지 확인한 Windows의 `~/.codex-skills/paths.json`, `~/.codex/hooks.json`, `~/.codex/AGENTS.md`를 복사한다. 기존 WSL 실행기도 보관하려면 `~/.local/bin/codex`를 `before/codex-wsl`로 복사한다.

`snapshot`은 기준 환경의 명시된 구성 요소가 모두 있어야 한다. 이미 존재하는 백업 폴더는 덮어쓰지 않는다. 파일은 플랫폼별 `sha256.json`과 [저장소의 구성 요소 해시](../templates/components.json)를 모두 대조한다. 업데이트가 있었다면 변경된 출처와 파일을 확인한 뒤 저장소의 해시도 함께 갱신한다. `paths.json`과 별도 프로젝트 지침은 필요할 때 개인 보관소에 따로 저장한다. 새 백업은 별도 저장 장치에도 보관한다.

## Rollout 감사

저장소 루트에서 [읽기 전용 검사기](../scripts/audit_rollout.py)에 Desktop JSONL 경로를 전달한다. 현재 운영 환경의 자율 위임은 `--require` 없이 호출·시작 건수를 확인한다. 아래 예시는 별도 `codex-team` 스킬을 사용하고 두 역할의 시작까지 확인할 때만 쓴다.

```powershell
python -B scripts/audit_rollout.py "$HOME/.codex/sessions/YYYY/MM/DD/rollout-파일명.jsonl" --require sol_deep --require astra_review
```

- 전체 대화의 합계를 보려면 경로만 준다. 한 회차만 확인하려면 `--turn <turn_id>`를 붙인다. `--require`를 쓰면 선택 범위에서 codex-team 전문 조회 명령과 지정 역할의 시작을 모두 확인해야 종료 코드 0을 반환한다. 미확인은 1, 입력 오류는 2다. 어떤 역할이 필요한지는 실제 과제와 지침으로 판단한다.
- `skill.*.read`는 완료된 셸 명령에서 찾은 Get-Content 또는 cat 조회다. 일부만 요청한 명령은 `limited`, 명령 실패 등은 `unconfirmed`다. 출력이 잘렸거나 여러 명령 중 일부가 실패할 수 있어 실제 숙지 여부는 알 수 없다.
- `request`는 분담 요청, `started`는 요청 ID와 일치하는 시작 이벤트다. 요청에 연결되지 않으면 `profile.<모델>.<추론 강도>`로만 표시한다. 여러 역할이 같은 설정을 쓸 수 있다. `consult.*.check`는 사전 점검, `attempt`는 consult.ps1 호출 시도다. 전송 성공이나 답변 반영 여부는 결과 기록에서 확인한다.
- 동적 경로, 다른 도구, 암호화된 호출과 이벤트가 빠진 기록은 놓칠 수 있다. 진행 중인 파일의 마지막 줄이 불완전하면 `incomplete_tail`로 표시한다. 원문이나 자문 내용을 출력하지 않는다.
