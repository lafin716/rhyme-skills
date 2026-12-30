---
name: rhymework
description: Autonomously scope and deliver software build requests, including /rhymework (Claude Code) or $rhymework (Codex). Infer planning, PROGRESS.md, task dependencies, model routing, parallel agents and target validation from the requested outcome and repository, even when the user only says build it. Reviews finished work independently, fixes confirmed gaps and records reusable rules. Runs only when invoked directly or handed off by kickoff.
argument-hint: "<작업 내용 | qna.md·plan.md 경로>"
disable-model-invocation: true
metadata:
  version: "2.0.0"
---

# Rhymework

사용자의 목표를 **완료 조건 → 계획 → 독립 영역 구현 → 리더 통합·검증 → 독립 리뷰 → 확인된 문제 수정 → 실제 환경 검증 → 규칙 기록**으로 완성한다. 복잡한 작업의 리더는 Lead Architect + Project Manager + Agent Orchestrator다. 기존 UI·이미지 워크플로도 유지한다.

## Claude Code 실행 환경

Claude Code에서 실행할 때만 적용한다(Codex에서는 이 절을 건너뛴다). 아래 항목은 본문과 참고 문서의 Codex/OMX 전용 실행 지침을 Claude Code에 대응시키며, 사용자의 범위·승인·프로젝트 지침을 바꾸지 않는다.

- `/rhymework <작업>`으로 호출한다. 전달된 작업 인자를 사용하며, 인자가 없으면 아래 호출 규칙을 따른다.
- 먼저 적용되는 `CLAUDE.md`와 프로젝트가 지정한 `AGENTS.md`를 확인한다. 개인 스킬의 참고 경로는 이 `SKILL.md`가 있는 디렉터리를 기준으로 해석한다.
- Codex 네이티브 서브에이전트 지시는 현재 Claude Code가 노출하는 `Agent` 도구(구버전에서는 `Task`)에 대응한다. 설치된 역할을 확인하고, 같은 역할이 없으면 사용 가능한 범용 에이전트에 executor/reviewer 등의 책임을 명시한다. 같은 파일의 동시 작성자는 하나이며, 구현자와 리뷰어를 분리한다. 서브에이전트가 없으면 순차 수행하고 그 한계를 기록한다.
- `executor`, `architect`, `critic` 등은 작업 책임이다. Codex 전용 `agent_type`, `fork_turns`, `functions.exec`, `collaboration.*`를 Claude에 실제 존재하는 도구/인자로 가정하지 않는다. 읽기·쓰기·검색·셸·진척 도구도 현재 제공되는 도구를 사용한다.
- 모델은 기본적으로 현재 Claude 모델을 상속한다. 작업 난이도와 모델 선택을 기록하되, 별도 선택이 필요하고 실제 지원될 때만 Claude 모델을 사용한다. 참고 문서의 Luna/Terra/Sol/Astra와 GPT 모델명은 논리적 tier 예시이지 Claude의 실행 모델명이 아니다. 지원하지 않는 reasoning effort 인자를 전달하거나 전역 모델 설정을 바꾸지 않는다.
- OMX/team/tmux 런타임은 실제 설치·사용 가능할 때만 사용한다. 필수가 아니며 없으면 네이티브 서브에이전트나 직접 실행으로 같은 소유권·검증 절차를 수행한다. 계획 위치는 기존 저장소 관례를 우선하고, 없으면 [work-documents.md](references/work-documents.md)의 `docs/plans/<번호>-<작업>/`을 사용한다.
- **스킬 설정(`.config`)을 먼저 읽는다.** 작업 시작 시 `python3 <skill>/scripts/skill_config.py --project <repo>`로 설정값을 확인한다(아래 "스킬 설정" 절).
- **리뷰어는 설정 `reviewer`를 따른다.** 계획·아키텍처 검토, Task 코드 리뷰, UI 리뷰, 통합·최종 리뷰 등 이 스킬의 모든 리뷰에 적용한다.
  - `reviewer=codex`(기본): 구현자와 다른 reviewer 서브에이전트가 상세 프롬프트를 만들어 `codex exec`로 1차 리뷰를 받고, 지적을 직접 검증해 리더에게 정리해 보고한다. 리뷰가 필요할 때 [codex-review.md](references/codex-review.md)를 읽는다. Codex를 쓸 수 없거나 코드 외부 전송이 금지되면 Claude reviewer로 대체하고 그 사실을 기록한다.
  - `reviewer=claude`: Codex를 호출하지 않고 구현자와 다른 Claude reviewer 서브에이전트가 같은 프롬프트 체크리스트([codex-review-prompt.md](templates/codex-review-prompt.md))와 판정 형식으로 직접 리뷰한다. UI 리뷰의 화면 실행·스크린샷은 리더 또는 UI 검증 agent가 맡는다.
  - 보고와 PROGRESS에 실제로 쓴 리뷰어와 설정 출처를 남긴다.
