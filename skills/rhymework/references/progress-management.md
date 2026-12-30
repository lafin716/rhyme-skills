# Progress Management

새 작업의 장부는 `docs/plans/<번호>-<작업>/progress.md`이고, 파일 하나에 **그룹 섹션 하나**만 담는다. 프로젝트 전체의 마일스톤과 진척은 [work-documents.md](work-documents.md)의 `docs/ROADMAP.md`가 맡는다. 이 문서에서 `PROGRESS.md`는 그 작업의 장부를 뜻한다.

루트 `PROGRESS.md`에 여러 그룹을 모으는 방식은 **이미 쓰고 있는 프로젝트의 진행 중인 그룹을 끝낼 때만** 쓴다. 아래에서 Groups 표와 아카이브 설명은 이 방식에만 해당하고, 그룹 섹션의 형식·상태·검증 규칙은 둘에 똑같이 적용된다. 그룹 ID는 두 방식을 통틀어 유일하며, 폴더 번호와 같게 붙이되(`001` → `G0001`) 이미 쓰인 번호면 다음 번호를 쓴다.

`PROGRESS.md`는 복잡한 Rhymework 작업의 single source of truth다. Project Orchestration Mode 또는 장기 scoped feature에서만 사용한다. 한 줄 수정, 작은 bug fix, 단순 설명, 작은 문서 수정에는 만들지 않는다.

## 그룹 구조

Rhymework 실행 한 번(사용자 요청 하나)이 **그룹** 하나다. 그룹 ID는 `G0001`, `G0002`처럼 프로젝트 전체에서 증가하고, 완료된 그룹도 재사용하지 않는다. `PROGRESS.md`에는 **활성 그룹만** 남기고, 모든 Task가 DONE인 그룹은 `progress-archive/<Group>.md`로 옮긴다(아카이브 폴더는 PROGRESS.md 옆). 이렇게 하면 실행이 반복돼도 PROGRESS.md가 계속 커지지 않고, 지난 이력은 `rhymelog`로 본다.

```markdown
# Project Progress

Last Updated: 2026-12-04

## Groups

| Group | Title | Started | Status | Progress |
|---|---|---|---|---:|
| G0003 | 결제 연동 | 2026-12-04 | IN_PROGRESS | 50% |

## G0003 · 결제 연동

Request: 결제 PG 연동과 결제 UI
Started: 2026-12-04
Progress: 50%

### Summary

| Epic | Weight | Progress | Status | Owner |
|---|---:|---:|---|---|

### Tasks

| ID | Epic | Task | Owner | Complexity | Model | Reasoning | Status | Progress | Depends On | Validation |
|---|---|---|---|---|---|---|---|---:|---|---|

### Active Work
### Blockers
### Decisions
### Latest Integration Result
### Known Issues
```

- 그룹 섹션은 `## Gxxxx · 제목` heading부터 다음 그룹 heading(또는 파일 끝)까지다. 그룹 안의 하위 섹션은 `###`를 쓴다.
- 그룹마다 `Request:`, `Started: YYYY-MM-DD`, `Progress:` 줄이 있다. 아카이브 시 `Completed: YYYY-MM-DD`가 추가된다.
- Task ID는 그룹 안에서만 유일하면 되고 `Depends On`도 같은 그룹 안의 Task만 가리킨다. 다른 그룹 결과가 필요하면 이미 완료(아카이브)된 전제로 Decisions에 적는다.
- 진척률·상태의 원본은 Task 행(Status)뿐이다. Task `Progress`, Summary의 `Progress`·`Status`, `Progress:`/`Overall Progress:` 줄, `Groups` 표의 `Status`·`Progress`는 모두 캐시다. 조회·검증 스크립트는 항상 Task에서 다시 계산해 표시하고, 캐시가 다르면(반올림 67% vs 66.67% 포함) 오류가 아니라 `stale` 경고로만 알린다.
- 그룹 섹션을 고친 뒤 `rhyme.py sync`로 캐시(섹션 셀·진척률 줄·Groups 표, `progress-archive/` 파일 포함)를 Task 기준 값으로 다시 쓴다. 캐시를 손으로 맞추지 않아도 된다.
- 그룹 `Status`: Task 없음 → TODO; 모두 DONE → DONE; FAILED 있음 → FAILED; BLOCKED 있음 → BLOCKED; IN_PROGRESS/REVIEW/DONE 있음 → IN_PROGRESS; 그 외 TODO.

