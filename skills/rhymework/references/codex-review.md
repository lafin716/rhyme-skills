# Codex 위임 리뷰 (Claude Code)

Claude Code에서 실행할 때 Rhymework의 **모든 리뷰**(계획·아키텍처 검토, Task 코드 리뷰, UI 리뷰, 통합·최종 리뷰)는 이 절차를 따른다. 구현 모델과 다른 모델이 1차 리뷰를 하게 하여 같은 모델의 맹점이 겹치지 않게 하는 것이 목적이다. Codex 런타임에서 Rhymework를 실행할 때는 이 문서를 적용하지 않고 기존 네이티브 reviewer 절차를 사용한다.

## 리뷰어 설정

리뷰 전에 리더가 스킬 설정 `reviewer`를 확인한다.

```sh
python3 <skill>/scripts/skill_config.py --project <repo> --get reviewer   # codex | claude
```

- `codex`(기본): 아래 절차 전체를 따른다.
- `claude`: Codex를 호출하지 않는다. 역할·handoff·산출물 디렉터리·diff 고정·프롬프트 작성(2–4단계)·판정·보고 형식은 같게 하되, 5단계 대신 reviewer 서브에이전트가 채운 프롬프트를 체크리스트로 삼아 직접 리뷰하고 `review.md`에 finding을 `source: reviewer`로 적는다. UI 리뷰의 화면 실행·스크린샷은 리더 또는 UI 검증 agent가 [ui-workflow.md](ui-workflow.md)대로 한다. 이 경우는 "대체 경로"가 아니라 설정에 따른 정상 경로이므로 "Codex 리뷰 미실행"으로 기록하지 않고 `reviewer=claude (출처)`를 기록한다.
- 사용자가 대화에서 리뷰어를 지정하면 설정보다 우선한다.

Lightweight 작업에는 리뷰를 추가하지 않는다. 그 밖의 작업은 마지막에 [validation-and-deployment.md](validation-and-deployment.md)의 독립 리뷰를 1회 거친다. 이 문서는 절차가 리뷰를 요구하는 곳의 리뷰어를 Codex 위임으로 바꾸는 것이다.

## 역할

- **리더**: 리뷰 대상·범위·검증 증거를 정하고 reviewer 서브에이전트를 하나 띄운다. 결과를 받아 수정 Task로 연결한다.
- **Reviewer 서브에이전트** (`Agent` 도구, 구현자와 다른 agent): 리뷰 패킷을 만들고 Codex를 실행한 뒤 지적을 검증하여 리더에게 정리해 보고한다. 직접 코드를 고치지 않는다.
- **Codex** (`codex exec`, 기본 read-only sandbox, UI 실행 리뷰만 `--ui-run` full access): 상세 프롬프트에 따라 1차 리뷰를 하고 구조화된 JSON을 반환한다.

같은 Task에 리뷰가 여러 번 필요하면(수정 후 재리뷰) 가능하면 같은 reviewer 서브에이전트를 재사용한다.

## 리더 → Reviewer handoff

[task-handoff.md](../templates/task-handoff.md) 형식에 다음을 추가한다.

- Review kind: code / plan / ui / integration / release-readiness
- 리뷰 범위: Task 소유 파일 목록, 기준 revision 또는 diff 생성 방법
- 읽을 문서: 계획·ARCHITECTURE·계약·TEST_STRATEGY·적용되는 AGENTS/CLAUDE.md
- 구현자 보고 요약과 남은 불확실성
- 리더가 확보한 검증 증거(명령·결과·로그 경로)
- UI 리뷰: 앱 실행 명령·포트·대표 화면과 조작 시나리오·지원 viewport·디자인 기준 문서. Claude 측이 이미 찍은 스크린샷이 있으면 그 경로(`<screen>-<viewport>.png`)
- 리뷰 산출물 디렉터리(아래 참고)

## Reviewer 절차

1. **사전 확인**: `command -v codex`. 없거나 이후 단계가 실패하면 "대체 경로"로 간다.
2. **산출물 디렉터리**: 프로젝트 모드는 기존 검증 기록 위치 옆(예: `docs/reviews/<Task ID>/<n>/`), Scoped feature는 `${TMPDIR:-/tmp}/rhymework-reviews/<repo>-<task>-<timestamp>/`. 저장소 관례상 리뷰 기록을 커밋하지 않으면 저장소 밖에 둔다.
3. **diff 고정**: Task 소유 파일로 범위를 한정해 `diff.patch`를 만든다. 예: `git diff <base> -- <owned paths> > diff.patch`, 추적되지 않는 새 파일은 `git diff --no-index /dev/null <file> >> diff.patch`로 덧붙인다. `codex review --uncommitted`는 다른 agent의 진행 중 변경까지 섞이므로 쓰지 않는다. 계획 리뷰는 diff 대신 계획 문서 경로를 범위로 쓴다.
4. **프롬프트 작성**: [codex-review-prompt.md](../templates/codex-review-prompt.md)를 채워 `prompt.md`로 저장한다. 위험 영역 체크리스트는 해당하는 것만 남기고, Task 특유의 확인 사항(계약의 특정 필드, 이전 리뷰 지적의 수정 여부 등)을 구체적으로 추가한다. 응답 언어는 사용자 언어로 지정한다. Secret 값은 넣지 않는다.
5. **실행**:
   ```sh
   <skill>/scripts/codex_review.sh --repo <repo> --prompt <dir>/prompt.md --out <dir> \
     [--ui-run] [--image <dir>/shots/home-375.png ...] [--effort high]
   ```
   기본 effort는 high, CRITICAL 범위(아키텍처·보안·최종 릴리즈 리뷰)는 `--effort xhigh`를 쓸 수 있다. 수 분이 걸리므로 Bash 타임아웃을 최대(600000ms)로 주거나 백그라운드로 실행해 완료를 기다린다. 타임아웃이 나면 범위를 나눠 다시 실행한다.
