#!/usr/bin/env python3
"""Rhymework group lifecycle, log and overview tool.

Subcommands:
  check       validate PROGRESS.md and the archive
  next-id     print the next free group ID (G0001, G0002, ...)
  new-work    create docs/plans/<NNN>-<name>/progress.md holding one group
  new-group   append a new group section and Groups row to a root PROGRESS.md
  sync        rewrite cached values in PROGRESS.md, the archive and work folders
  archive     move DONE groups to progress-archive/<Group>.md
  migrate     wrap a legacy single-list PROGRESS.md into one group
  log         task log over archived, active and work-folder groups (rhymelog)
  overview    per-group status and progress (rhymeoverview)

Status filters (log/overview):
  -c MASK     up to 5 bits in order 시작전 실행중 완료 홀딩 오류 (p r d h e);
              shorter masks are left-padded, so ``-c 0001`` == ``-c 1`` == 오류.
  -s LIST     comma list of p,r,d,h,e / 시작전,실행중,완료,홀딩,오류 /
              pending,running,done,hold,error / TODO,IN_PROGRESS,... .
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from progress import (  # noqa: E402
    CATEGORIES,
    CATEGORY_LABELS,
    CATEGORY_OF_STATUS,
    GROUP_COLUMNS,
    GroupSection,
    ProgressError,
    _fence_marker,
    _split_table_line,
    group_number,
    has_groups_table,
    parse_group_section,
    parse_text,
    refresh_caches,
    split_groups,
)

SKILL_DIR = Path(__file__).resolve().parents[1]
ARCHIVE_DIR_NAME = "progress-archive"
ARCHIVE_FILE = re.compile(r"^(G\d{4,})\.md$")
WORK_FOLDER = re.compile(r"^(\d{3,})-\S+$")
WORK_FILE_NAME = "progress.md"
DEFAULT_PLANS = "docs/plans"
ROADMAP_ROW = re.compile(r"(?m)^\|\s*(\d{3,})\s")
STATUS_LABELS = {
    "TODO": "시작전",
    "IN_PROGRESS": "실행중",
    "REVIEW": "실행중",
    "DONE": "완료",
    "BLOCKED": "홀딩",
    "FAILED": "오류",
}
LETTERS = {"p": "pending", "r": "running", "d": "done", "h": "hold", "e": "error"}
WORDS = {
    **{label: key for key, label in CATEGORY_LABELS.items()},
    **{key: key for key in CATEGORIES},
    **{status.lower(): category for status, category in CATEGORY_OF_STATUS.items()},
    "시작 전": "pending",
    "진행중": "running",
    "보류": "hold",
    "에러": "error",
    "실패": "error",
}
OVERVIEW_DEFAULT_MASK = "11011"


class UsageError(ValueError):
    pass


# ---------------------------------------------------------------- filters


def parse_mask(mask: str) -> set[str]:
    if not re.fullmatch(r"[01]{1,5}", mask or ""):
        raise UsageError(f"-c expects 1-5 digits of 0/1 (p r d h e), got {mask!r}")
    bits = mask.zfill(5)
    selected = {category for category, bit in zip(CATEGORIES, bits) if bit == "1"}
    if not selected:
        raise UsageError("-c mask selects nothing; use at least one 1")
    return selected


def parse_status_list(value: str) -> set[str]:
    selected: set[str] = set()
    for raw in re.split(r"[,\s]+", value or ""):
        token = raw.strip()
        if not token:
            continue
        key = token.lower()
        if key in WORDS:
            selected.add(WORDS[key])
        elif token in WORDS:
            selected.add(WORDS[token])
        elif all(char in LETTERS for char in key):
            selected.update(LETTERS[char] for char in key)
        else:
            raise UsageError(f"unknown status {token!r}; use p,r,d,h,e or 시작전/실행중/완료/홀딩/오류")
    if not selected:
        raise UsageError("-s selects nothing")
    return selected


def resolve_filter(args: argparse.Namespace, default_mask: str | None = None) -> set[str] | None:
    if args.mask is not None and args.status is not None:
        raise UsageError("-c and -s cannot be combined")
    if args.mask is not None:
        return parse_mask(args.mask)
    if args.status is not None:
        return parse_status_list(args.status)
    return parse_mask(default_mask) if default_mask else None


def describe_filter(selected: set[str] | None) -> str:
    if selected is None:
        return "전체"
    return ", ".join(CATEGORY_LABELS[c] for c in CATEGORIES if c in selected)


# ---------------------------------------------------------------- locating


def find_progress(args: argparse.Namespace, must_exist: bool = True) -> Path:
    if getattr(args, "progress", None):
        path = Path(args.progress).expanduser()
        if must_exist and not path.is_file():
            raise UsageError(f"PROGRESS file not found: {path}")
        return path
    roots: list[Path] = []
    if getattr(args, "root", None):
        roots.append(Path(args.root).expanduser())
    else:
        roots.append(Path.cwd())
        git_root = _git_root(Path.cwd())
        if git_root and git_root not in roots:
            roots.append(git_root)
    for root in roots:
        for candidate in (root / "PROGRESS.md", root / "docs" / "PROGRESS.md"):
            if candidate.is_file():
                return candidate
    if must_exist:
        searched = ", ".join(str(r) for r in roots)
        raise UsageError(f"PROGRESS.md not found under {searched} (checked ./ and docs/)")
    return roots[0] / "PROGRESS.md"


def _git_root(cwd: Path) -> Path | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    return Path(out.stdout.strip()) if out.returncode == 0 and out.stdout.strip() else None


def archive_dir(progress_path: Path) -> Path:
    return progress_path.parent / ARCHIVE_DIR_NAME


def plans_dir(args: argparse.Namespace, progress_path: Path) -> Path:
    """Folder holding the work folders, next to (or under docs/ of) the project root."""
    if getattr(args, "root", None):
        root = Path(args.root).expanduser()
    else:
        parent = progress_path.parent
        root = parent.parent if parent.name == "docs" else parent
        if not getattr(args, "progress", None) and not progress_path.is_file():
            root = _git_root(Path.cwd()) or root
    return root / (getattr(args, "plans", None) or DEFAULT_PLANS)


def work_files(plans: Path) -> list[Path]:
    if not plans.is_dir():
        return []
    return [
        folder / WORK_FILE_NAME
        for folder in sorted(plans.iterdir())
        if WORK_FOLDER.match(folder.name) and (folder / WORK_FILE_NAME).is_file()
    ]


def locate(args: argparse.Namespace) -> tuple[Path, Path]:
    """Return (PROGRESS.md path, plans dir). PROGRESS.md may be absent if work folders exist."""
    path = find_progress(args, must_exist=False)
    plans = plans_dir(args, path)
    if not path.is_file() and not work_files(plans) and not archive_dir(path).is_dir():
        find_progress(args)  # raises the usual "not found" error
    return path, plans


# ---------------------------------------------------------------- loading


def load_archive(directory: Path, warn=None) -> list[dict]:
    groups: list[dict] = []
    if not directory.is_dir():
        return groups
    for path in sorted(directory.iterdir()):
        match = ARCHIVE_FILE.match(path.name)
        if not match:
            continue
        try:
            _, sections = split_groups(path.read_text(encoding="utf-8"))
            if len(sections) != 1:
                raise ProgressError(f"expected exactly one group section, found {len(sections)}")
            if sections[0].group_id != match.group(1):
                raise ProgressError(
                    f"file name {path.name} does not match heading {sections[0].group_id}"
                )
            group = parse_group_section(sections[0])
        except (ProgressError, OSError) as exc:
            if warn:
                warn(f"{path}: {exc}")
            continue
        group["location"] = "archive"
        group["path"] = str(path)
        group["stale"] = [f"{path.name}: {item}" for item in group["stale"]]
        groups.append(group)
    return groups


def load_works(plans: Path, warn=None) -> list[dict]:
    groups: list[dict] = []
    for path in work_files(plans):
        label = f"{path.parent.name}/{path.name}"
        try:
            _, sections = split_groups(path.read_text(encoding="utf-8"))
            if len(sections) != 1:
                raise ProgressError(f"expected exactly one group section, found {len(sections)}")
            group = parse_group_section(sections[0])
        except (ProgressError, OSError) as exc:
            if warn:
                warn(f"{path}: {exc}")
            continue
        group["location"] = "work"
        group["path"] = str(path)
        group["stale"] = [f"{label}: {item}" for item in group["stale"]]
        groups.append(group)
    return groups


def load_active(progress_path: Path) -> tuple[dict, list[dict]]:
    if not progress_path.is_file():
        return {"format": "none", "stale": [], "groups": [], "archivable": []}, []
    result = parse_text(progress_path.read_text(encoding="utf-8"))
    if result["format"] == "legacy":
        group = {
            "group": "LEGACY",
            "title": "(legacy PROGRESS.md — run `rhyme.py migrate`)",
            "request": "",
            "started": "",
            "completed": "",
            "progress": result["overall_progress"],
            "status": result["status"],
            "tasks": result["tasks"],
            "epics": result["epics"],
            "ready_tasks": result["ready_tasks"],
            "stale": result["stale"],
        }
        groups = [group]
    else:
        groups = result["groups"]
    for group in groups:
        group["location"] = "active"
        group["path"] = str(progress_path)
    return result, groups


def all_groups(progress_path: Path, warn=None, plans: Path | None = None) -> list[dict]:
    _, active = load_active(progress_path)
    archived = load_archive(archive_dir(progress_path), warn)
    works = load_works(plans, warn) if plans else []
    dupes = duplicate_ids(active + archived + works)
    if dupes and warn:
        warn(f"group IDs used more than once: {dupes}")
    return sorted(archived + active + works, key=_group_sort_key)


def duplicate_ids(groups: list[dict]) -> list[str]:
    ids = [group["group"] for group in groups]
    return sorted({group_id for group_id in ids if ids.count(group_id) > 1})


def _group_sort_key(group: dict) -> tuple[int, int, str]:
    group_id = group["group"]
    if re.fullmatch(r"G\d+", group_id):
        return (0, group_number(group_id), group["location"])
    return (1, 0, group_id)


def used_group_numbers(progress_path: Path, plans: Path | None = None) -> list[int]:
    numbers: list[int] = []
    if progress_path.is_file():
        _, sections = split_groups(progress_path.read_text(encoding="utf-8"))
        numbers += [group_number(s.group_id) for s in sections]
    directory = archive_dir(progress_path)
    if directory.is_dir():
        for path in directory.iterdir():
            match = ARCHIVE_FILE.match(path.name)
            if match:
                numbers.append(group_number(match.group(1)))
    for path in work_files(plans) if plans else []:
        _, sections = split_groups(path.read_text(encoding="utf-8"))
        numbers += [group_number(s.group_id) for s in sections]
    return numbers


def next_number(progress_path: Path, plans: Path | None = None) -> int:
    """Next free number, also skipping numbers reserved by work folders and the roadmap."""
    numbers = [0] + used_group_numbers(progress_path, plans)
    if plans and plans.is_dir():
        for folder in plans.iterdir():
            match = WORK_FOLDER.match(folder.name)
            if match and folder.is_dir():
                numbers.append(int(match.group(1)))
    roadmap = plans.parent / "ROADMAP.md" if plans else None
    if roadmap and roadmap.is_file():
        numbers += [int(n) for n in ROADMAP_ROW.findall(roadmap.read_text(encoding="utf-8"))]
    return max(numbers) + 1


def next_group_id(progress_path: Path, plans: Path | None = None) -> str:
    return f"G{next_number(progress_path, plans):04d}"


# ---------------------------------------------------------------- rendering


def fmt_percent(value: float) -> str:
    return f"{value:g}%"


def cell(value: str) -> str:
    return (value or "").replace("|", "/").replace("\n", " ").strip()


def render_groups_table(groups: list[dict]) -> list[str]:
    lines = [
        "| " + " | ".join(GROUP_COLUMNS) + " |",
        "|---|---|---|---|---:|",
    ]
    for group in groups:
        lines.append(
            "| "
            + " | ".join(
                [
                    group["group"],
                    cell(group["title"]),
                    group["started"],
                    group["status"],
                    fmt_percent(group["progress"]),
                ]
            )
            + " |"
        )
    return lines


def replace_groups_table(preamble: str, table_lines: list[str]) -> str:
    lines = preamble.splitlines(keepends=True)
    fence: str | None = None
    for index, line in enumerate(lines):
        marker = _fence_marker(line)
        if marker:
            fence = marker if fence is None else (None if marker == fence else fence)
            continue
        if fence is not None or not line.strip().startswith("|"):
            continue
        try:
            headers = _split_table_line(line)
        except ProgressError:
            continue
        if not all(column in headers for column in GROUP_COLUMNS):
            continue
        end = index + 1
        while end < len(lines) and lines[end].strip().startswith("|"):
            end += 1
        new = [l + "\n" for l in table_lines]
        return "".join(lines[:index] + new + lines[end:])
    raise ProgressError("missing Groups table")


def refresh_section(section: GroupSection) -> GroupSection:
    """Rewrite a section's cached Progress/Status cells from its task rows."""
    return GroupSection(section.group_id, section.title, refresh_caches(section.text, "Progress"))