Heading이 없는 예전 단일 목록 PROGRESS.md(legacy, `Overall Progress:` 한 줄 + Summary/Tasks)도 계속 읽힌다. 새 실행을 시작할 때 legacy 파일이면 `rhyme.py migrate --title "<기존 작업 제목>"`으로 그룹 하나로 감싼 뒤 새 그룹을 추가한다. migrate는 `PROGRESS.md.legacy.bak` 백업을 남긴다.

프로젝트에 필요하면 extra column을 추가할 수 있다. 단 helper와 다음 session이 읽을 수 있도록 required column은 유지한다.

## 그룹 lifecycle과 helper

`<skill>`은 rhymework 스킬 폴더다. 모든 명령은 `--root <project>` 또는 `--progress <path>`를 받으며, 생략하면 현재 디렉터리와 git root의 `PROGRESS.md`, `docs/PROGRESS.md`를 찾는다. 작업 폴더는 `docs/plans/`에서 함께 찾으며, 다른 위치면 `--plans <경로>`를 붙인다. `python3`가 없으면 `python`이나 `py -3`을 쓰고, 모두 없으면 같은 형식을 직접 쓰고 그 사실을 보고한다.

| 시점 | 명령 |
|---|---|
| 새 rhymework 실행 시작(프로젝트 모드) | `python3 <skill>/scripts/rhyme.py new-work --name <작업> --title "<요약>" --request "<원 요청 한 줄>"` → 출력된 ID와 파일이 이번 실행의 장부. `qna.md` 폴더가 있으면 `--name` 대신 `--folder <번호>-<작업>` |
| 그룹 섹션 갱신 후 | `rhyme.py sync` (캐시·Groups 표·완료일 재생성) → `rhyme.py check` (stale·구조 오류면 종료 코드 1) |
| 루트 `PROGRESS.md`의 그룹이 모두 DONE(최종 보고 직전). 작업 폴더의 장부는 옮기지 않는다 | `rhyme.py archive` (DONE 그룹 전부, `-g G0003`로 지정 가능, `--dry-run` 지원) |
| legacy 파일 전환 | `rhyme.py migrate --title "..."` |
| 다음 ID 확인 | `rhyme.py next-id` (활성·아카이브·작업 폴더·로드맵 번호의 최대값 + 1) |
| 이력/현황 | `rhyme.py log …`(rhymelog), `rhyme.py overview …`(rhymeoverview) |

- 재개(resume)할 때는 새 그룹을 만들지 않고, 사용자가 이어서 하라는 활성 그룹을 계속한다. 새 요청이면 새 작업 폴더를 만든다. 이전 그룹이 BLOCKED/FAILED로 남아 있어도 새 그룹은 독립적으로 진행할 수 있다.
- 아카이브는 해당 그룹이 DONE이고 파일 전체가 유효할 때만 수행되며, 같은 이름의 아카이브 파일이 이미 있으면 거부한다. 아카이브 파일은 수정하지 않는다(회귀가 생기면 새 그룹에 새 Task로 만든다).
- FAILED/BLOCKED가 남은 그룹은 아카이브하지 않고 PROGRESS.md에 남겨 `rhymeoverview`에 계속 보이게 한다. 사용자가 해당 Task를 범위에서 빼기로 하면 Decisions에 근거를 적고 행을 제거한 뒤 `sync`한다.

## Table contract

