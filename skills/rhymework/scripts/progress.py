#!/usr/bin/env python3
"""Read and validate Rhymework PROGRESS.md files.

Two layouts are accepted:

* grouped (current): a ``## Groups`` index table plus one ``## G0001 · title``
  section per rhymework run. Each section holds its own Summary/Tasks tables
  and a ``Progress:`` line. Completed groups move to ``progress-archive/``.
* legacy: a single Summary/Tasks pair with ``Overall Progress:``.

The parser intentionally supports only GitHub-style pipe tables:

    | A | B |
    |---|---|
    | x | y |

It is read-only and exits non-zero when cached snapshot progress,
dependencies, or current state are inconsistent.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


SUMMARY_COLUMNS = ["Epic", "Weight", "Progress", "Status", "Owner"]
TASK_COLUMNS = [
    "ID",
    "Epic",
    "Task",
    "Owner",
    "Complexity",
    "Model",
    "Reasoning",
    "Status",
    "Progress",
    "Depends On",
    "Validation",
]
STATUSES = {"TODO", "IN_PROGRESS", "REVIEW", "DONE", "BLOCKED", "FAILED"}
GROUP_STATUSES = {"TODO", "IN_PROGRESS", "DONE", "BLOCKED", "FAILED"}
GROUP_COLUMNS = ["Group", "Title", "Started", "Status", "Progress"]
GROUP_HEADING = re.compile(r"^##\s+(G\d{4,})(?:\s*[·:|\-—–]\s*(.*?))?\s*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Five user-facing categories, in the bit order used by ``-c`` masks.
CATEGORIES = ["pending", "running", "done", "hold", "error"]
CATEGORY_LABELS = {
    "pending": "시작전",
    "running": "실행중",
    "done": "완료",
    "hold": "홀딩",
    "error": "오류",
}
CATEGORY_OF_STATUS = {
    "TODO": "pending",
    "IN_PROGRESS": "running",
    "REVIEW": "running",
    "DONE": "done",
    "BLOCKED": "hold",
    "FAILED": "error",
}
COMPLEXITIES = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
EPSILON = 0.01


class ProgressError(ValueError):
    pass


@dataclass(frozen=True)
class Epic:
    name: str
    weight: float
    progress: float | None
    status: str
    owner: str


@dataclass(frozen=True)
class Task:
    task_id: str
    epic: str
    task: str
    owner: str
    complexity: str
    model: str
    reasoning: str
    status: str
    progress: float | None
    depends_on: tuple[str, ...]
    validation: str


def parse_progress(path: Path, strict: bool = False) -> dict:
    """Validate a PROGRESS.md file (grouped or legacy) and summarise it."""
    return parse_text(path.read_text(encoding="utf-8"), strict)


def parse_text(text: str, strict: bool = False) -> dict:
    """Validate PROGRESS.md content (grouped or legacy) and summarise it.

    Progress and status are always derived from the task rows. Cached values
    (task/epic Progress, epic Status, the Progress line and the Groups table)
    that disagree are reported in ``stale``; with ``strict`` the first one
    raises ProgressError instead.
    """
    preamble, sections = split_groups(text)
    if not sections and not has_groups_table(preamble):
        result = parse_flat(text, strict=strict)
        result["format"] = "legacy"
        return result
    return _parse_grouped(preamble, sections, strict)


def parse_flat(text: str, progress_label: str = "Overall Progress", strict: bool = False) -> dict:
    """Validate one Summary/Tasks pair. Used for legacy files and each group."""
    stale: list[str] = []
    visible_text = _strip_fenced_blocks(text)
    overall_cached = _parse_overall_progress(visible_text, progress_label, stale)
    tables = _extract_tables(visible_text)
    summary_rows = _rows_for_columns(tables, SUMMARY_COLUMNS, "Summary")
    task_rows = _rows_for_columns(tables, TASK_COLUMNS, "Tasks")

    epics = [_parse_epic(row) for row in summary_rows]
    tasks = [_parse_task(row) for row in task_rows]
    _validate(epics, tasks, overall_cached, progress_label, stale)
    _raise_if_strict(stale, strict)
    epic_results = _epic_results(epics, tasks)
    overall = _overall_progress(epics, epic_results)
    ready = _ready_tasks(tasks)

    return {
        "overall_progress": _display_percent(overall, _all_tasks_done(tasks)),
        "ready_tasks": ready,
        "epics": [
            {
                "epic": epic.name,
                "weight": epic.weight,
                "progress": _display_percent(
                    epic_results[epic.name]["progress"],
                    _all_tasks_done(_tasks_for_epic(tasks, epic.name)),
                ),
                "status": epic_results[epic.name]["status"],
                "owner": epic.owner,
            }
            for epic in epics
        ],
        "tasks": [
            {
                "id": task.task_id,
                "epic": task.epic,
                "task": task.task,
                "owner": task.owner,
                "status": task.status,
                "category": CATEGORY_OF_STATUS[task.status],
                "progress": _derived_task_progress(task),
                "depends_on": list(task.depends_on),
                "validation": task.validation,
            }
            for task in tasks
        ],
        "status": _derive_group_status(tasks),
        "stale": stale,
        "rules": {
            "ready": "TODO tasks whose dependencies are all DONE.",
            "task_progress": "DONE is 100%; every other status is 0%.",
            "done_validation": "DONE tasks require Validation beginning with 'PASS: '.",
            "failed_validation": "FAILED tasks require Validation beginning with 'FAIL: '.",
            "epic_status": (
                "all DONE -> DONE; any FAILED -> FAILED; any BLOCKED -> BLOCKED; any "
                "IN_PROGRESS -> IN_PROGRESS; REVIEW without active work -> REVIEW; "
                "mixed DONE+TODO -> IN_PROGRESS; otherwise TODO."
            ),
            "group_status": (
                "no tasks -> TODO; all DONE -> DONE; any FAILED -> FAILED; any BLOCKED -> "
                "BLOCKED; any IN_PROGRESS/REVIEW/DONE -> IN_PROGRESS; otherwise TODO."
            ),
        },
    }


@dataclass(frozen=True)
class GroupSection:
    group_id: str
    title: str
    text: str  # raw text including the ``## Gxxxx`` heading line


def split_groups(text: str) -> tuple[str, list[GroupSection]]:
    """Split raw text into the preamble and ``## Gxxxx`` sections.

    Headings inside fenced blocks are ignored. A section runs until the next
    group heading or the end of the file.
    """
    lines = text.splitlines(keepends=True)
    preamble: list[str] = []
    sections: list[tuple[str, str, list[str]]] = []
    fence_marker: str | None = None
    for line in lines:
        marker = _fence_marker(line)
        heading = None
        if fence_marker is None and not marker:
            heading = GROUP_HEADING.match(line.rstrip("\n"))
        if heading:
            sections.append((heading.group(1), (heading.group(2) or "").strip(), [line]))
        elif sections:
            sections[-1][2].append(line)
        else:
            preamble.append(line)
        if marker and fence_marker is None:
            fence_marker = marker
        elif marker and marker == fence_marker:
            fence_marker = None
    return "".join(preamble), [
        GroupSection(group_id, title, "".join(body)) for group_id, title, body in sections
    ]


def parse_group_section(section: GroupSection, strict: bool = False) -> dict:
    """Validate one group section and return its summary."""
    try:
        result = parse_flat(section.text, "Progress", strict)
    except ProgressError as exc:
        raise ProgressError(f"group {section.group_id}: {exc}") from exc
    visible = _strip_fenced_blocks(section.text)
    started = _field(visible, "Started")
    if not started:
        raise ProgressError(f"group {section.group_id}: missing Started")
    for label, value in (("Started", started), ("Completed", _field(visible, "Completed"))):
        if value and not DATE_RE.match(value):
            raise ProgressError(
                f"group {section.group_id}: {label} must be YYYY-MM-DD: {value!r}"
            )
    if not section.title:
        raise ProgressError(f"group {section.group_id}: heading needs a title (## Gxxxx · title)")
    result.update(
        {
            "group": section.group_id,
            "title": section.title,
            "request": _field(visible, "Request"),
            "started": started,
            "completed": _field(visible, "Completed"),
            "progress": result.pop("overall_progress"),
            "stale": [f"group {section.group_id}: {item}" for item in result["stale"]],
        }
    )
    result.pop("rules", None)
    return result


def has_groups_table(text: str) -> bool:
    """True when the text carries a ``Groups`` index table (grouped layout)."""
    tables = _extract_tables(_strip_fenced_blocks(text))
    return any(all(column in headers for column in GROUP_COLUMNS) for headers, _ in tables)


def group_number(group_id: str) -> int:
    return int(group_id[1:])


def _field(text: str, label: str) -> str:
    matches = re.findall(rf"(?im)^\s*{re.escape(label)}\s*:\s*(.*?)\s*$", text)
    if len(matches) > 1:
        raise ProgressError(f"duplicate {label}")
    return matches[0] if matches else ""


def _parse_grouped(preamble: str, sections: list[GroupSection], strict: bool = False) -> dict:
    _reject_duplicates([section.group_id for section in sections], "group")
    groups = [parse_group_section(section, strict) for section in sections]
    stale: list[str] = [item for group in groups for item in group["stale"]]

    visible = _strip_fenced_blocks(preamble)
    index_rows = _rows_for_columns(_extract_tables(visible), GROUP_COLUMNS, "Groups")
    indexed = {}
    for row in index_rows:
        group_id = _required(row, "Group")
        if group_id in indexed:
            raise ProgressError(f"duplicate group in Groups table: {group_id!r}")
        indexed[group_id] = row
    section_ids = [group["group"] for group in groups]
    missing = [group_id for group_id in section_ids if group_id not in indexed]
    extra = [group_id for group_id in indexed if group_id not in section_ids]
    if missing:
        stale.append(f"groups missing from Groups table: {missing}")
    if extra:
        stale.append(f"Groups table lists groups without a section: {extra}")
    for group in groups:
        row = indexed.get(group["group"])
        if row is None:
            continue
        status = row.get("Status", "").strip()
        if status != group["status"]:
            stale.append(
                f"group {group['group']} cached status is stale: {status} != {group['status']}"
            )
        cached = _cached_percent(row.get("Progress", ""))
        if cached is None or not _close(cached, group["progress"]):
            stale.append(
                f"group {group['group']} cached progress is stale: "
                f"{_show(cached)}% != {group['progress']}%"
            )
    _raise_if_strict(stale, strict)

    return {
        "format": "grouped",
        "stale": stale,
        "groups": groups,
        "ready_tasks": {group["group"]: group["ready_tasks"] for group in groups},
        "archivable": [group["group"] for group in groups if group["status"] == "DONE"],
    }


def _parse_overall_progress(
    text: str, label: str = "Overall Progress", stale: list[str] | None = None
) -> float | None:
    matches = re.findall(rf"(?im)^\s*{re.escape(label)}\s*:\s*([^\n]+?)\s*$", text)
    if len(matches) > 1:
        raise ProgressError(f"duplicate {label}")
    value = _cached_percent(matches[0]) if matches else None
    if value is None:
        message = f"missing {label}" if not matches else f"{label} is not a percentage: {matches[0]!r}"
        if stale is None:
            raise ProgressError(message)
        stale.append(message)
    return value


def _cached_percent(value: str) -> float | None:
    """Parse a cached percentage; None when absent or malformed (it is recomputed)."""
    try:
        return _parse_percent(value, "cached progress")
    except ProgressError:
        return None


def _show(value: float | None) -> str:
    return "?" if value is None else f"{value:g}"


def _raise_if_strict(stale: list[str], strict: bool) -> None:
    if strict and stale:
        raise ProgressError(stale[0])


def _strip_fenced_blocks(text: str) -> str:
    lines = text.splitlines()
    visible: list[str] = []
    fence_marker: str | None = None
    for line in lines:
        marker = _fence_marker(line)
        if marker and fence_marker is None:
            fence_marker = marker
            continue
        if fence_marker is not None:
            if marker == fence_marker:
                fence_marker = None
            continue
        visible.append(line)
    return "\n".join(visible)


def _fence_marker(line: str) -> str | None:
    stripped = line.lstrip()
    for marker in ("```", "~~~"):
        if stripped.startswith(marker):
            return marker
    return None


def _extract_tables(text: str) -> list[tuple[list[str], list[dict[str, str]]]]:
    lines = text.splitlines()
    tables: list[tuple[list[str], list[dict[str, str]]]] = []
    index = 0
    while index < len(lines):
        if not _is_table_line(lines[index]):
            index += 1
            continue
        if index + 1 >= len(lines) or not _is_separator_line(lines[index + 1]):
            index += 1
            continue
        headers = _split_table_line(lines[index])
        _validate_headers(headers)
        separator_cells = _split_table_line(lines[index + 1])
        if len(separator_cells) != len(headers):
            raise ProgressError("table separator cell count does not match header count")
        rows: list[dict[str, str]] = []
        index += 2
        while index < len(lines) and _is_table_line(lines[index]):
            cells = _split_table_line(lines[index])
            if len(cells) != len(headers):
                raise ProgressError("table row cell count does not match header count")
            rows.append(dict(zip(headers, cells)))
            index += 1
        tables.append((headers, rows))
    return tables


def _rows_for_columns(
    tables: Iterable[tuple[list[str], list[dict[str, str]]]], required: list[str], label: str
) -> list[dict[str, str]]:
    matches = [rows for headers, rows in tables if all(column in headers for column in required)]
    if not matches:
        raise ProgressError(f"missing {label} table")
    if len(matches) > 1:
        raise ProgressError(f"multiple {label} tables match required columns")
    return matches[0]


def _is_table_line(line: str) -> bool:
    stripped = line.strip()
    return stripped.startswith("|") and stripped.endswith("|")


def _is_separator_line(line: str) -> bool:
    cells = _split_table_line(line)
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell.strip()) for cell in cells)


def _split_table_line(line: str) -> list[str]:
    stripped = line.strip()
    if not stripped.startswith("|") or not stripped.endswith("|"):
        raise ProgressError("table line must start and end with pipe")
    return [cell.strip() for cell in stripped[1:-1].split("|")]


def _validate_headers(headers: list[str]) -> None:
    _reject_duplicates(headers, "header")


def _parse_epic(row: dict[str, str]) -> Epic:
    return Epic(
        name=_required(row, "Epic"),
        weight=_parse_number(_required(row, "Weight"), "Weight"),
        progress=_cached_percent(row.get("Progress", "")),
        status=row.get("Status", "").strip(),
        owner=_required(row, "Owner"),
    )


def _parse_task(row: dict[str, str]) -> Task:
    return Task(
        task_id=_required(row, "ID"),
        epic=_required(row, "Epic"),
        task=_required(row, "Task"),
        owner=_required(row, "Owner"),
        complexity=_parse_complexity(_required(row, "Complexity")),
        model=_required(row, "Model"),
        reasoning=_required(row, "Reasoning"),
        status=_parse_status(_required(row, "Status")),
        progress=_cached_percent(row.get("Progress", "")),
        depends_on=_parse_dependencies(row.get("Depends On", "")),
        validation=row.get("Validation", "").strip(),
    )


def _required(row: dict[str, str], column: str) -> str:
    value = row.get(column, "").strip()
    if not value:
        raise ProgressError(f"missing required value in column {column}")
    return value


def _parse_status(value: str) -> str:
    if value not in STATUSES:
        raise ProgressError(f"invalid status {value!r}; expected one of {sorted(STATUSES)}")
    return value


def _parse_complexity(value: str) -> str:
    if value not in COMPLEXITIES:
        raise ProgressError(
            f"invalid complexity {value!r}; expected one of {sorted(COMPLEXITIES)}"
        )
    return value


def _parse_number(value: str, label: str) -> float:
    try:
        number = float(value)
    except ValueError as exc:
        raise ProgressError(f"{label} must be numeric: {value!r}") from exc
    if not math.isfinite(number):
        raise ProgressError(f"{label} must be finite: {value!r}")
    if number <= 0:
        raise ProgressError(f"{label} must be positive: {value!r}")
    return number


def _parse_percent(value: str, label: str) -> float:
    raw = value.strip().removesuffix("%").strip()
    try:
        number = float(raw)
    except ValueError as exc:
        raise ProgressError(f"{label} must be a percentage: {value!r}") from exc
    if not math.isfinite(number) or number < 0 or number > 100:
        raise ProgressError(f"{label} must be a finite percentage from 0 to 100: {value!r}")
    return number


def _parse_dependencies(value: str) -> tuple[str, ...]:
    stripped = value.strip()
    if not stripped or stripped == "-":
        return ()
    return tuple(part.strip() for part in stripped.split(",") if part.strip())


def _validate(
    epics: list[Epic],
    tasks: list[Task],
    overall_cached: float | None,
    progress_label: str = "Overall Progress",
    stale: list[str] | None = None,
) -> None:
    if stale is None:
        stale = []
    _reject_duplicates([epic.name for epic in epics], "epic")
    _reject_duplicates([task.task_id for task in tasks], "task ID")

    epic_names = {epic.name for epic in epics}
    task_ids = {task.task_id for task in tasks}
    for task in tasks:
        if task.epic not in epic_names:
            raise ProgressError(f"task {task.task_id} references unknown epic {task.epic!r}")
        for dep in task.depends_on:
            if dep == task.task_id:
                raise ProgressError(f"task {task.task_id} depends on itself")
            if dep not in task_ids:
                raise ProgressError(f"task {task.task_id} depends on unknown task {dep!r}")
        expected = _derived_task_progress(task)
        if task.progress is None or not _close(task.progress, expected):
            stale.append(
                f"task {task.task_id} cached progress is stale: {_show(task.progress)}% != {expected:g}%"
            )
        if task.status == "DONE" and not task.validation.startswith("PASS: "):
            raise ProgressError(f"task {task.task_id} is DONE without PASS validation evidence")
        if task.status == "FAILED" and not task.validation.startswith("FAIL: "):
            raise ProgressError(f"task {task.task_id} is FAILED without FAIL evidence")

    _reject_cycles(tasks)

    done_ids = {task.task_id for task in tasks if task.status == "DONE"}
    for task in tasks:
        if task.status == "DONE":
            unmet = [dep for dep in task.depends_on if dep not in done_ids]
            if unmet:
                raise ProgressError(f"task {task.task_id} is DONE with unmet dependencies: {unmet}")

    if epics or tasks:
        counts = {epic.name: 0 for epic in epics}
        for task in tasks:
            counts[task.epic] += 1
        empty_epics = [name for name, count in counts.items() if count == 0]
        if empty_epics:
            raise ProgressError(f"declared epics without tasks: {empty_epics}")

    epic_results = _epic_results(epics, tasks)
    for epic in epics:
        result = epic_results[epic.name]
        epic_tasks = _tasks_for_epic(tasks, epic.name)
        displayed_progress = _display_percent(result["progress"], _all_tasks_done(epic_tasks))
        if epic.progress is None or not _close(epic.progress, displayed_progress):
            stale.append(
                f"epic {epic.name} cached progress is stale: "
                f"{_show(epic.progress)}% != {displayed_progress}%"
            )
        if epic.status != result["status"]:
            stale.append(
                f"epic {epic.name} cached status is stale: {epic.status} != {result['status']}"
            )

    if overall_cached is not None:
        overall = _overall_progress(epics, epic_results)
        displayed_overall = _display_percent(overall, _all_tasks_done(tasks))
        if not _close(overall_cached, displayed_overall):
            stale.append(
                f"{progress_label.lower()} is stale: {overall_cached}% != {displayed_overall}%"
            )


def _reject_duplicates(values: list[str], label: str) -> None:
    seen: set[str] = set()
    duplicates: set[str] = set()
    for value in values:
        if value in seen:
            duplicates.add(value)
        seen.add(value)
    if duplicates:
        raise ProgressError(f"duplicate {label}: {sorted(duplicates)}")


def _reject_cycles(tasks: list[Task]) -> None:
    graph = {task.task_id: set(task.depends_on) for task in tasks}
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(task_id: str) -> None:
        if task_id in visited:
            return
        if task_id in visiting:
            raise ProgressError(f"dependency cycle includes {task_id}")
        visiting.add(task_id)
        for dependency in graph[task_id]:
            visit(dependency)
        visiting.remove(task_id)
        visited.add(task_id)

    for task_id in graph:
        visit(task_id)


def _epic_results(epics: list[Epic], tasks: list[Task]) -> dict[str, dict[str, float | str]]:
    tasks_by_epic = {epic.name: [] for epic in epics}
    for task in tasks:
        if task.epic in tasks_by_epic:
            tasks_by_epic[task.epic].append(task)
    return {
        epic.name: {
            "progress": _derive_epic_progress(tasks_by_epic[epic.name]),
            "status": _derive_epic_status(tasks_by_epic[epic.name]),
        }
        for epic in epics
    }


def _derive_epic_progress(tasks: list[Task]) -> float:
    if not tasks:
        return 0.0
    done = sum(1 for task in tasks if task.status == "DONE")
    return done / len(tasks) * 100


def _derive_epic_status(tasks: list[Task]) -> str:
    if not tasks:
        return "TODO"
    statuses = {task.status for task in tasks}
    if statuses == {"DONE"}:
        return "DONE"
    if "FAILED" in statuses:
        return "FAILED"
    if "BLOCKED" in statuses:
        return "BLOCKED"
    if "IN_PROGRESS" in statuses:
        return "IN_PROGRESS"
    if "REVIEW" in statuses:
        return "REVIEW"
    if "DONE" in statuses and "TODO" in statuses:
        return "IN_PROGRESS"
    return "TODO"


def _derive_group_status(tasks: list[Task]) -> str:
    if not tasks:
        return "TODO"
    statuses = {task.status for task in tasks}
    if statuses == {"DONE"}:
        return "DONE"
    if "FAILED" in statuses:
        return "FAILED"
    if "BLOCKED" in statuses:
        return "BLOCKED"
    if statuses & {"IN_PROGRESS", "REVIEW", "DONE"}:
        return "IN_PROGRESS"
    return "TODO"


def _overall_progress(epics: list[Epic], results: dict[str, dict[str, float | str]]) -> float:
    if not epics:
        return 0.0
    max_weight = max(epic.weight for epic in epics)
    normalized_weights = [epic.weight / max_weight for epic in epics]
    total_weight = math.fsum(normalized_weights)
    weighted = math.fsum(
        float(results[epic.name]["progress"]) * weight
        for epic, weight in zip(epics, normalized_weights)
    )
    return weighted / total_weight


def _tasks_for_epic(tasks: list[Task], epic_name: str) -> list[Task]:
    return [task for task in tasks if task.epic == epic_name]


def _all_tasks_done(tasks: list[Task]) -> bool:
    return bool(tasks) and all(task.status == "DONE" for task in tasks)


def _ready_tasks(tasks: list[Task]) -> list[str]:
    done_ids = {task.task_id for task in tasks if task.status == "DONE"}
    return [
        task.task_id
        for task in tasks
        if task.status == "TODO" and all(dep in done_ids for dep in task.depends_on)
    ]


def _derived_task_progress(task: Task) -> float:
    return 100.0 if task.status == "DONE" else 0.0


def _round_percent(value: float) -> float:
    rounded = round(value, 2)
    return int(rounded) if float(rounded).is_integer() else rounded


def _display_percent(value: float, complete: bool) -> float:
    rounded = _round_percent(value)
    if not complete and rounded >= 100:
        return 99.99
    return rounded


def _close(left: float, right: float) -> bool:
    return abs(left - right) <= EPSILON


def refresh_caches(text: str, progress_label: str = "Overall Progress") -> str:
    """Rewrite cached Progress/Status cells and the progress line from the tasks.

    Only cells whose value differs are rewritten; fenced blocks are untouched.
    """
    result = parse_flat(text, progress_label)
    epic_values = {e["epic"]: (e["progress"], e["status"]) for e in result["epics"]}
    task_values = {t["id"]: t["progress"] for t in result["tasks"]}
    lines = text.splitlines(keepends=True)
    fence: str | None = None
    kind: str | None = None
    headers: list[str] = []
    label_done = False
    for index, line in enumerate(lines):
        marker = _fence_marker(line)
        if marker:
            fence = marker if fence is None else (None if marker == fence else fence)
            kind = None
            continue
        if fence is not None:
            continue
        if not _is_table_line(line):
            kind = None
            match = re.match(rf"(?i)^(\s*{re.escape(progress_label)}\s*:\s*)(.*?)(\s*)$", line)
            if match and not label_done:
                label_done = True
                lines[index] = f"{match.group(1)}{_percent_text(result['overall_progress'])}{match.group(3)}"
            continue
        if kind is None:
            if index + 1 < len(lines) and _is_table_line(lines[index + 1]) and _is_separator_line(lines[index + 1]):
                headers = _split_table_line(line)
                if all(c in headers for c in TASK_COLUMNS):
                    kind = "tasks"
                elif all(c in headers for c in SUMMARY_COLUMNS):
                    kind = "summary"
                else:
                    kind = "other"
            continue
        if kind == "other" or _is_separator_line(line):
            continue
        cells = _split_table_line(line)
        if len(cells) != len(headers):
            continue
        row = dict(zip(headers, cells))
        updates: dict[str, str] = {}
        if kind == "tasks" and row["ID"] in task_values:
            updates["Progress"] = _percent_text(task_values[row["ID"]], row["Progress"])
        elif kind == "summary" and row["Epic"] in epic_values:
            progress, status = epic_values[row["Epic"]]
            updates["Progress"] = _percent_text(progress, row["Progress"])
            updates["Status"] = status
        if all(row[k] == v for k, v in updates.items()):
            continue
        row.update(updates)
        ending = "\n" if line.endswith("\n") else ""
        lines[index] = "| " + " | ".join(row[h] for h in headers) + " |" + ending
    return "".join(lines)


def _percent_text(value: float, like: str = "%") -> str:
    """Format a percentage, keeping the cell's ``%`` style when one exists."""
    text = f"{value:g}"
    return text + "%" if like.strip().endswith("%") or not like.strip() else text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("progress_file", type=Path)
    args = parser.parse_args(argv)

    try:
        result = parse_progress(args.progress_file)
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except ProgressError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    for item in result["stale"]:
        print(f"stale cache (values above are derived from tasks): {item}", file=sys.stderr)
    return 1 if result["stale"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
