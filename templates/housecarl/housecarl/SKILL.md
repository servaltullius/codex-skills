---
name: housecarl
description: Skyrim SE·AE의 MO2 모드 목록, 로드 순서와 충돌, ESP 레코드와 패치, FaceGen, NIF·DDS·BSA, SKSE·Papyrus, 런타임 배포 규칙을 houseCARL MCP로 조사하거나 수정할 때 사용한다. 게임 플레이 공략과 MO2 자체 설치는 제외한다.
---

# houseCARL

현재 프로필과 활성 상태가 결과에 영향을 주면 `housecarl_load_order_status`로 확인한다. 같은 이름의 모드 폴더와 실제 적용되는 파일이 다를 수 있다. DLL은 `housecarl_skse`, 파일은 `housecarl_asset_status`, 레코드는 `housecarl_records`로 최종 제공자를 확인한다.

## 작업별 참고 스킬

- 레코드 필드·타입·수정 가능 여부는 읽기와 쓰기 전에 `mutagen-reference`에서 확인한다. 레코드 식별자는 원본 마스터 기준 `XXXXXX:Plugin.esp`를 사용한다.
- Papyrus는 `papyrus-reference`, SKSE 네이티브 플러그인은 `skse-plugin-authoring`, OAR 조건은 `open-animation-replacer`를 먼저 읽는다.
- NIF와 DDS의 슬롯 의미와 형식은 `texture-reference`에서 확인한다. FaceGen은 `housecarl_check`의 `facegen` 결과와 실제 제공 파일을 함께 본다.
- 레코드 자체의 변경은 `skypatcher-authoring`, NPC 대상 배포는 `spid-authoring`, 아이템 키워드 배포는 `kid-authoring`을 읽는다. KID 문법은 적용된 DLL 파일 버전과 맞춘다.

## MCP 2.2.3

SkyPatcher·SPID·KID·BOS·FLM 규칙은 `housecarl_layer`의 `distributor`로 선택한다. NIF 검사·스크립트 역컴파일의 경로 목록은 `paths`를 쓴다. 현재 세션의 도구 목록에 해당 기능이 없으면 연결된 서버 버전을 확인한다.

수정 전에 대상과 기존 값을 확인한다. 새 패치나 별도 사본을 기본으로 하고, 원본 수정은 요청 범위와 대상이 명확할 때만 한다. `to_file`은 기존 파일을 교체할 수 있다. 변경한 파일을 다시 읽고 패치에 기록된 값과 MO2에서 실제 적용된 값을 구분한다.
