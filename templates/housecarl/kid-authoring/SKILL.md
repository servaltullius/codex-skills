---
name: kid-authoring
description: Skyrim Keyword Item Distributor(KID)의 _KID.ini 작성·검토, 아이템 키워드 필터와 배포 실패 조사에 사용한다. 활성 DLL의 버전부터 확인하고 3.4.0과 4.1.0 문법을 구분한다. NPC 배포는 spid-authoring으로 연결한다.
---

# KID 버전 확인

`housecarl_skse`에서 `po3_KeywordItemDistributor.dll`을 찾아 현재 프로필의 최종 제공자와 DLL 파일 버전을 확인한다. SKSE 매니페스트가 3.0.0으로 나와도 파일이 3.4.0일 수 있다. 대상이 별도로 지정되면 그 버전을 따른다.

## KID 3.4.0

- [3.4.0 파서](https://github.com/powerof3/Keyword-Item-Distributor/blob/v3.4.0/src/LookupConfigs.cpp)를 기준으로 Data 아래 `_KID.ini`의 섹션 밖 `Keyword` 항목을 해석한다. 필드는 키워드, 타입, 필터, 특성, 확률 순서다.
- [4.0.0에서 추가된 ExclusiveGroup](https://github.com/powerof3/Keyword-Item-Distributor/releases/tag/v4.0.0)은 사용하지 않는다. 기존 파일에서 발견하면 호환성 문제로 표시한다.
- 부분 일치, 해석에 실패한 필터, 키워드 간 의존성은 [3.4.0 소스](https://github.com/powerof3/Keyword-Item-Distributor/tree/v3.4.0)와 대상 환경의 로그로 확인한다. 4.x 문서나 MCP의 예상 배포 범위만으로 3.4.0의 동작을 단정하지 않는다.

## 그 밖의 버전

4.1.0은 [공식 배포 가이드](guide.md)와 [문법 자료](references/grammar-core.md)를 따른다. 다른 버전이나 버전이 불명확한 경우 확인된 공통 문법만 적용하고 버전별 기능은 해당 릴리스에서 검증한다. 게임 DLL은 스킬에 맞춰 교체하지 않는다.