- `Summary` table은 `Epic`, `Weight`, `Progress`, `Status`, `Owner` column을 가진다.
- `Tasks` table은 `ID`, `Epic`, `Task`, `Owner`, `Complexity`, `Model`, `Reasoning`, `Status`, `Progress`, `Depends On`, `Validation` column을 가진다.
- `Depends On`은 `-` 또는 comma-separated task ID 목록이다.
- `Progress`는 기계적으로 계산한다. `DONE` task는 `100%`, 나머지 status는 모두 `0%`다. 주관적인 부분 진척률을 만들지 않는다.
- Epic progress = DONE task 수 / 해당 epic task 수 × 100. Overall progress = sum(epic weight × epic progress) / sum(weight). Weight는 양의 유한 수다. 단순 평균을 원하면 모든 task를 weight=1인 단일 epic으로 묶는다. 빈 프로젝트는 `0%`다. 소수점 둘째 자리까지 표시한다.
- 반올림으로 미완료 작업이 100%가 되지 않도록 미완료 aggregate는 최대 99.99%로 표시한다.
- Epic 상태 우선순위: 모두 DONE → DONE; 하나라도 FAILED → FAILED; 하나라도 BLOCKED → BLOCKED; IN_PROGRESS 있음 → IN_PROGRESS; REVIEW 있음 → REVIEW; DONE+TODO 혼합 → IN_PROGRESS; 그 외 TODO.
- `DONE` task의 `Validation`은 반드시 `PASS: `로 시작하고 evidence를 적는다. 예: `PASS: npm test`, `PASS: helm template`, `PASS: deployed to dev EKS and smoke /health passed`.
- `FAILED` task의 `Validation`은 반드시 `FAIL: `로 시작하고 실패 증거를 적는다. 예: `FAIL: pytest 3 failed (log: tmp/test.log)`.
- 그룹 형식에서 `Overall Progress:` 대신 그룹별 `Progress:`를 쓰고, 계산 규칙은 같다.
- Helper는 shape와 consistency를 검사한다. Leader는 evidence가 실제이고 task에 충분한지 별도로 검토한다.

`python3 <skill>/scripts/progress.py <project>/PROGRESS.md`는 읽기 전용 검사다. 유효하면 `format`(grouped/legacy)과 그룹별(legacy는 단일) READY/epic/progress JSON, 불일치하면 stderr와 nonzero exit를 반환한다. 현재 snapshot만 검사하며 상태 전이 이력이나 실제 테스트 성공을 증명하지 않는다. 표 셀 안의 pipe 대신 `&#124;`를 사용하고 셀은 한 줄로 쓴다. 기존 비호환 progress 문서는 허락 없이 덮어쓰지 말고 수동으로 동일 규칙을 적용하거나 명시적으로 schema를 정리한다.

## 상태 전이

허용 status:

- `TODO`: 아직 시작하지 않음.
- `IN_PROGRESS`: 배정됐거나 구현 중.
- `REVIEW`: 구현이 끝났고 validation 또는 독립 review 대기.
- `DONE`: 구현과 필요한 validation이 모두 성공.
- `BLOCKED`: credential, access, secret, approval, 외부 권한, unresolved upstream dependency가 필요해 진행 불가. (rhymelog 분류: 홀딩)
- `FAILED`: 검증·빌드·배포가 실제로 실패했고 승격·재시도로도 해결하지 못해 사람의 판단이 필요한 상태. (rhymelog 분류: 오류)

조회 분류: 시작전=TODO, 실행중=IN_PROGRESS·REVIEW, 완료=DONE, 홀딩=BLOCKED, 오류=FAILED.

정상 전이:

```text
TODO -> IN_PROGRESS -> REVIEW -> DONE
```

검증 실패는 REVIEW → IN_PROGRESS로 되돌려 수정한다. 수정·모델 승격·재시도까지 소진했거나 사용자 판단이 필요한 실패면 FAILED(`FAIL: ` 증거)로 표시하고 독립 READY 작업을 계속한다. FAILED에 의존하는 Task는 READY가 아니다. 재시도를 결정하면 FAILED → TODO, blocker 해제는 BLOCKED → TODO로 되돌려 재배정한다. DONE 이후 회귀나 계약 변경이 발견되면 영향받은 Task를 REVIEW/IN_PROGRESS로 다시 열고, 의존한 완료 Task의 증거도 재평가한다. 진척률은 내려갈 수 있으며 이를 감추지 않는다. 일반적인 미완료 dependency 대기는 TODO로 두고, 실제 외부 blocker가 생긴 경우에만 BLOCKED를 쓴다.

`BLOCKED`는 실제 blocker에만 사용한다. 구현이 어렵다, 설계가 복잡하다, 파일이 많다, 시간이 오래 걸린다는 blocker가 아니다. 이 경우 task를 쪼개거나 model을 escalation하거나 다른 READY task를 배정한다.

`DONE`은 "코드를 작성했다"는 뜻이 아니다. Task completion criteria가 evidence와 함께 통과했다는 뜻이다. Integration, deployment, smoke test가 요청 범위라면 각각 별도 task로 관리한다.

## 작성 권한

