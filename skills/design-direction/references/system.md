# 프로젝트 디자인 기준

## 기존 기준과 연결하기

1. 프로젝트가 지정한 기준과 실제 사용 중인 화면·스타일 변수·컴포넌트를 찾는다. 문서와 구현이 다르면 무엇이 적용 중인지 확인하고, 변경 요청과 관계없는 차이는 보존한다.
2. 장기 프로젝트에 공유할 필요가 있고 기록이 작업 범위에 들어갈 때만 기존 문서나 DESIGN.md 한 곳을 갱신한다. 이미 토큰이 코드나 Figma에 있으면 그 위치와 용례를 연결한다. 일회성 결과물·단순 수정·검토에는 명세를 추가하지 않는다.
3. 화면 간 유지할 정보 위계, 서체와 한글 대체 글꼴, 간격과 컴포넌트 상태를 실제 사용 예로 설명한다. 밝고 어두운 테마는 지원할 때만 나눠 검증한다. 배경·표면·본문·보조·강조·상태·포커스 등 실제 쓰이는 역할만 둔다.

## 새 명세가 필요한 경우

구조화한 명세가 유용하면 [Google DESIGN.md](https://github.com/google-labs-code/design.md)를 사용한다. YAML에 값을 두고 본문에는 용도, 근거, 예외와 확인할 화면을 적는다. 아래는 구조 예시다. 프로젝트의 실제 값으로 바꾼다.

```markdown
---
name: 기록 열람기
colors:
  paper: "#FFFFFF"
  primary: "#202124"
typography:
  body:
    fontFamily: Noto Sans KR
    fontSize: 1rem
spacing:
  base: 0.5rem
rounded:
  sm: 4px
components:
  reading:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.primary}"
---

## 본문
긴 기록과 날짜를 한 줄에서 비교한다. 좁은 화면에서는 날짜를 본문 위로 옮긴다.
```

기존 형식이 다르면 파일 이름만 보고 변환하거나 덮어쓰지 않는다. 최종 명세와 구현의 실제 글꼴·색·간격·상태 한 가지 이상을 대조한다.

## 선택 검사 도구

프로젝트에 준비된 도구가 우선이다. 개인용 설치가 있으면 아래 경로를 쓸 수 있다. 설치되지 않은 도구를 자동으로 내려받지 않는다. 수동 대조만 했다면 그 범위를 밝힌다.

- 웹·문서 HTML의 Playwright 검사가 있으면 별도의 로컬 테스트 페이지에서 [audit.cjs](../scripts/audit.cjs)를 절대 경로로 불러와 `const result = await require(scriptPath)(page)`로 검사한다. 개인용 axe-core가 필요하다. 같은 페이지에서 대상 화면 폭과 상태를 바꿔 각각 검사하고 `overflow`(가로 넘침 픽셀), `violations`(위반 위치와 영향), `incomplete`(수동 확인 대상)를 확인한다. 실행 실패나 미확인을 통과로 세지 않는다. 자동 검사와 별개로 실제 화면도 확인한다.
- 긴 목록의 행을 줄였다면 이름과 그 아래의 상대 항목처럼 가까운 두 버튼을 각각 눌러 본다. `target-size`가 나오면 누르는 영역과 간격, 고정 도구에 가려진 부분을 확인한다. 글자만큼 작아진 버튼은 클릭 영역을 키우고 장식 여백을 조절한다. 수정한 폭에서 잘못 눌리지 않는지, 한 번에 보이는 행과 직접 조작이 유지되는지 다시 검사한다.
- 게시용 복사본은 빈 로컬 편집기에 붙인 뒤 `audit.cjs`에서 `await require(scriptPath).checkPaste(page, { cover: "h1", rows: [[".label", ".value"]], bars: [[".first", 4], [".second", 1]] })`를 호출해 검사할 수 있다. 각 선택자는 붙인 결과에서 요소 하나만 가리키게 바꾼다. 맨 위에서 시작하고 해당 폭에서 필요한 조건만 전달한다. 표지는 첫 화면, 가로 행은 왼쪽부터 한 줄, 양수 값을 나타내는 가로 막대는 같은 시작점과 길이 비율을 검사한다. 막대의 위치와 길이에 1 CSS 픽셀까지 오차를 허용한다. 불일치 시 예외를 던진다. 색·가림·줄바꿈은 직접 본다. 이 함수는 axe-core 없이도 쓸 수 있다.
- Google 형식은 `node "$HOME/.codex-skills/design-tools/node_modules/@google/design.md/dist/index.js" lint DESIGN.md`로 참조 오류와 대비 경고를 확인한다. 종료 코드가 성공이어도 경고를 읽는다. 화면의 실제 대비는 따로 본다.
- [Korean Report Skills](https://github.com/JangHyun-bin/korean-report-skills)의 문체 검사는 `python -B -X utf8 "$HOME/.codex-skills/design-tools/node_modules/korean-report-skills/plugins/korean-report/skills/korean-report-style/assets/lint.py" "보고서.html"`로 수행한다. WSL에서는 준비한 `~/.codex-skills/design-tools/.venv/bin/python` 또는 필요한 모듈이 있는 python3를 쓴다. 지적 사항이 있으면 종료값 1이며 일부 검사가 빠질 수도 있으니 출력의 누락 표시도 본다. 2는 입력 오류, 3은 지적 사항 없이 일부 검사 미실행이다. 원문 자동 수정 없이 실제 맥락과 대조한다. 전용 출력 템플릿이 아닌 문서에 특정 색·글꼴을 강제하지 않는다.
