# rhyme-skills

개인 에이전트 스킬 모음.

## Skills

| Skill | 설명 |
|-------|------|
| [kickoff](skills/kickoff/SKILL.md) | 작업을 파악해 진행 방식을 추천하고, 확인받은 뒤 인터뷰나 구현으로 연결 (`/kickoff <작업>`) |
| [rhymeqna](skills/rhymeqna/SKILL.md) | 한 번에 하나씩 질문해 요구사항을 확정하고 `qna.md`로 기록 (`/rhymeqna <작업>`) |
| [rhymework](skills/rhymework/SKILL.md) | 소프트웨어 빌드 요청을 자율적으로 계획·분해·병렬 실행·검증하고, 독립 리뷰로 누락·버그를 고친 뒤 재발할 문제는 규칙으로 기록 — Claude Code에서는 리뷰를 Codex CLI(기본) 또는 Claude reviewer에 맡기고 서브에이전트가 검증 — `.config`로 리뷰어 지정 (`/rhymework`) |
| [rhymemigrate](skills/rhymemigrate/SKILL.md) | 기존 계획·진척 문서를 작업별 폴더와 로드맵 구조로 전환 (`/rhymemigrate`, 프로젝트마다 한 번) |
| [upload-git](skills/upload-git/SKILL.md) | 작업 트리 수정사항을 검토해 비밀 값·산출물을 거르고, 검증 후 논리 단위로 커밋·푸시 (`/upload-git`) |
| [make-release](skills/make-release/SKILL.md) | 커밋·검증 → 버전 파일 일괄 갱신 → 태그 푸시 → Release 워크플로 대기 → 릴리즈 노트 작성·공개 (`/make-release [버전\|patch\|minor\|major]`) |
| [show-link](skills/show-link/SKILL.md) | 스크린샷·파일을 갤러리로 띄워 localhost·LAN·Tailscale 링크로 공유 (`/show-link`, macOS·Linux, `python3` 필요) |
| [show-dev](skills/show-dev/SKILL.md) | 개발 서버를 0.0.0.0에 바로 띄워 LAN·Tailscale(`*.ts.net`·100.x) 주소로 열기 — 허용 호스트 설정 자동 추가 (`/show-dev`, macOS·Linux) |
| [release-show](skills/release-show/SKILL.md) | make-release로 릴리즈를 공개한 뒤 이어서 show-dev로 개발 서버를 LAN·Tailscale 주소로 열기 (`/release-show [버전] [-- show-dev 인자]`) |
| [task-queue](skills/task-queue/SKILL.md) | 기능·버그 수정 등 할 일을 바로 구현하지 않고 `QUEUE.md`에 적어 두기 — 도움이 되면 관련 파일·원인 후보·참고 자료를 `.queue/<ID>/`에 미리 준비 (`/task-queue <작업>`) |
| [task-run](skills/task-run/SKILL.md) | `QUEUE.md`에 모아 둔 작업을 한 번에 구현·검증하고 끝난 항목과 준비 자료를 지워 큐 비우기 — 실패 항목은 이유와 함께 남김 (`/task-run [ID…]`) |
| [rhymelog](skills/rhymelog/SKILL.md) | rhymework 그룹(G0001…) 전체 이력을 아카이브까지 포함해 상태별로 조회 — `-c` 비트 마스크(시작전·실행중·완료·홀딩·오류, 예: `-c 0001` = 오류만) 또는 `-s e,h` (`/rhymelog [-c 마스크]`) |
| [rhymeoverview](skills/rhymeoverview/SKILL.md) | 현재 rhymework 그룹들의 상태·진척률·READY Task 요약 — 기본은 완료 제외(`11011`), `-c`/`-s`로 조건 조회 (`/rhymeoverview [-c 마스크]`) |

모든 스킬은 직접 호출할 때만 실행된다(Claude Code `/<skill>`, Codex `$<skill>`). `kickoff`는 확인받은 뒤 `rhymeqna`와 `rhymework`로 이어지고, `release-show`·`task-run`·`rhymelog`·`rhymeoverview`·`rhymemigrate`도 다른 스킬의 파일을 읽으므로 함께 설치한다.

## 작업 흐름

```text
/kickoff <작업>
  ├─ 작고 명확함      → 바로 실행
  ├─ 요구사항이 모호함 → rhymeqna 인터뷰 → 진행 방식 다시 판단
  └─ 요구사항이 명확함 → rhymework (필요하면 /goal 문구 제안)
```

