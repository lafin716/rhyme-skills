# 작업 문서와 로드맵

Scoped feature와 Project Orchestration에서 읽는다. Lightweight는 문서를 만들지 않는다.

## 위치

```text
docs/
├─ ROADMAP.md              # 전역: 마일스톤, 작업 목록, 진척
└─ plans/<번호>-<작업>/
   ├─ qna.md               # rhymeqna가 작성: 확정된 결정 + 질문 기록
   ├─ plan.md              # 단계, 완료 조건, 확인 방법
   ├─ progress.md          # Task 상태 (rhyme.py new-work로 생성, 그룹 하나)
   └─ review.md            # 리뷰 지적과 처리 결과
```

- 프로젝트에 기존 문서 폴더나 계획 관례가 있으면 그 아래에 같은 구조를 적용한다.
- 번호는 세 자리다. 로드맵이나 `qna.md` 폴더에 이미 있으면 그 번호를, 없으면 기존 폴더와 로드맵에서 가장 큰 번호의 다음 값을 쓴다.
- 다른 참고 문서의 `MASTER_PLAN`은 이 작업의 `plan.md`, `PROGRESS`는 이 작업의 `progress.md`를 뜻한다. 형식과 명령은 [progress-management.md](progress-management.md)를 따른다.
- 번호는 `rhyme.py next-id`와 같은 기준으로, 루트 `PROGRESS.md`와 `progress-archive/`의 그룹 번호(`G0003` → 003)도 피한다.
- 기존 프로젝트가 루트 `PROGRESS.md`나 `docs/MASTER_PLAN.md`를 쓰고 있으면 진행 중인 작업은 그 파일로 끝낸다. 요청 없이 옮기거나 지우지 않는다. 로드맵이 있으면 링크만 한다.

## 규모별 문서

| 규모 | 문서 |
|---|---|
| Lightweight | 없음 |
| Scoped feature | `plan.md` 하나. 리뷰 결과는 그 안의 `## 리뷰`에 적는다 |
| Project Orchestration | `plan.md`, `progress.md`, `review.md` |

`qna.md`가 있으면 결정, 제외 범위, 완료 조건을 다시 묻거나 바꾸지 않는다. `plan.md`는 이를 복사하지 않고 링크와 ID(D1, AC1)로 참조한다. 질문 기록은 근거일 뿐이며 결정 표와 다르면 결정 표를 따른다. 결정이 코드와 맞지 않으면 사용자에게 확인하고 `qna.md`를 먼저 고친다.

## plan.md

Project Orchestration은 [MASTER_PLAN](../templates/MASTER_PLAN.md) 템플릿을 쓴다. Scoped feature는 목표, 범위와 유지할 동작, 소유권·계약·의존성에 아래 표를 더한 정도로 쓴다.

```markdown
| 단계 | 내용 | 완료 조건 | 확인 방법 |
|---|---|---|---|
| 1 | 예약 저장과 중복 방지 | AC1 | 동시 요청 테스트 |
```

`qna.md`가 없으면 완료 조건을 `AC1`부터 번호를 붙여 `plan.md`에 직접 쓴다. 모든 완료 조건에는 확인 방법이 있어야 한다.

## review.md

```markdown
| ID | 종류 | 지적 | 근거 | 판단 | 처리 | 규칙 |
|---|---|---|---|---|---|---|
| R1 | 예외 누락 | 지난 시간도 예약됨 | 파일:줄 | 실제 문제 | 수정, 테스트 추가 | 테스트로 방지 |
| R2 | 버그 | 취소 시 중복 호출 | 파일:줄 | 오탐 | 근거 기록 | - |
```

위에 실제 리뷰어(Codex·Claude 서브에이전트·직접 검토), 대상 revision, 원본 판정 기록의 경로, 완료 조건별 충족 여부를 적는다. 절차는 [validation-and-deployment.md](validation-and-deployment.md)의 독립 리뷰를 따른다.

## ROADMAP.md

새 프로젝트처럼 여러 작업으로 이어지거나 사용자가 원할 때만 [ROADMAP](../templates/ROADMAP.md) 템플릿으로 만든다. 이미 있으면 다음 규칙으로 갱신한다.

- 작업을 시작할 때, 막혔을 때, 끝냈을 때, 범위가 바뀔 때만 고친다. 리더만 쓴다.
- 작업 상태는 `예정`, `진행 중`, `막힘`, `완료`이고, 근거가 부족하면 `확인 필요`다. BLOCKED와 FAILED는 `막힘`으로 적는다. `완료`만 완료로 센다. Task 상태와 퍼센트는 복사하지 않고 폴더를 링크한다.
- 진척은 완료한 개수로 표시한다. 작업 크기가 달라 평균 퍼센트를 쓰지 않는다. 고칠 때마다 표를 다시 세어 상단과 마일스톤 제목의 숫자를 맞춘다.
- 작업이 모두 끝나도 마일스톤의 완료 조건을 실제로 확인한 뒤에만 마일스톤을 완료로 센다.
- 작업 추가, 제외, 순서 변경은 `변경 기록`에 날짜와 이유를 남긴다.
- 로드맵에 없는 작업은 마일스톤에 필요하면 추가한다. Lightweight 작업은 넣지 않는다.