6. **지적 검증**: `codex-result.json`의 각 finding을 실제 코드·문서·스크린샷에서 확인하고 판정한다.
   - `CONFIRMED`: 근거 코드와 실패 시나리오를 직접 확인했다.
   - `PLAUSIBLE`: 근거는 맞지만 실패 여부를 확정할 수 없다(런타임·환경 의존 등).
   - `REJECTED`: 근거가 틀렸거나 이미 처리돼 있다. 반드시 반박 근거(파일:라인)를 적는다.
   지적을 삭제하거나 합치지 않는다. 판정은 바꿀 수 있어도 원본 severity는 함께 보존한다. Codex가 놓쳤다고 판단되는 중대한 문제를 reviewer가 발견하면 `source: reviewer`로 따로 추가한다.
7. **보고 파일**: 같은 디렉터리에 `review.md`로 판정 결과를 저장한다.
8. **리더에게 반환**(간결하게):
   - Codex 실행 여부, 모델/effort(알 수 없으면 config 기본값 또는 unknown), 소요 시간, verdict
   - 판정별 finding 표: ID / severity / 판정 / file:line / 한 줄 요약 / 수정 방향
   - `not_checked` 중 리더가 보완해야 할 검증
   - 산출물 경로(`prompt.md`, `diff.patch`, `codex-result.json`, `review.md`)

## 리더의 처리

- CONFIRMED critical/high는 수정 Task로 연결하고 수정 후 관련 검증과 **재리뷰**를 한다. 재리뷰 프롬프트에는 이전 finding ID와 수정 diff를 넣고 "이 지적들이 해결됐는지, 수정이 새 문제를 만들었는지"를 확인하게 한다.
- PLAUSIBLE은 검증 Task(테스트 추가, 실제 환경 확인)로 확정하거나 Known Issues에 남긴다.
- REJECTED는 반박 근거가 타당한지 리더가 훑어본다. 근거가 약하면 PLAUSIBLE로 취급한다.
- medium/low는 범위와 비용을 보고 수정하거나 Known Issues에 기록한다.
- 같은 Task에서 리뷰-수정 반복이 3회를 넘으면 반복을 멈추고 원인 분리·Task 재분할을 검토한다.
- PROGRESS/검증 기록에 리뷰 산출물 경로와 verdict를 증거로 남긴다. REVIEW → DONE은 CONFIRMED critical/high가 남아 있지 않을 때만 가능하다.

## UI 리뷰

`reviewer=codex`이면 Codex가 화면 실행부터 맡는다(`--ui-run`). 이 모드는 Codex를 `danger-full-access` sandbox로 실행해 개발 서버 bind와 헤드리스 Chromium을 허용한다. read-only/workspace-write sandbox에서는 macOS에서 서버 bind와 Chromium 실행이 막힌다.

- 프롬프트의 "UI run" 절에 실행 명령, `0.0.0.0` 또는 `127.0.0.1`의 빈 포트, 대표 화면 × viewport, 조작 시나리오와 기대 결과를 적는다. 스크린샷은 `<review-dir>/shots/<screen>-<viewport>.png`(조작 전후는 `before`/`after`)로 저장하게 한다.
- 브라우저는 프로젝트에 이미 있는 Playwright 등 설치된 도구를 쓰게 한다. 패키지 설치·배포·외부 네트워크 호출·소스 수정은 금지하고, 띄운 서버·브라우저는 종료하게 한다.
- `--ui-run`은 실행 전후 추적 파일 상태를 비교해 달라지면 exit 6으로 실패한다. 이때 reviewer는 `git status`/`git diff`로 변경을 확인하고 리더에게 알린다. 다른 agent가 같은 작업 트리를 동시에 수정 중이면 오탐이 날 수 있으므로 그 경우 결과를 리더가 판단한다. 리뷰 끝에 포트가 남아 있으면(`lsof -i :<port>`) reviewer가 정리한다.
- 앱을 띄울 수 없으면(필요한 secret·외부 서비스·장치 등) Claude 측이 [ui-workflow.md](ui-workflow.md)대로 찍은 스크린샷을 `--image`로 첨부해 read-only로 리뷰한다. 프롬프트의 "Attached screenshots"에 각 이미지가 무엇인지 적는다.
- Codex의 시각 지적도 reviewer가 스크린샷을 직접 보고 판정한다. 최종 시각 확인 책임은 여전히 리더에게 있다.

`reviewer=claude`이면 화면 실행·조작·캡처는 [ui-workflow.md](ui-workflow.md)대로 Claude 측이 하고 reviewer 서브에이전트가 코드와 스크린샷을 직접 리뷰한다.

## 대체 경로

`reviewer=codex`인데 Codex CLI가 없거나, 인증 실패·쿼터 초과·타임아웃 반복·잘못된 결과(exit 3/4/5)가 나면 reviewer 서브에이전트가 같은 프롬프트와 체크리스트로 직접 리뷰한다. 이때 보고서와 PROGRESS에 "Codex 리뷰 미실행(사유) — Claude reviewer로 대체"를 명시한다. Codex 리뷰를 실행했다고 보고하지 않는다.

다음 경우에는 Codex로 코드를 보내지 않고 대체 경로를 쓴다: 사용자나 프로젝트 지침(AGENTS/CLAUDE.md, 보안 정책)이 외부 AI 서비스로의 코드 전송을 금지하는 경우, 리뷰 범위에 제거할 수 없는 secret이 포함된 경우.