def rebuild(preamble: str, sections: list[GroupSection]) -> str:
    sections = [refresh_section(section) for section in sections]
    groups = [parse_group_section(section) for section in sections]
    text = replace_groups_table(preamble, render_groups_table(groups))
    for section in sections:
        if text and not text.endswith("\n\n"):
            text = text.rstrip("\n") + "\n\n"
        text += section.text
    if not text.endswith("\n"):
        text += "\n"
    return text


def collect_stale(result: dict | None, groups: list[dict]) -> list[str]:
    """Cached values that disagree with the task-derived ones (warnings only)."""
    items: list[str] = list(result["stale"]) if result else []
    for group in groups:
        if group.get("location") in ("archive", "work") or result is None:
            items.extend(group.get("stale", []))
    return list(dict.fromkeys(items))


def print_stale_notice(stale: list[str]) -> None:
    if not stale:
        return
    print(
        f"참고: 저장된 진척률·상태 값 {len(stale)}건이 태스크 기준 계산과 달라 태스크 기준으로 "
        "표시했습니다 (`rhyme.py sync`로 갱신).",
        file=sys.stderr,
    )
    for item in stale:
        print(f"  - {item}", file=sys.stderr)


def set_last_updated(text: str, today: str) -> str:
    return re.sub(r"(?m)^(Last Updated:).*$", rf"\g<1> {today}", text, count=1)