- `agents/openai.yaml`은 원본 Codex 메타데이터로 Claude 실행에는 사용하지 않는다. 스킬 설치 자체가 외부 메시지 전송·운영 배포·파괴적 변경의 추가 승인을 의미하지 않는다.

## 스킬 설정 (`.config`)

스킬 동작을 바꾸는 변수는 `.config` 파일(`key=value`, `#` 주석)로 지정한다. 아래 순서로 읽고 뒤쪽이 키 단위로 덮어쓴다.

1. 기본값
2. 업데이트 안전 전역 파일: `${XDG_CONFIG_HOME:-~/.config}/rhyme-skills/rhymework.config`
3. 전역 스킬 폴더: `~/.agents/skills/rhymework/.config`, `~/.claude/skills/rhymework/.config`(같은 폴더면 한 번), 실행 중인 스킬 폴더
4. 프로젝트 스킬 폴더: `<repo>/.agents/skills/rhymework/.config`, 그 다음 `<repo>/.claude/skills/rhymework/.config`

| 키 | 값 | 기본 | 의미 |
|----|----|------|------|
| `reviewer` | `codex` \| `claude` | `codex` | Claude Code에서 모든 리뷰의 1차 리뷰어. Codex 런타임에서는 무시하고 네이티브 reviewer를 쓴다. |

- `python3 <skill>/scripts/skill_config.py --project <repo> --get reviewer`로 값 하나를, `--explain`으로 읽은 파일·값·출처를 확인한다. 모르는 키나 잘못된 값은 경고 후 무시된다.
- `npx skills add/update`는 설치된 스킬 폴더를 지우고 다시 만들므로 전역 스킬 폴더의 `.config`는 업데이트 때 사라진다. 유지할 전역 설정은 업데이트 안전 전역 파일에 둔다. 예시는 [config.example](config.example).
- 사용자가 대화에서 리뷰어를 직접 지정하면 그 지시가 설정보다 우선한다.

## 호출과 경계

- Claude Code의 `/rhymework <작업>`, Codex의 `$rhymework <작업>`, 메시지로 전달된 같은 표기를 작업 요청으로 해석한다. 임의 슬래시 명령을 등록한다고 주장하지 않는다.
- 인자가 없으면 현재 미완료 목표를 사용하고, 목표도 없으면 한 번만 간결히 묻는다.
- 계획만 요청하면 계획에서 끝낸다. 채팅만 요청하면 파일을 만들지 않는다. 구현까지 요청했다면 계획 후 승인된 범위에서 계속 실행한다.
- 적용되는 AGENTS.md, 사용자 범위, 기존 변경·저장 데이터·공개 인터페이스를 보존한다. 기존 커밋·배포 정책을 따르며 요청 범위를 확대하지 않는다.
- kickoff에서 넘겨받았으면 전달된 결정, 제외 범위, 완료 조건, 진행 방식을 그대로 쓰고 다시 묻거나 처음부터 계획하지 않는다. 계획 확인이 필요하다고 전달됐으면 `plan.md`를 승인받은 뒤 구현한다. goal과 함께 진행하기로 했으면 계획까지 마친 뒤 `/goal` 문구를 보여주고, 사용자가 입력할 때까지 구현하지 않는다.
- 이미 위임받은 하위 에이전트는 자기 Task만 수행한다. 재계획·재위임·최종 승인은 리더에게 보고한다.

