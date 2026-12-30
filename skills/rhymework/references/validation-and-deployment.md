# 통합, target 환경 검증, 종료

## 검증 계약

Task 배정 전에 실행할 명령, 환경, 관찰할 결과를 TEST_STRATEGY/Task contract에 정한다. 단위/통합 테스트, build, lint, typecheck, helm template, manifest validation, 실제 deployment, UI 조작 중 해당 작업을 증명하는 검사를 선택한다. 코드가 바뀌면 영향받은 증거를 갱신한다. 명령/결과/시각/코드 revision 또는 snapshot/로그 경로를 보관하며 secret은 제거한다.

구현 에이전트는 검증을 실행해 결과를 보고하고 리더는 실제 diff·출력과 수용 기준을 확인한다. 단순 PASS 문자열, agent의 자신감, 예전 코드의 테스트 성공은 완료 증거를 대체하지 않는다. 독립 통합 Task는 합쳐진 코드에서 검증한다.

## 독립 리뷰

Lightweight를 제외한 모든 작업에 적용한다. 배포가 있으면 배포 전에 마친다.

1. **요청**: 리뷰어는 설정 `reviewer`를 따른다. Claude Code에서는 [codex-review.md](codex-review.md)의 절차로, Codex에서는 구현하지 않은 새 서브에이전트로 진행한다. 원래 요청, `qna.md`의 결정과 완료 조건, 계획, 전체 diff, 검증 출력을 준다. 구현자의 설명은 넣더라도 검증되지 않은 주장으로 표시한다. 리뷰어는 파일을 수정하지 않는다.
2. **확인 항목**: 완료 조건별 충족 여부와 근거, 요구사항 누락, 버그, 빠진 예외(빈 값·경계값·실패·권한·동시 실행·기존 데이터 중 해당하는 것), 유지하기로 한 동작의 변경, 빠진 테스트. 지적마다 파일·줄과 재현 상황을 적게 한다.
3. **판단**: 리더가 코드나 테스트로 사실인지 확인한다. 오탐은 근거를 남기고 닫는다. 범위를 넓히는 제안은 고치지 않고 사용자에게 알린다.
4. **수정**: 실제 문제를 고치고 영향받은 검증을 다시 실행한다. 버그는 가능하면 실패하는 테스트를 먼저 만든다. 데이터·보안·계약에 영향을 주는 수정이 있었을 때만 고친 부분을 1회 다시 리뷰하고, 그 뒤에 남은 문제는 Known Issues로 보고한다.
5. **기록**: 지적과 처리 결과를 `review.md`(Scoped feature는 `plan.md`의 `## 리뷰`)에 적고 대화에도 요약한다. codex-review.md의 산출물 디렉터리에 남는 같은 이름의 `review.md`는 원본 판정 기록이며, 작업 폴더의 문서에서 링크한다.

### 규칙 기록

실제로 수정한 지적 중 **다시 일어날 수 있고, 이 프로젝트에 특화됐으며, 코드만 봐서는 알기 어려운 것**만 남긴다. 일회성 실수나 일반 상식은 남기지 않는다.

- 테스트·린트·타입으로 막을 수 있으면 그것으로 막고 문장 규칙은 추가하지 않는다.
- 아니면 프로젝트의 기존 지침 파일(CLAUDE.md 또는 AGENTS.md)에 한 줄로 추가한다. 비슷한 규칙이 있으면 새로 쓰지 않고 그것을 다듬는다. 다른 기존 내용은 바꾸지 않는다.
- 지침 파일이 없으면 만들지 않고 추가할 문구를 최종 보고에서 제안한다. 전역 지침은 고치지 않는다.

### 위험 영역

기존 여러 화면 UI 작업의 독립 리뷰를 유지한다. Authentication/Authorization, RBAC/IAM/IRSA, raw script execution, network policy, compiler/state machine, DB migration, infrastructure는 위험에 맞는 별도 reviewer를 둔다. ADVANCED/high 후보로 구현했다면 별도 ADVANCED/high reviewer, 프로젝트 전체 최종 리뷰는 PREMIUM/high를 우선하되 실제 모델 지원을 따른다.

Claude Code에서 실행할 때 모든 독립 리뷰는 설정 `reviewer`를 따른다. `codex`(기본)이면 [codex-review.md](codex-review.md)에 따라 reviewer 서브에이전트가 Codex에 위임하고 결과를 검증해 보고한다. `claude`이면 구현자와 다른 Claude reviewer 서브에이전트가 같은 체크리스트로 직접 리뷰한다. 위의 tier 권장은 Codex effort(high, CRITICAL은 xhigh 가능)와 reviewer 서브에이전트 선택에 적용한다. 리뷰 산출물 경로, 사용한 리뷰어, verdict를 검증 증거로 남긴다.

리뷰어는 먼저 bug, missing test, security risk, contract violation, race, integration/operational risk를 찾는다. 전체 코드를 다시 작성하지 않는다. 리더가 지적을 Task/수정에 연결하고 관련 검증 후 닫는다. 실제 reviewer가 없으면 독립 리뷰를 실행했다고 보고하지 않는다.