# ---------------------------------------------------------------- commands


def cmd_check(args) -> int:
    path, plans = locate(args)
    warnings: list[str] = []
    result, active = load_active(path)
    archived = load_archive(archive_dir(path), warnings.append)
    works = load_works(plans, warnings.append)
    stale = collect_stale(result, archived + works)
    out = {
        "progress_file": str(path) if path.is_file() else None,
        "format": result["format"],
        "works": [
            {k: g[k] for k in ("group", "title", "status", "progress", "ready_tasks", "path")}
            for g in works
        ],
        "archive_dir": str(archive_dir(path)),
        "archived_groups": [g["group"] for g in archived],
        "archive_errors": warnings,
        "stale": stale,
    }
    if stale:
        out["stale_hint"] = (
            "cached Progress/Status values differ from the task rows; "
            "run `rhyme.py sync` to rewrite them"
        )
    if result["format"] == "grouped":
        out["groups"] = [
            {k: g[k] for k in ("group", "title", "status", "progress", "ready_tasks")}
            for g in result["groups"]
        ]
        out["archivable"] = result["archivable"]
    elif result["format"] == "legacy":
        out["hint"] = "legacy layout; run `rhyme.py migrate` to convert into a group"
    clash = duplicate_ids(active + archived + works)
    if clash:
        warnings.append(f"group IDs used more than once: {clash}")
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 1 if warnings or stale else 0