Leader가 `PROGRESS.md`의 기본 writer다. Subagent는 파일을 동시에 수정하지 않고 status event를 leader에게 보고한다.

Leader는 특정 subagent에게 명시적인 exclusive handoff를 줄 수 있다. 이때 다음을 적는다.

- task ID
- 허용 status change
- 허용 row 또는 section
- 기대 validation evidence
- write ownership이 leader에게 돌아오는 time 또는 event

여러 agent가 `PROGRESS.md`를 동시에 수정하지 않게 한다. Subagent가 새 필수 작업을 발견하면 task proposal을 위로 보고한다. Leader가 ID, dependency, complexity, owner, model, reasoning, validation을 포함해 새 row를 추가한다.

## Dependency graph와 READY 선택

`Depends On`을 task graph로 취급한다. Task는 다음 조건을 만족할 때 READY다.

- status가 `TODO`
- 모든 dependency task가 `DONE`
- file ownership을 conflict 없이 배정 가능
- 필요한 credential 또는 외부 access가 이미 있거나 task에 필요 없음

Helper의 ready_tasks는 앞의 상태/의존성 두 조건까지만 계산한다. 실제 dispatch 직전에 리더가 소유권·외부 접근 조건을 추가로 확인한다.

모든 TODO를 실행하지 않는다. READY task만 실행한다. 복잡한 프로젝트에서는 보통 2~4개를 병렬로 진행한다. Architecture는 implementation보다 먼저, contract는 integration보다 먼저, schema는 repository보다 먼저, core engine은 integration test보다 먼저 둔다.

Task가 `BLOCKED`가 되어도 독립 READY task는 계속 진행한다. `Blockers`에는 missing item, affected tasks, owner, next unblock action을 적는다.

## Progress update event

다음 순간에는 `PROGRESS.md`를 갱신한다.

- project bootstrap(새 그룹 생성) 또는 resume
- task assignment: `TODO -> IN_PROGRESS`
- implementation complete: `IN_PROGRESS -> REVIEW`
- validation success: `REVIEW -> DONE`
- 실제 blocker: `BLOCKED`
- 해결하지 못한 실패: `FAILED`
- 새 필수 task 발견
- integration result, deployment result, smoke result, major decision
- final report 준비

모든 update는 task, decision, validation command, deployment evidence, blocker 중 하나로 추적 가능해야 한다. 새로 발견한 필수 작업을 다른 task 안에 숨기지 말고 새 row로 추가하고 dependency를 연결한다.

## Resume protocol

새 Rhymework session이 프로젝트를 이어받으면 다음 순서로 읽는다.

1. `AGENTS.md`·`CLAUDE.md`, 있으면 `docs/ROADMAP.md`
2. `PROGRESS.md` (`rhyme.py check`로 활성 그룹·READY 확인; legacy면 migrate)
3. 작업 폴더의 `plan.md`와 `qna.md` (기존 프로젝트는 `docs/MASTER_PLAN.md`)
4. 최신 `git status`와 diff
5. 기록된 최신 test, deployment, smoke evidence
6. `FAILED`, `BLOCKED`, `IN_PROGRESS`, `REVIEW` task

그 다음 다음 READY task를 선택한다. 기존 plan이 없거나, 낡았거나, 저장소와 모순되는 경우가 아니면 전체 프로젝트를 처음부터 다시 계획하지 않는다.

## Completion과 100%

다음 필수 항목이 모두 DONE이 되기 전에는 전체 프로젝트 complete 또는 `100%`를 보고하지 않는다.

- 필수 implementation
- 필수 test, lint, typecheck, build 또는 동등 validation
- integration validation
- 독립 리뷰와 확인된 지적의 수정
- 요청됐거나 필요한 target environment deployment
- 요청됐거나 필요한 smoke test
- documentation sync
- known issues와 blockers 기록

작업이 DONE이 되면 최종 보고 직전에 `rhyme.py sync`로 완료일을 남기고 작업 폴더 경로를 보고한다. 루트 `PROGRESS.md`의 그룹이었으면 `rhyme.py archive`로 옮기고 아카이브 경로를 적는다.

Target environment validation이 access 부족 때문에 불가능하면 관련 task를 `BLOCKED`로 유지하고 전체 progress를 정직하게 보고한다. 사용자가 요구를 바꾸지 않았다면 development deployment 요구를 local-only 증거로 대체하지 않는다.