문서는 작업별로 `docs/plans/<번호>-<작업>/`(`qna.md`·`plan.md`·`progress.md`·`review.md`)에, 프로젝트 전체 마일스톤은 `docs/ROADMAP.md`에 남긴다. 형식은 [work-documents.md](skills/rhymework/references/work-documents.md)를 참고한다. 기존 프로젝트는 `/rhymemigrate`로 전환할 수 있고, 전환하지 않아도 루트 `PROGRESS.md`와 `progress-archive/`는 계속 조회된다.

## 스킬 설정 (`.config`)

스킬이 지원하는 변수는 `key=value` 형식의 `.config` 파일로 지정한다(`#` 주석). 아래 순서로 읽고 뒤쪽이 키 단위로 덮어쓴다.

1. 스킬 기본값
2. `~/.config/rhyme-skills/<skill>.config` — 전역, 스킬 업데이트에도 유지
3. 전역 스킬 폴더의 `.config` (예: `~/.agents/skills/<skill>/.config`) — `npx skills update` 때 폴더가 다시 만들어져 지워진다
4. 프로젝트 스킬 폴더의 `.config` (`<repo>/.agents/skills/<skill>/.config`, `<repo>/.claude/skills/<skill>/.config`)

현재 지원: `rhymework`의 `reviewer=codex|claude`(기본 `codex`). 예시는 [config.example](skills/rhymework/config.example), 적용 값 확인은 `python3 skills/rhymework/scripts/skill_config.py --explain`.

## 설치

플러그인으로 설치하면 Claude Code에서는 `/rhyme-skills:<skill>` 이름으로도 호출된다. 같은 이름의 스킬이 `~/.claude/skills/`나 프로젝트 `.claude/skills/`에 있으면 그쪽이 `/<skill>`을 차지하므로, 프로젝트 전용 절차(예: 특정 저장소의 릴리즈 방식)는 프로젝트 스킬이나 CLAUDE.md에 두면 된다.

### Claude Code (plugin)

```bash
claude plugin marketplace add lafin716/rhyme-skills
claude plugin install rhyme-skills@rhyme
```

업데이트:

```bash
claude plugin marketplace update rhyme
claude plugin update rhyme-skills@rhyme
```

### 여러 에이전트에 한 번에 (skills CLI)

Claude Code·Codex 등 여러 에이전트를 함께 쓰면 이 방식 하나로 관리하는 것을 권장한다. Claude Code에 플러그인과 skills CLI를 둘 다 설치하면 같은 스킬이 두 번(`/upload-git`, `/rhyme-skills:upload-git`) 잡히므로 한쪽만 쓴다.

```bash
npx skills@latest add lafin716/rhyme-skills -g -s '*' -y -a claude-code codex  # 필요한 에이전트 나열
```

프로젝트 단위로만 설치하려면 `-g`를 뺀다:

```bash
npx skills@latest add lafin716/rhyme-skills -a <agent>  # claude-code, cursor, opencode, codex, windsurf, amp ...; omit -a to choose
```

업데이트:

```bash
npx skills@latest update -g upload-git show-link show-dev make-release release-show rhymework rhymelog rhymeoverview task-queue task-run kickoff rhymeqna rhymemigrate  # 이 저장소 스킬만
npx skills@latest update -g                                               # 전역 스킬 전부
```

## 릴리스 (maintainer)

스킬을 수정하면 `.claude-plugin/plugin.json`의 `version`을 올린 뒤 push한다. 버전이 같으면 `claude plugin update`가 변경을 감지하지 못한다.

- patch (`0.1.0 → 0.1.1`): 문구 수정, 버그 수정
- minor (`0.1.x → 0.2.0`): 스킬 추가, 동작 변경

### 스킬별 버전과 롤백

각 스킬은 `SKILL.md` frontmatter의 `metadata.version`에 자체 버전(SemVer)을 둔다. 스킬을 고치면 그 스킬의 버전도 올리고(규칙은 위와 같다, 동작이 호환되지 않으면 major), 커밋 뒤 `<스킬>-v<버전>` 태그를 단다 (예: `rhymework-v1.1.0`).

```sh
git tag -l 'rhymework-v*'                                   # 스킬 버전 목록
git diff rhymework-v1.0.0 rhymework-v1.1.0 -- skills/rhymework  # 버전 간 차이
git checkout rhymework-v1.0.0 -- skills/rhymework           # 해당 스킬만 이전 버전으로 되돌림 (커밋해서 확정)
```

## License

[MIT](LICENSE)