def cmd_next_id(args) -> int:
    path = find_progress(args, must_exist=False)
    print(next_group_id(path, plans_dir(args, path)))
    return 0


def cmd_new_work(args) -> int:
    """Create progress.md for one work folder, reusing the folder rhymeqna made if given."""
    path = find_progress(args, must_exist=False)
    plans = plans_dir(args, path)
    today = args.date or dt.date.today().isoformat()
    if args.folder:
        folder_name = args.folder
        if not WORK_FOLDER.match(folder_name) or re.search(r"[\\/|]", folder_name):
            raise UsageError(f"--folder must look like 001-name, got {folder_name!r}")
    else:
        if not re.fullmatch(r"[^\s\\/|]+", args.name):
            raise UsageError(f"--name must not contain spaces or separators, got {args.name!r}")
        folder_name = f"{next_number(path, plans):03d}-{args.name}"
    target = plans / folder_name / WORK_FILE_NAME
    if target.exists():
        raise UsageError(f"already exists: {target}; continue that work instead")
    number = int(WORK_FOLDER.match(folder_name).group(1))
    if number < 1 or number in used_group_numbers(path, plans):
        number = next_number(path, plans)  # folder number already names another group
    group_id = f"G{number:04d}"
    body = render_new_section(group_id, args.title, args.request, today)
    parse_group_section(split_groups(body)[1][0])
    if args.dry_run:
        print(f"--- would create: {target}")
        sys.stdout.write(body)
        return 0
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(body, encoding="utf-8")
    print(f"{group_id} {target}")
    return 0


