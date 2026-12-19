---
name: opus-final-review
description: 전체 구현과 수행 가능한 자체 검증을 마친 최종 후보에만 Claude Opus 5.5 XHigh 독립 검수를 한 번 요청한다. Windows·WSL에서 프로젝트를 읽기 전용으로 검토한다. 단순 질문·조사, 설계·구현 중간이나 검증 대기 중에는 사용하지 않는다.
---

# 최종 독립 검수

원래 요청과 이후 합의한 범위 전체를 구현하고 수행 가능한 자체 검증을 마친 최종 후보에만 검수를 요청한다. 중간 결과만 나왔거나 공용 잠금·빌드·테스트 때문에 일시적으로 대기 중이면 호출을 미루고 남은 검증부터 마친다.

원래 요구와 변경된 범위, 변경 파일의 상대 경로, 자체 검증 결과와 끝내 검증하지 못한 항목 및 사유를 짧게 정리한다. 구현자의 결론으로 답을 유도하지 않는다. 비밀값·개인정보·무관한 자료는 제외하고 외부 전달이 허용된 프로젝트에서만 실행한다.

대상 프로젝트 루트에서 아래 두 방법 중 하나로 **한 번만** 실행한다. 접근 범위를 좁혀야 하면 필요한 자료만 담은 사본을 쓴다. `codex-team`이나 다른 감독 절차는 호출하지 않는다.

Windows PowerShell 7에서는 검수 내용을 `$brief`에 담는다.

```powershell
& "$HOME/.agents/skills/opus-final-review/scripts/review.ps1" -ProjectRoot $PWD.Path -Brief $brief
```

WSL Bash에서는 검수 내용을 `brief`에 담는다.

```bash
pwsh -NoProfile -File "$HOME/.agents/skills/opus-final-review/scripts/review.ps1" -ProjectRoot "$PWD" <<< "$brief"
```

응답을 원래 요구와 대조한다. 확인된 결함은 메인 에이전트가 수정하고 관련 검사를 다시 실행한다. 오류·거절·빈 응답이나 실질적인 검토가 없으면 미완료로 알린다. 검수 응답을 기다리는 동안에는 기존 실행을 이어서 확인하고, 실패하거나 수정한 뒤에도 자동으로 재요청하지 않는다.