## 1. 상태 확인과 실행 규모 선택

먼저 저장소, 기존 계획·진행 문서, 구현, 테스트, 디자인, 사용 가능한 도구·역할을 확인한다. 요구사항마다 번호(AC1, AC2…)와 확인 방법을 붙인 완료 조건을 정해 짧게 알리고, 모두 충족할 때까지 진행한다. `/goal` 설정 여부와 관계없이 적용한다. 실제 UI 변경이면 현재 화면도 확인한다.

| 모드 | 선택 기준 | 실행 방식 |
|---|---|---|
| Lightweight | 짧은 설명, 한 파일 bug fix, README 한 줄 등 | 직접 수행·관련 검증. 새 PROGRESS/프로젝트 문서/서브에이전트 불필요 |
| Scoped feature | 한 컴포넌트의 API·페이지·테스트 등 | 간결한 계획과 필요한 구현·검증. 병렬 이익이 있을 때만 위임 |
| Project Orchestration | 아래 복잡성 신호가 여러 개이거나 명시적 프로젝트 관리 요청 | 문서·계약·Task Graph 기반 반복 실행 |

복잡성 신호: 여러 디렉터리/컴포넌트, frontend+backend, infra/Kubernetes/AWS, DB schema, 외부 integration, 장기·다단계 작업, 3개 이상 독립 Task, 병렬 개발, 서버 배포, architecture 결정, 테스트·문서·배포 전체 요청. 단일 키워드나 파일 수만으로 승격하지 않는다. 단순히 “계획”이라는 표현을 썼다고 전체 모드를 강제하지 않는다. PROGRESS와 서브에이전트 병렬 관리를 명시하면 프로젝트 모드를 사용한다.

**사용자는 원하는 결과만 말하면 된다.** 계획·PROGRESS·서브에이전트·모델·reasoning·테스트를 요청문에 나열할 필요가 없다. 요청의 의미와 저장소에서 필요한 구성요소·의존성·운영 환경을 추론하여 위 기준을 적용한다. 복잡한 프로젝트로 판단되면 계획 문서, PROGRESS, 계약, Task Graph, 난이도별 모델/effort, 유용한 병렬 구현, 통합·검증·문서 동기화를 기본 수행하며 각 절차의 사용 여부를 다시 묻지 않는다. “명시되지 않았다”는 이유로 생략하지 않는다.

예: “EKS에서 회사 공용 k6 부하테스트 플랫폼 MVP를 만들어줘”만으로도 실행 관리·UI/API·k6 실행·인프라 등 필요한 경계를 조사하고 프로젝트 모드를 선택한다. 실제 범위는 기존 구현과 MVP 목표에 맞춰 정하며 이미 있는 컴포넌트를 불필요하게 다시 만들지 않는다. 반대로 “버튼 하나 만들어줘”는 작은 작업으로 유지한다. 합리적인 가정과 선택한 모드를 짧게 알리고 진행한다. 핵심 제품 목적이 전혀 없는 요청만 필요한 정보를 묻고, 계획만/코드만/배포 금지 등 사용자의 명시적 제한을 우선한다.

Scoped feature와 프로젝트 모드에서는 [work-documents.md](references/work-documents.md)를 읽고 문서 위치·형식과 로드맵 갱신을 따른다. Scoped feature의 계획 위치는 기존 관례(OMX를 쓰는 저장소는 `.omx/plans/`) → `docs/plans/<번호>-<작업>/plan.md` 순이다. 경로 제한 시 허용된 위치나 채팅을 사용한다. 목표·범위·유지할 동작·소유권·공통 계약·선행 의존성·검증을 포함한다. 아키텍처/다수 요구사항 계획은 별도 architect/critic 검토 후 구현한다.