def render_new_section(group_id: str, title: str, request: str | None, today: str) -> str:
    body = (SKILL_DIR / "templates" / "PROGRESS_GROUP.md").read_text(encoding="utf-8")
    return (
        body.replace("{{group}}", group_id)
        .replace("{{title}}", cell(title))
        .replace("{{request}}", cell(request or title))
        .replace("{{date}}", today)
        .lstrip("\n")
    )


def cmd_new_group(args) -> int:
    path = find_progress(args, must_exist=False)
    today = args.date or dt.date.today().isoformat()
    if path.is_file():
        text = path.read_text(encoding="utf-8")
    else:
        text = (SKILL_DIR / "templates" / "PROGRESS.md").read_text(encoding="utf-8")
        text = text.replace("{{timestamp}}", today)
    preamble, sections = split_groups(text)
    if not sections and not has_groups_table(preamble):
        raise UsageError("PROGRESS.md uses the legacy layout; run `rhyme.py migrate` first")
    parse_text(text)  # refuse to touch an invalid file
    group_id = next_group_id(path, plans_dir(args, path))
    body = render_new_section(group_id, args.title, args.request, today)
    _, new_sections = split_groups(body)
    new_text = set_last_updated(rebuild(preamble, sections + new_sections), today)
    parse_text(new_text)
    if args.dry_run:
        sys.stdout.write(new_text)
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(new_text, encoding="utf-8")
    print(group_id)
    return 0


def cmd_sync(args) -> int:
    """Rewrite cached Progress/Status values and the Groups table from the task rows."""
    path, plans = locate(args)
    changes: dict[Path, str] = {}
    if path.is_file():
        text = path.read_text(encoding="utf-8")
        preamble, sections = split_groups(text)
        if not sections and not has_groups_table(preamble):
            new_text = refresh_caches(text, "Overall Progress")  # legacy layout
        else:
            new_text = rebuild(preamble, sections)
        parse_text(new_text, strict=True)
        if new_text != text:
            changes[path] = new_text
    failed = False
    for work_path in work_files(plans):
        try:
            old = work_path.read_text(encoding="utf-8")
            refreshed = refresh_work(old, dt.date.today().isoformat())
        except (ProgressError, OSError) as exc:
            print(f"error: {work_path}: {exc}", file=sys.stderr)
            failed = True
            continue
        if refreshed != old:
            changes[work_path] = refreshed
    directory = archive_dir(path)
    if directory.is_dir():
        for archive_path in sorted(directory.iterdir()):
            if not ARCHIVE_FILE.match(archive_path.name):
                continue
            try:
                old = archive_path.read_text(encoding="utf-8")
                _, parsed = split_groups(old)
                if len(parsed) != 1:
                    continue
                prefix = old[: len(old) - len(parsed[0].text)]
                refreshed = prefix + refresh_section(parsed[0]).text
                parse_group_section(split_groups(refreshed)[1][0], strict=True)
            except (ProgressError, OSError) as exc:
                print(f"warning: {archive_path}: {exc}", file=sys.stderr)
                continue
            if refreshed != old:
                changes[archive_path] = refreshed

    if not changes:
        if not failed:
            print("cached values already up to date")
        return 1 if failed else 0
    if args.dry_run:
        for target, content in changes.items():
            print(f"--- would update: {target}")
            sys.stdout.write(content)
        return 1 if failed else 0
    for target, content in changes.items():
        target.write_text(content, encoding="utf-8")
        print(f"updated: {target}")
    return 1 if failed else 0