## Target 환경

계획에서 로컬/개발 서버/cluster, 계정·region·namespace·서비스 주소, 접근 방법, 배포 범위, 검증 책임자를 식별한다. 사용자가 “로컬에서는 어렵고 개발 서버에서 테스트”라고 하면 이를 따른다. 로컬 완전 재현을 새 필수 과제로 만들지 않는다.

“만들어줘”에는 결과를 증명하는 테스트·Smoke 설계도 포함한다. “EKS에서 사용할 플랫폼”처럼 target이 결과의 일부이거나, 기존 프로젝트 지침에서 개발 배포를 완료 조건으로 정했다면 배포·target integration·Smoke를 자동으로 계획에 포함한다. 세션의 기존 권한과 신뢰할 수 있는 프로젝트 운영 지침이 특정 개발 대상의 배포를 허용하고 대상/명령/접근이 확인되면, 사용자가 매번 “배포하고 Smoke Test”라고 쓰지 않아도 실행한다. kube context나 credential의 존재만으로 외부 변경 권한을 추론하지 않는다. 운영 배포, 새로운 유료 인프라 생성, 파괴적 migration은 일반적인 “만들어줘”에서 임의로 승인된 것으로 취급하지 않는다.

로컬 도구처럼 외부 배포가 필요 없는 결과는 적절한 로컬 실행/Smoke로 검증한다. 개발 대상이 불명확하면 먼저 기존 문서·config·배포 스크립트를 확인하고 해결되지 않는 대상/권한만 질문한다. 그동안 독립적인 구현·검증·문서는 계속한다.

1. 가능한 local validation: build/unit/lint/typecheck/manifest 검증.
2. 요청과 권한으로 특정된 development target을 확인하고 배포 artifact/revision, config/secret reference, migration 순서, rollback 경로를 기록한다.
3. 기존 배포 명령을 실행하고 rollout/health를 실제 관찰한다. 개발 배포 요청은 그 범위에서 계속 실행할 권한이다. 사용자가 이미 승인한 범위의 확인을 반복하지 않는다. 다른 계정/운영 환경/파괴적 migration으로 범위가 바뀌거나 권한이 없으면 필요한 결정만 요청한다.
   이 범위는 식별된 non-production account/cluster/namespace, 검토한 명령과 테스트 데이터, 비파괴적 rollout을 뜻한다. 대상이 불명확하면 저장소 설정과 접근 정보를 먼저 확인하고, 여전히 대상을 특정할 수 없을 때만 질문한다.
4. 실제 endpoint/namespace에서 integration과 Smoke를 실행한다. health 외에 대표 사용자 흐름·의존 서비스·권한/실패 처리 중 MVP 수용 기준을 증명한다. 테스트 데이터·부하 한도·cleanup도 정한다.
5. 실패 시 로그를 수집하고 영향 범위에 맞는 rollback 또는 수정 후 재검증을 수행한다. 데이터 손실 가능한 rollback을 추측해 실행하지 않는다.
6. 실제 차이와 결과를 개발환경 가이드·TEST_STRATEGY·MASTER_PLAN·PROGRESS에 반영한다.

Credential 없음, AWS 권한 부족, cluster 접근/VPN/외부 승인/secret 누락은 정상 BLOCKED다. 실패 증거, 영향 Task, 해제 조건을 적고 독립 작업은 계속한다. 구현 난이도·파일 수·소요 시간은 BLOCKED 이유가 아니다. 이를 분할/승격한다. 외부 환경에 대한 증거가 없으면 simulated/static 결과를 실제 배포 성공으로 표시하지 않는다.

## 완료 및 최종 보고

필수 구현·테스트·빌드·통합·필요한 target 검증·Smoke·문서 sync·최신 PROGRESS와 Known Issues가 모두 확인돼야 전체 완료다. 검증 불가 필수 항목은 BLOCKED/미완료이며 단순 N/A로 제외하지 않는다. 실제로 해당하지 않는 단계만 계획에 근거를 남겨 제외한다. 범위 변경은 이유와 사용자 권한을 보존하고 완료율을 높이기 위해 필수 Task를 지우지 않는다.

최종 답변 항목:
- Group: 그룹 ID·진척률, 아카이브했으면 `progress-archive/<Group>.md` 경로.
- Overall Progress: 계산 방식과 수치.
- Completed / Not Completed: 기능과 blocker.
- Validation Results: 명령과 실제 결과/증거.
- Review Result: 리뷰어, 지적별 판단과 처리, 추가한 테스트·규칙.
- Deployment Result / Smoke Test Result: target·revision·결과 또는 미실행 사유.
- Known Issues: 남은 위험과 영향.
- Important Files: 계획, progress, 검증 기록, setup guide.
- How to Continue: 다음 READY/해제 조건/재개 순서. 가이드가 있으면 “개발 서버 구축·재배포는 docs/DEV_SERVER_SETUP.md를 먼저 확인”이라고 안내한다.