## 2. 프로젝트 실행

프로젝트 모드에서만 [orchestration.md](references/orchestration.md), [task-decomposition.md](references/task-decomposition.md), [progress-management.md](references/progress-management.md)를 읽는다. 기존 프로젝트는 재개 절차로 시작하고 처음부터 다시 계획하지 않는다. 문서가 없거나 보완할 때만 [project-templates.md](references/project-templates.md)를 읽는다.

**READ STATE → CHECK DEPENDENCIES → SELECT READY TASKS → CLASSIFY COMPLEXITY → SELECT MODEL / REASONING → ASSIGN FILE OWNERSHIP → SPAWN SUBAGENTS → COLLECT RESULTS → VALIDATE → INTEGRATE → UPDATE PROGRESS → REPEAT**

SPAWN은 현재 도구가 허용하고 병렬 실행 이익이 있을 때 적용한다. 그렇지 않으면 동일한 소유권 묶음을 순차 수행하고 실제 실행 방식과 제한을 기록한다.

- 구현 전에 MASTER_PLAN·ARCHITECTURE·계약과 Task Graph를 정한다. 작업 폴더의 `progress.md`(이하 PROGRESS)가 Task 상태의 Single Source of Truth다. 전역 `docs/ROADMAP.md`에는 작업 단위 상태와 링크만 둔다.
- 새 요청(실행)마다 `python3 <skill>/scripts/rhyme.py new-work --name <작업> --title … --request …`로 작업 폴더의 `progress.md`(그룹 `G0001`… 하나)를 만들고 Task를 쓴다. `qna.md` 폴더가 이미 있으면 `--name` 대신 `--folder <번호>-<작업>`을 쓴다. 갱신 후 `rhyme.py sync`. 완료돼도 옮기지 않는다. 재개는 그 작업의 장부를 이어가며, 루트 `PROGRESS.md`에 진행 중인 그룹이 있으면 그 파일에서 끝낸다. 이력은 `/rhymelog`, 현황은 `/rhymeoverview`.
- 리더는 아키텍처·계획·계약·의존성·배정·리뷰·통합·충돌 해결·진척·최종 검증을 소유한다. 독립 구현은 소유 범위를 묶어 보통 2–4개 agent에 배정한다. Task 하나마다 새 agent를 만들지 않는다.
- 완료된 dependency를 가진 READY Task만 실행한다. 같은 파일의 동시 작성자는 하나다. 기본적으로 리더만 PROGRESS·계획·공유 계약을 쓴다. 하위 에이전트의 상태 이벤트도 리더가 반영한다.
- `TODO → IN_PROGRESS → REVIEW → DONE`; 외부 요인으로 진행 불가 시 BLOCKED, 수정·승격·재시도를 소진한 실제 실패는 FAILED(`FAIL: ` 증거). FAILED에 의존한 Task는 READY가 아니다. 구현만 끝났으면 REVIEW다. 해당 검증 성공과 증거 없이는 DONE이 아니다. 통합·필요한 배포·Smoke Test·문서 갱신도 Task로 추적한다.
- 새로운 필수 작업은 ID·의존성·난이도를 추가한 후 실행한다. 한 Task가 막혀도 독립 READY 작업은 계속한다.

## 3. 모델과 서브에이전트

Scoped feature의 난이도 결정, 첫 위임 또는 실패 승격 시 [agent-model-routing.md](references/agent-model-routing.md)를 읽는다. LOW/LIGHT/low, MEDIUM/STANDARD/medium, HIGH/ADVANCED/high, CRITICAL/PREMIUM/high가 기본이며 Luna/Terra/Sol/Astra는 후보 계열이다. 실제 도구·역할의 지원 모델과 effort를 확인하고 선택 근거와 적용값을 기록한다. 직접 구현하는 Scoped feature도 계획에 난이도·목표 tier/effort와 현재 실행값 또는 선택 불가를 기록한다. 모델 전환만을 위해 불필요한 agent를 만들지 않는다. 선택 불가 시 분할·리뷰로 보완하고 계속한다.