def refresh_work(text: str, today: str) -> str:
    """Refresh cached values and keep the Completed line in step with the derived status."""
    preamble, sections = split_groups(text)
    if len(sections) != 1:
        raise ProgressError(f"expected exactly one group section, found {len(sections)}")
    body = refresh_section(sections[0]).text
    if parse_group_section(split_groups(body)[1][0])["status"] == "DONE":
        if not re.search(r"(?m)^\s*Completed\s*:", body):
            body = _with_completed(body, today)
    else:
        body = re.sub(r"(?m)^[ \t]*Completed[ \t]*:.*\n", "", body, count=1)
    parse_group_section(split_groups(body)[1][0], strict=True)
    return preamble + body


def cmd_archive(args) -> int:
    path = find_progress(args)
    text = path.read_text(encoding="utf-8")
    result = parse_text(text)
    if result["format"] != "grouped":
        raise UsageError("PROGRESS.md uses the legacy layout; run `rhyme.py migrate` first")
    preamble, sections = split_groups(text)
    status = {g["group"]: g["status"] for g in result["groups"]}
    if args.group:
        unknown = [g for g in args.group if g not in status]
        if unknown:
            raise UsageError(f"unknown active group(s): {unknown}")
        not_done = [g for g in args.group if status[g] != "DONE"]
        if not_done:
            raise UsageError(f"group(s) not DONE, refusing to archive: {not_done}")
        targets = list(args.group)
    else:
        targets = result["archivable"]
    if not targets:
        print("archivable groups: none")
        return 0

    today = args.date or dt.date.today().isoformat()
    directory = archive_dir(path)
    existing = [g for g in targets if (directory / f"{g}.md").exists()]
    if existing:
        raise UsageError(f"archive file already exists for {existing}; resolve manually")

    outputs: dict[Path, str] = {}
    keep: list[GroupSection] = []
    for section in sections:
        if section.group_id in targets:
            archived = _with_completed(refresh_section(section).text, today)
            _, parsed = split_groups(archived)
            parse_group_section(parsed[0])
            outputs[directory / f"{section.group_id}.md"] = archived
        else:
            keep.append(section)
    new_text = set_last_updated(rebuild(preamble, keep), today)
    parse_text(new_text)

    for target, content in outputs.items():
        print(f"{'would archive' if args.dry_run else 'archived'}: {target}")
    if args.dry_run:
        return 0
    directory.mkdir(parents=True, exist_ok=True)
    for target, content in outputs.items():
        target.write_text(content, encoding="utf-8")
    path.write_text(new_text, encoding="utf-8")
    return 0


def _with_completed(section_text: str, today: str) -> str:
    text = section_text.rstrip() + "\n"
    if re.search(r"(?m)^\s*Completed\s*:", text):
        return text
    new, count = re.subn(r"(?m)^(\s*Started\s*:.*)$", rf"\g<1>\nCompleted: {today}", text, count=1)
    if not count:
        raise ProgressError("group section has no Started line")
    return new


def cmd_migrate(args) -> int:
    path = find_progress(args)
    text = path.read_text(encoding="utf-8")
    result = parse_text(text)
    if result["format"] != "legacy":
        raise UsageError("PROGRESS.md is already grouped")
    today = args.date or dt.date.today().isoformat()
    started = args.started or _last_updated_date(text) or today
    group_id = args.group or next_group_id(path)

    head, body = _split_first_h2(text)
    head = re.sub(r"(?im)^\s*Overall Progress\s*:.*\n?", "", head).rstrip() + "\n"
    progress = re.search(r"(?im)^\s*Overall Progress\s*:\s*(.*?)\s*$", text).group(1)
    body = _demote_headings(body)
    section = (
        f"## {group_id} · {cell(args.title)}\n\n"
        f"Request: {cell(args.request or args.title)}\n"
        f"Started: {started}\n"
        f"Progress: {progress}\n\n" + body.lstrip("\n")
    )
    template = (SKILL_DIR / "templates" / "PROGRESS.md").read_text(encoding="utf-8")
    groups_part = template[template.index("## Groups"):]
    preamble = head.rstrip() + "\n\n" + groups_part
    _, sections = split_groups(section)
    new_text = rebuild(preamble, sections)
    parse_text(new_text)
    if args.dry_run:
        sys.stdout.write(new_text)
        return 0
    backup = path.with_name(path.name + ".legacy.bak")
    if not backup.exists():
        backup.write_text(text, encoding="utf-8")
    path.write_text(new_text, encoding="utf-8")
    print(f"migrated to {group_id}; backup: {backup}")
    return 0


