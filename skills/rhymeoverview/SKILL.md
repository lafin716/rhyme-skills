---
name: rhymeoverview
description: rhymework가 PROGRESS.md에서 관리 중인 현재 그룹(G0001…)들의 상태·진척률·READY Task 현황을 요약한다. 상태 조건(시작전·실행중·완료·홀딩·오류)으로 거를 수 있다. "/rhymeoverview", "rhymework 현황", "진행 중인 그룹 진척률", "완료된 그룹만 보여줘" 같은 요청에 사용.
argument-hint: "[-c 마스크 | -s 상태] [--json]"
disable-model-invocation: true
metadata:
  version: "1.1.0"
---

# rhymeoverview — rhymework 그룹 현황

인자: `$ARGUMENTS` (비어 있으면 기본 필터 `11011` = 완료 제외)

이 스킬은 **읽기 전용**이다. PROGRESS.md·아카이브를 고치지 않는다.

## 실행

rhymework 스킬의 helper를 그대로 호출한다. 아래 순서로 처음 존재하는 경로를 쓴다.

1. `<이 스킬 폴더>/../rhymework/scripts/rhyme.py`
2. `~/.agents/skills/rhymework/scripts/rhyme.py`
3. `~/.claude/skills/rhymework/scripts/rhyme.py`

```sh
python3 <rhyme.py> overview $ARGUMENTS
```

PROGRESS.md는 현재 폴더·git 루트의 `PROGRESS.md` 또는 `docs/PROGRESS.md`에서 찾는다. 작업 폴더의 `docs/plans/<번호>-<작업>/progress.md`도 함께 읽는다. 다른 위치면 `--progress <경로>`, `--root <프로젝트>`, `--plans <작업 폴더 위치>`를 붙인다. `python3`가 없으면 `python`이나 `py -3`을 쓴다.

## 상태 필터

비트 순서 `p r d h e` = 시작전(TODO) · 실행중(IN_PROGRESS/REVIEW) · 완료(DONE) · 홀딩(BLOCKED) · 오류(FAILED).

- `-c <마스크>`: 1~5자리, 짧으면 왼쪽을 0으로 채운다. 기본 `11011`(완료 제외). `-c 00100` = 완료만(아카이브 그룹 포함, 아직 옮기지 않은 그룹은 "아카이브 대기"), `-c 0001` = 오류만, `-c 11111` = 전부.
- `-s <목록>`: `-s r,h`, `-s 실행중,홀딩`, `-s blocked`.
- `-c`와 `-s`는 함께 쓸 수 없다. 완료를 고르지 않으면 아카이브 그룹은 보이지 않는다.
- `--json`: 기계가 읽을 형식.

## 보고

출력(그룹별 상태·진척률·Task 분류별 개수·READY Task)을 사용자 언어로 전달한다. 아카이브 대기 그룹이 있으면 `rhyme.py archive -g <Group>` 실행을 제안만 한다. 종료 코드 2는 인자 오류, 1은 PROGRESS.md 구조 오류(알 수 없는 Epic, 순환 의존, 증거 없는 DONE/FAILED 등)다. 저장된 진척률·상태 캐시가 Task 기준 계산과 다른 것은 오류가 아니다: 값은 Task 기준으로 표시되고 stderr에 "참고: … `rhyme.py sync`로 갱신" 안내가 나온다. 이 경우 그 사실을 한 줄로 전하고 `rhyme.py sync` 실행을 제안만 한다.