설치된 역할을 명시한다. OMX 일반 구현은 executor, worker는 활성 team 전용이다. 모델 override와 역할 고정이 충돌하면 역할 제약을 따른다. 네이티브 도구가 없으면 같은 소유권 순서로 직접 수행하고 병렬 실행했다고 보고하지 않는다. 파일 기반 handoff를 기본으로 하며 전체 대화 복사는 피한다.

모드와 관계없이 위임할 때 [task-handoff.md](templates/task-handoff.md)의 역할·요구사항·소유권·입출력·검증·완료 기준을 전달한다. Scoped feature는 존재하는 계획/디자인 경로만 전달하고 handoff 때문에 PROGRESS나 MASTER_PLAN을 새로 만들지 않는다.

## 4. 통합·리뷰·검증·배포

Lightweight를 제외한 모든 작업은 구현과 로컬 검증이 끝나면 [validation-and-deployment.md](references/validation-and-deployment.md)의 독립 리뷰를 1회 거친다. 요구사항 누락·버그·빠진 예외를 찾고, 사실로 확인된 것만 고쳐 다시 검증한 뒤, 재발할 수 있는 것만 규칙으로 남긴다.

실제 UI·이미지를 변경할 때만 [ui-workflow.md](references/ui-workflow.md)를 반드시 읽는다. 기존 이미지 확인·출처·디자인 일관성·독립 리뷰·실제 UI 조작·여러 화면 크기의 스크린샷 검증을 적용한다.

리뷰를 실행할 때 Claude Code에서는 설정 `reviewer`에 따라 [codex-review.md](references/codex-review.md)를 따른다. `reviewer=codex`이면 UI 리뷰도 Codex가 `--ui-run`으로 앱을 띄우고 헤드리스 브라우저로 조작·스크린샷까지 수행한 뒤 리뷰하며, Claude 측은 결과와 스크린샷을 직접 확인한다. `reviewer=claude`이면 화면 실행·조작·스크린샷과 리뷰를 Claude 측이 한다.

통합·target 환경 검증을 준비할 때 [validation-and-deployment.md](references/validation-and-deployment.md)를 읽는다. 구현자와 위험 작업 리뷰어를 분리하고 실제 diff를 검토한다. 요청 맥락과 저장소에서 target 검증 필요성을 스스로 판단한다. 승인된 개발환경이 확인되면 별도의 “배포·Smoke Test” 문구 없이 local validation → development deployment → integration → Smoke Test → documentation sync를 수행한다. 대상이나 권한을 특정할 수 없으면 필요한 정보만 묻고, 외부 접근 불가 시 증거와 재개 조건을 BLOCKED로 남기며 다른 작업을 계속한다.

## 5. 종료와 보고

모든 완료 조건과 필수 구현·테스트·빌드·통합·독립 리뷰 지적 처리·요청된 target 검증·Smoke Test·문서 동기화가 충족돼야 완료다. 해당하지 않는 단계는 이유를 기록한다. 누락되거나 BLOCKED/FAILED인 필수 작업이 있으면 100%/완료를 선언하지 않는다.

milestone마다 결과·진행 중 영역·blocker를 짧게 알린다. 최종 보고는 사용자 언어로 Group(ID·진척률·작업 폴더), Overall Progress, Completed, Not Completed, Validation Results, Review Result(리뷰어, 지적별 처리와 추가한 규칙), Deployment Result, Smoke Test Result, Known Issues, Important Files, How to Continue를 포함한다. 개발환경 가이드가 있으면 경로를 명시한다. 작은 작업은 해당 항목만 간결히 보고한다.