def _last_updated_date(text: str) -> str:
    match = re.search(r"(?im)^Last Updated:\s*(\d{4}-\d{2}-\d{2})", text)
    return match.group(1) if match else ""


def _split_first_h2(text: str) -> tuple[str, str]:
    fence: str | None = None
    offset = 0
    for line in text.splitlines(keepends=True):
        marker = _fence_marker(line)
        if marker:
            fence = marker if fence is None else (None if marker == fence else fence)
        elif fence is None and re.match(r"^##\s", line):
            return text[:offset], text[offset:]
        offset += len(line)
    return text, ""


def _demote_headings(text: str) -> str:
    out: list[str] = []
    fence: str | None = None
    for line in text.splitlines(keepends=True):
        marker = _fence_marker(line)
        if marker:
            fence = marker if fence is None else (None if marker == fence else fence)
        elif fence is None and re.match(r"^#{2,5}\s", line):
            line = "#" + line
        out.append(line)
    return "".join(out)


def cmd_log(args) -> int:
    path, plans = locate(args)
    selected = resolve_filter(args)
    warnings: list[str] = []
    groups = all_groups(path, warnings.append, plans)
    if args.group:
        wanted = {g.upper() for g in args.group}
        groups = [g for g in groups if g["group"] in wanted]
    if args.since:
        groups = [g for g in groups if g["started"] and g["started"] >= args.since]
    rows = []
    for group in groups:
        tasks = [t for t in group["tasks"] if selected is None or t["category"] in selected]
        if selected is not None and not tasks:
            continue
        rows.append({**_group_brief(group), "tasks": tasks})
    if args.limit:
        rows = rows[-args.limit:]
    stale = collect_stale(None, groups)
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    print_stale_notice(stale)
    if args.json:
        payload = {"filter": describe_filter(selected), "groups": rows, "stale": stale}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    task_total = sum(len(r["tasks"]) for r in rows)
    print(f"# Rhymework Log\n\n필터: {describe_filter(selected)} · 그룹 {len(rows)}개 · 태스크 {task_total}개\n")
    if not rows:
        print("조건에 맞는 태스크가 없습니다.")
        return 0
    for row in rows:
        period = row["started"] + (f" → {row['completed']}" if row["completed"] else "")
        where = location_label(row)
        print(f"## {row['group']} · {row['title']}\n")
        print(
            f"{STATUS_LABELS[row['status']]} ({row['status']}) · {fmt_percent(row['progress'])}"
            f" · {period} · {where}\n"
        )
        if not row["tasks"]:
            print("(태스크 없음)\n")
            continue
        print("| ID | Epic | Task | Owner | 상태 | Validation |")
        print("|---|---|---|---|---|---|")
        for task in row["tasks"]:
            label = f"{STATUS_LABELS[task['status']]} ({task['status']})"
            print(
                f"| {task['id']} | {task['epic']} | {task['task']} | {task['owner']} | {label} | "
                f"{task['validation']} |"
            )
        print()
    return 0


