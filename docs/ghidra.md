# Windows·WSL에서 Ghidra 전용 서버 사용

운영 프로필과 등록을 갱신한 기존 환경은 양쪽 모두 Windows에 설치한 GhidraMCP 2.0의 Python으로 [ghidra_lazy.py](../scripts/ghidra_lazy.py)를 실행한다. 대화 시작 시 설치된 패키지에서 headless 도구 목록을 읽는다. **목록이 보여도 프로젝트 연결은 아직 확인되지 않은 상태다.** 실제 도구를 호출할 때만 아래 Windows 서버에 연결한다.

| Codex 서버 | 프로젝트 | Windows 실행기 | 주소 |
| --- | --- | --- | --- |
| `ghidra-se` | SkyrimSE_1.5.97 | `start-ghidra-se.cmd` | `http://127.0.0.1:8091/mcp` |
| `ghidra-ae17` | SkyrimSE_1.7.104 | `start-ghidra-ae17.cmd` | `http://127.0.0.1:8092/mcp` |

1. 사용할 서버에서 `get_program_info`를 호출한다. 이미 응답한다면 실행기를 다시 열 필요가 없다. 두 프로젝트 모두 파일 이름이 `SkyrimSE.exe`이므로 경로와 해시 등으로 대상을 확인한다.
2. 연결되지 않으면 Windows의 `%USERPROFILE%\Tools\ghidra-se-server`에서 해당 실행기를 확인한다. 재설치했다면 기존 실행기의 사용자 경로, Ghidra 설치 경로, 바이너리와 프로젝트가 맞는지 먼저 확인한다. 서버가 이미 시작 중이거나 GUI가 프로젝트를 열고 있으면 중복 실행하지 않는다. 잠금 파일을 임의로 지우지 않는다.
3. 필요한 서버만 Windows에서 실행한 뒤 **같은 대화에서** `get_program_info`를 다시 호출한다. 전송 후 응답이 끊긴 경우 변경 작업을 반복하기 전에 실제 반영 여부를 확인한다. 중계기는 호출을 자동 재전송하지 않는다.

기존 실행기는 `--no-analyze`를 쓰지만 프로젝트가 없으면 생성하거나 바이너리를 가져올 수 있다. 중계기는 실행기를 자동으로 시작하지 않는다. 다른 클라이언트가 쓰는 기존 `stdio_bridge.py`와 GUI용 `ghidra` 설정은 그대로 사용할 수 있다.

## 재설치 확인

[외부 구성 요소](dependencies.md)의 Ghidra, Java, 확장, 개인 프로젝트와 실행기를 별도로 복원한다. Windows GhidraMCP 도구 환경에는 Python 3.11 이상이 필요하다. 새 설치는 검증한 `pyghidra==3.1.0`과 `mcp==1.30.0`을 지정한다. 일반 `--full` 설치와의 차이는 [의존성 표](dependencies.md)를 참고한다. 아래 전용 테스트는 저장소 루트의 PowerShell에서 실행한다. 실제 Ghidra 프로젝트와 서버에 연결하지 않는다.

```powershell
& "$HOME\AppData\Roaming\uv\tools\ghidra-mcp\Scripts\python.exe" -B -m unittest discover -s tests -p test_ghidra_lazy.py -v
```
