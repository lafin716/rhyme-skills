---
name: rhymelog
description: rhymework가 PROGRESS.md와 progress-archive/에 남긴 그룹(G0001…)의 전체 이력을 상태별로 조회한다. 아카이브된 그룹까지 포함해 그룹·Task 상태와 진척률을 보여 준다. "/rhymelog", "rhymework 이력", "지난 그룹 로그", "오류난 그룹만 보여줘", "rhymelog -c 0001" 같은 요청에 사용.
argument-hint: "[-c 마스크 | -s 상태] [-g G0001] [-n N] [--since YYYY-MM-DD] [--json]"
disable-model-invocation: true
metadata:
  version: "1.1.0"
---

# rhymelog — rhymework 그룹 이력 조회

인자: `$ARGUMENTS` (비어 있으면 전체 이력)

이 스킬은 **읽기 전용**이다. PROGRESS.md·아카이브를 고치지 않는다.

## 실행

rhymework 스킬의 helper를 그대로 호출한다. 아래 순서로 처음 존재하는 경로를 쓴다.

1. `<이 스킬 폴더>/../rhymework/scripts/rhyme.py`
2. `~/.agents/skills/rhymework/scripts/rhyme.py`
3. `~/.claude/skills/rhymework/scripts/rhyme.py`

```sh
python3 <rhyme.py> log $ARGUMENTS
```

PROGRESS.md는 현재 폴더·git 루트의 `PROGRESS.md` 또는 `docs/PROGRESS.md`에서 찾는다. 작업 폴더의 `docs/plans/<번호>-<작업>/progress.md`도 함께 읽는다. 다른 위치면 `--progress <경로>`, `--root <프로젝트>`, `--plans <작업 폴더 위치>`를 붙인다. `python3`가 없으면 `python`이나 `py -3`을 쓴다.

## 상태 필터

분류(비트 순서 `p r d h e`):

| 비트 | 분류 | 문자 | Task 상태 |
|---|---|---|---|
| 1 | 시작전 | `p` | TODO |
| 2 | 실행중 | `r` | IN_PROGRESS, REVIEW |
| 3 | 완료 | `d` | DONE |
| 4 | 홀딩 | `h` | BLOCKED |
| 5 | 오류 | `e` | FAILED |

- `-c <마스크>`: 1~5자리 0/1. 짧으면 왼쪽을 0으로 채운다. `-c 0001`·`-c 1` = 오류만, `-c 0011` = 홀딩+오류, `-c 11000` = 시작전+실행중.
- `-s <목록>`: 문자·한글·영문 상태 이름. 예: `-s e,h`, `-s 오류,홀딩`, `-s failed`.
- `-c`와 `-s`는 함께 쓸 수 없다. 둘 다 없으면 모든 상태.
- 필터는 그룹 상태에 적용된다. 그룹 상태: Task 없음 → 시작전, 모두 DONE → 완료, FAILED 하나라도 → 오류, BLOCKED → 홀딩, 진행 흔적 → 실행중.
- 기타: `-g G0003`(한 그룹 상세), `-n 10`(최근 N개), `--since 2026-11-01`, `--json`.

## 보고

출력 표를 사용자 언어로 그대로 전달하고, 오류·홀딩 그룹이 있으면 그 그룹 ID와 원인 Task를 짧게 짚는다. 종료 코드 2는 인자 오류, 1은 PROGRESS.md 구조 오류(알 수 없는 Epic, 순환 의존, 증거 없는 DONE/FAILED 등)다. 저장된 진척률·상태 캐시가 Task 기준 계산과 다른 것은 오류가 아니다: 값은 Task 기준으로 표시되고 stderr에 "참고: … `rhyme.py sync`로 갱신" 안내가 나온다. 이 경우 그 사실을 한 줄로 전하고 `rhyme.py sync` 실행을 제안만 한다. legacy 형식이라는 오류면 `rhyme.py migrate`를 안내만 하고 직접 실행하지 않는다.