def cmd_overview(args) -> int:
    path, plans = locate(args)
    selected = resolve_filter(args, OVERVIEW_DEFAULT_MASK)
    warnings: list[str] = []
    include_archive = "done" in selected
    result, groups = load_active(path)
    if include_archive:
        groups = all_groups(path, warnings.append, plans)
    else:
        groups = sorted(groups + load_works(plans, warnings.append), key=_group_sort_key)
    stale = collect_stale(result, groups)
    rows = []
    for group in groups:
        if CATEGORY_OF_STATUS[group["status"]] not in selected:
            continue
        counts = {c: 0 for c in CATEGORIES}
        for task in group["tasks"]:
            counts[task["category"]] += 1
        rows.append(
            {
                **_group_brief(group),
                "task_count": len(group["tasks"]),
                "counts": counts,
                "ready_tasks": group.get("ready_tasks", []),
                "archivable": group["location"] == "active" and group["status"] == "DONE",
            }
        )
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    print_stale_notice(stale)
    if args.json:
        payload = {"filter": describe_filter(selected), "groups": rows, "stale": stale}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    print(f"# Rhymework Overview\n\n필터: {describe_filter(selected)} · 그룹 {len(rows)}개\n")
    if not rows:
        print("조건에 맞는 그룹이 없습니다.")
        return 0
    header = ["Group", "Title", "상태", "진척률"] + [CATEGORY_LABELS[c] for c in CATEGORIES]
    header += ["Started", "Completed", "Ready", "위치"]
    print("| " + " | ".join(header) + " |")
    print("|" + "|".join(["---"] * 2 + ["---", "---:"] + ["---:"] * 5 + ["---"] * 4) + "|")
    for row in rows:
        where = location_label(row)
        if row["archivable"]:
            where = "활성 (아카이브 대기)"
        cells = [
            row["group"],
            cell(row["title"]),
            f"{STATUS_LABELS[row['status']]} ({row['status']})",
            fmt_percent(row["progress"]),
            *[str(row["counts"][c]) for c in CATEGORIES],
            row["started"] or "-",
            row["completed"] or "-",
            ", ".join(row["ready_tasks"]) or "-",
            where,
        ]
        print("| " + " | ".join(cells) + " |")
    if any(r["archivable"] for r in rows):
        print("\n아카이브 대기 그룹은 `rhyme.py archive`로 progress-archive/에 옮길 수 있습니다.")
    return 0


def location_label(row: dict) -> str:
    if row["location"] == "work":
        return f"작업 폴더 {Path(row['path']).parent.name}"
    return "아카이브" if row["location"] == "archive" else "활성"


def _group_brief(group: dict) -> dict:
    return {
        "group": group["group"],
        "title": group["title"],
        "status": group["status"],
        "progress": group["progress"],
        "started": group.get("started", ""),
        "completed": group.get("completed", ""),
        "location": group["location"],
        "path": group["path"],
    }


# ---------------------------------------------------------------- CLI


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--progress", help="PROGRESS.md path (default: auto-detect)")
    common.add_argument("--root", help="project root to search for PROGRESS.md")
    common.add_argument("--plans", help=f"work folders under the project root (default: {DEFAULT_PLANS})")
    filters = argparse.ArgumentParser(add_help=False)
    filters.add_argument("-c", dest="mask", help="status mask p r d h e, e.g. 0001 = 오류")
    filters.add_argument("-s", dest="status", help="status list, e.g. e,h or 오류,홀딩")
    filters.add_argument("--json", action="store_true")

    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", parents=[common]).set_defaults(func=cmd_check)
    sub.add_parser("next-id", parents=[common]).set_defaults(func=cmd_next_id)

    p = sub.add_parser("new-work", parents=[common])
    target = p.add_mutually_exclusive_group(required=True)
    target.add_argument("--name", help="short work name; the next number is prefixed")
    target.add_argument("--folder", help="existing or exact folder name, e.g. 001-booking")
    p.add_argument("--title", required=True)
    p.add_argument("--request")
    p.add_argument("--date")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_new_work)

    p = sub.add_parser("new-group", parents=[common])
    p.add_argument("--title", required=True)
    p.add_argument("--request")
    p.add_argument("--date")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_new_group)

    p = sub.add_parser("sync", parents=[common])
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_sync)

    p = sub.add_parser("archive", parents=[common])
    p.add_argument("-g", "--group", action="append", help="archive only this DONE group")
    p.add_argument("--date")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_archive)

    p = sub.add_parser("migrate", parents=[common])
    p.add_argument("--title", default="Legacy tasks")
    p.add_argument("--request")
    p.add_argument("--group")
    p.add_argument("--started")
    p.add_argument("--date")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_migrate)

    p = sub.add_parser("log", parents=[common, filters])
    p.add_argument("-g", "--group", action="append")
    p.add_argument("-n", dest="limit", type=int, help="last N groups")
    p.add_argument("--since", help="groups started on/after YYYY-MM-DD")
    p.set_defaults(func=cmd_log)

    p = sub.add_parser("overview", parents=[common, filters])
    p.set_defaults(func=cmd_overview)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except UsageError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except ProgressError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
