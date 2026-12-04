import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import rhyme  # noqa: E402
from progress import ProgressError, parse_text  # noqa: E402

SUMMARY_HEAD = "| Epic | Weight | Progress | Status | Owner |\n|---|---:|---:|---|---|\n"
TASK_HEAD = (
    "| ID | Epic | Task | Owner | Complexity | Model | Reasoning | Status | Progress | Depends On | Validation |\n"
    "|---|---|---|---|---|---|---|---|---:|---|---|\n"
)


def task(task_id, status, deps="-", validation=None, epic="Core"):
    if validation is None:
        validation = {"DONE": "PASS: ok", "FAILED": "FAIL: broke"}.get(status, "-")
    progress = "100%" if status == "DONE" else "0%"
    return f"| {task_id} | {epic} | do {task_id} | dev | LOW | sonnet | low | {status} | {progress} | {deps} | {validation} |"


def group_section(group_id, title, tasks, epic_status, progress, started="2026-12-01", extra=""):
    epic_progress = progress
    return (
        f"## {group_id} · {title}\n\n"
        f"Request: {title} 요청\n"
        f"Started: {started}\n{extra}"
        f"Progress: {progress}\n\n"
        f"### Summary\n\n{SUMMARY_HEAD}| Core | 1 | {epic_progress} | {epic_status} | lead |\n\n"
        f"### Tasks\n\n{TASK_HEAD}" + "\n".join(tasks) + "\n\n"
    )


def grouped_doc(sections, rows):
    table = "| Group | Title | Started | Status | Progress |\n|---|---|---|---|---:|\n"
    table += "".join(f"| {r} |\n" for r in rows)
    return "# Project Progress\n\nLast Updated: 2026-12-01\n\n## Groups\n\n" + table + "\n" + "".join(sections)


DONE_GROUP = group_section("G0001", "로그인", [task("T1", "DONE"), task("T2", "DONE", "T1")], "DONE", "100%")
FAILED_GROUP = group_section(
    "G0002", "결제", [task("T1", "FAILED"), task("T2", "TODO", "T1")], "FAILED", "0%", started="2026-12-02"
)
RUNNING_GROUP = group_section(
    "G0003", "검색", [task("T1", "DONE"), task("T2", "REVIEW", "T1"), task("T3", "BLOCKED")],
    "BLOCKED", "33.33%", started="2026-12-03",
)
STANDARD_ROWS = [
    "G0001 | 로그인 | 2026-12-01 | DONE | 100%",
    "G0002 | 결제 | 2026-12-02 | FAILED | 0%",
    "G0003 | 검색 | 2026-12-03 | BLOCKED | 33.33%",
]


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = rhyme.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class GroupedParseTests(unittest.TestCase):
    def test_grouped_document_parses_each_group(self):
        result = parse_text(grouped_doc([DONE_GROUP, FAILED_GROUP, RUNNING_GROUP], STANDARD_ROWS))
        self.assertEqual(result["format"], "grouped")
        self.assertEqual([g["status"] for g in result["groups"]], ["DONE", "FAILED", "BLOCKED"])
        self.assertEqual(result["archivable"], ["G0001"])
        self.assertEqual(result["ready_tasks"]["G0002"], [])  # FAILED dependency blocks T2

    def test_task_ids_only_unique_within_group(self):
        parse_text(grouped_doc([DONE_GROUP, FAILED_GROUP], STANDARD_ROWS[:2]))

    def test_stale_groups_table_status_is_rejected(self):
        rows = ["G0001 | 로그인 | 2026-12-01 | IN_PROGRESS | 100%"]
        with self.assertRaisesRegex(ProgressError, "G0001 cached status is stale"):
            parse_text(grouped_doc([DONE_GROUP], rows), strict=True)

    def test_stale_groups_table_progress_is_rejected(self):
        rows = ["G0001 | 로그인 | 2026-12-01 | DONE | 50%"]
        with self.assertRaisesRegex(ProgressError, "G0001 cached progress is stale"):
            parse_text(grouped_doc([DONE_GROUP], rows), strict=True)

    def test_group_missing_from_table_is_rejected(self):
        with self.assertRaisesRegex(ProgressError, "groups missing from Groups table"):
            parse_text(grouped_doc([DONE_GROUP, FAILED_GROUP], STANDARD_ROWS[:1]), strict=True)

    def test_table_row_without_section_is_rejected(self):
        with self.assertRaisesRegex(ProgressError, "without a section"):
            parse_text(grouped_doc([DONE_GROUP], STANDARD_ROWS[:2]), strict=True)

    def test_duplicate_group_ids_are_rejected(self):
        with self.assertRaisesRegex(ProgressError, "duplicate group"):
            parse_text(grouped_doc([DONE_GROUP, DONE_GROUP], STANDARD_ROWS[:1]))

    def test_group_progress_line_is_validated(self):
        stale = DONE_GROUP.replace("Progress: 100%", "Progress: 10%")
        with self.assertRaisesRegex(ProgressError, "group G0001: progress is stale"):
            parse_text(grouped_doc([stale], STANDARD_ROWS[:1]), strict=True)

    def test_failed_requires_fail_evidence(self):
        section = group_section("G0001", "x", [task("T1", "FAILED", validation="-")], "FAILED", "0%")
        with self.assertRaisesRegex(ProgressError, "FAILED without FAIL evidence"):
            parse_text(grouped_doc([section], ["G0001 | x | 2026-12-01 | FAILED | 0%"]))

    def test_missing_started_is_rejected(self):
        section = DONE_GROUP.replace("Started: 2026-12-01\n", "")
        with self.assertRaisesRegex(ProgressError, "missing Started"):
            parse_text(grouped_doc([section], STANDARD_ROWS[:1]))

    def test_group_heading_inside_fence_is_ignored(self):
        section = DONE_GROUP + "### Known Issues\n\n```md\n## G0009 · fake\n```\n"
        result = parse_text(grouped_doc([section], STANDARD_ROWS[:1]))
        self.assertEqual([g["group"] for g in result["groups"]], ["G0001"])

    def test_empty_grouped_document_is_valid(self):
        result = parse_text(grouped_doc([], []))
        self.assertEqual(result["groups"], [])

    def test_running_group_status(self):
        section = group_section(
            "G0001", "x", [task("T1", "DONE"), task("T2", "TODO", "T1")], "IN_PROGRESS", "50%"
        )
        result = parse_text(grouped_doc([section], ["G0001 | x | 2026-12-01 | IN_PROGRESS | 50%"]))
        self.assertEqual(result["groups"][0]["status"], "IN_PROGRESS")
        self.assertEqual(result["groups"][0]["ready_tasks"], ["T2"])


class FilterTests(unittest.TestCase):
    def test_mask_is_left_padded(self):
        self.assertEqual(rhyme.parse_mask("0001"), {"error"})
        self.assertEqual(rhyme.parse_mask("1"), {"error"})
        self.assertEqual(rhyme.parse_mask("11000"), {"pending", "running"})

    def test_invalid_masks(self):
        for bad in ("00000", "2", "111111", "", "abc"):
            with self.assertRaises(rhyme.UsageError):
                rhyme.parse_mask(bad)

    def test_status_list_accepts_letters_korean_english_and_raw(self):
        self.assertEqual(rhyme.parse_status_list("e,h"), {"error", "hold"})
        self.assertEqual(rhyme.parse_status_list("eh"), {"error", "hold"})
        self.assertEqual(rhyme.parse_status_list("오류,완료"), {"error", "done"})
        self.assertEqual(rhyme.parse_status_list("running"), {"running"})
        self.assertEqual(rhyme.parse_status_list("REVIEW,blocked"), {"running", "hold"})
        with self.assertRaises(rhyme.UsageError):
            rhyme.parse_status_list("weird")


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.progress = self.root / "PROGRESS.md"

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, text):
        self.progress.write_text(text, encoding="utf-8")

    def cli(self, *argv):
        return run(argv[0], "--root", str(self.root), *argv[1:])

    def test_new_group_creates_file_and_allocates_ids(self):
        code, out, _ = self.cli("new-group", "--title", "첫 작업", "--date", "2026-12-01")
        self.assertEqual((code, out.strip()), (0, "G0001"))
        code, out, _ = self.cli("new-group", "--title", "둘째", "--date", "2026-12-02")
        self.assertEqual(out.strip(), "G0002")
        result = parse_text(self.progress.read_text())
        self.assertEqual([g["group"] for g in result["groups"]], ["G0001", "G0002"])
        self.assertEqual(result["groups"][1]["started"], "2026-12-02")

    def test_new_group_refuses_legacy_file(self):
        self.write("# P\n\nOverall Progress: 0%\n\n## Summary\n\n" + SUMMARY_HEAD + "\n## Tasks\n\n" + TASK_HEAD)
        code, _, err = self.cli("new-group", "--title", "x")
        self.assertEqual(code, 2)
        self.assertIn("migrate", err)

    def test_archive_moves_done_groups_and_next_id_counts_archive(self):
        self.write(grouped_doc([DONE_GROUP, FAILED_GROUP], STANDARD_ROWS[:2]))
        code, out, _ = self.cli("archive", "--date", "2026-12-04")
        self.assertEqual(code, 0, out)
        archived = (self.root / "progress-archive" / "G0001.md").read_text()
        self.assertIn("Completed: 2026-12-04", archived)
        result = parse_text(self.progress.read_text())
        self.assertEqual([g["group"] for g in result["groups"]], ["G0002"])
        self.assertEqual(self.cli("next-id")[1].strip(), "G0003")
        # archiving every group leaves a valid empty grouped file
        self.write(grouped_doc([DONE_GROUP.replace("G0001", "G0003")], ["G0003 | 로그인 | 2026-12-01 | DONE | 100%"]))
        self.assertEqual(self.cli("archive")[0], 0)
        self.assertEqual(parse_text(self.progress.read_text())["groups"], [])
        self.assertEqual(self.cli("next-id")[1].strip(), "G0004")

    def test_archive_dry_run_changes_nothing(self):
        text = grouped_doc([DONE_GROUP], STANDARD_ROWS[:1])
        self.write(text)
        code, out, _ = self.cli("archive", "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("would archive", out)
        self.assertEqual(self.progress.read_text(), text)
        self.assertFalse((self.root / "progress-archive").exists())

    def test_archive_refuses_unfinished_or_existing(self):
        self.write(grouped_doc([DONE_GROUP, FAILED_GROUP], STANDARD_ROWS[:2]))
        code, _, err = self.cli("archive", "-g", "G0002")
        self.assertEqual(code, 2)
        self.assertIn("not DONE", err)
        (self.root / "progress-archive").mkdir()
        (self.root / "progress-archive" / "G0001.md").write_text("old")
        code, _, err = self.cli("archive")
        self.assertEqual(code, 2)
        self.assertIn("already exists", err)

    def test_sync_rewrites_stale_groups_table(self):
        self.write(grouped_doc([DONE_GROUP], ["G0001 | 로그인 | 2026-12-01 | TODO | 0%"]))
        self.assertEqual(self.cli("check")[0], 1)
        self.assertEqual(self.cli("sync")[0], 0)
        self.assertEqual(self.cli("check")[0], 0)

    def test_migrate_wraps_legacy_document(self):
        legacy = (
            "# Project Progress\n\nLast Updated: 2026-11-20\nOverall Progress: 50%\n\n"
            "## Summary\n\n" + SUMMARY_HEAD + "| Core | 1 | 50% | IN_PROGRESS | lead |\n\n"
            "## Tasks\n\n" + TASK_HEAD + task("T1", "DONE") + "\n" + task("T2", "TODO", "T1") + "\n\n"
            "## Known Issues\n\n```md\n## not a heading\n```\n"
        )
        self.write(legacy)
        code, out, err = self.cli("migrate", "--title", "기존 작업")
        self.assertEqual(code, 0, err)
        text = self.progress.read_text()
        result = parse_text(text)
        group = result["groups"][0]
        self.assertEqual((group["group"], group["started"], group["progress"]), ("G0001", "2026-11-20", 50))
        self.assertIn("### Known Issues", text)
        self.assertIn("```md\n## not a heading\n```", text)
        self.assertEqual(self.root.joinpath("PROGRESS.md.legacy.bak").read_text(), legacy)

    def test_log_filters_tasks_and_hides_empty_groups(self):
        self.write(grouped_doc([DONE_GROUP, FAILED_GROUP, RUNNING_GROUP], STANDARD_ROWS))
        self.cli("archive", "--date", "2026-12-04")
        code, out, _ = self.cli("log", "-c", "0001", "--json")
        data = json.loads(out)
        self.assertEqual([g["group"] for g in data["groups"]], ["G0002"])
        self.assertEqual([t["id"] for t in data["groups"][0]["tasks"]], ["T1"])
        code, out, _ = self.cli("log", "--json")
        data = json.loads(out)
        self.assertEqual([g["group"] for g in data["groups"]], ["G0001", "G0002", "G0003"])
        self.assertEqual(data["groups"][0]["location"], "archive")
        code, out, _ = self.cli("log", "-s", "실행중", "--json")
        self.assertEqual([t["id"] for t in json.loads(out)["groups"][0]["tasks"]], ["T2"])
        code, out, _ = self.cli("log", "-n", "1", "--json")
        self.assertEqual([g["group"] for g in json.loads(out)["groups"]], ["G0003"])
        code, out, _ = self.cli("log", "--since", "2026-12-02", "--json")
        self.assertEqual([g["group"] for g in json.loads(out)["groups"]], ["G0002", "G0003"])
        code, out, _ = self.cli("log", "-c", "0001")
        self.assertIn("필터: 오류", out)
        self.assertIn("FAIL: broke", out)

    def test_overview_default_excludes_done_and_mask_includes_archive(self):
        self.write(grouped_doc([DONE_GROUP, FAILED_GROUP, RUNNING_GROUP], STANDARD_ROWS))
        code, out, _ = self.cli("overview", "--json")
        groups = json.loads(out)["groups"]
        self.assertEqual([g["group"] for g in groups], ["G0002", "G0003"])
        self.assertEqual(groups[1]["counts"], {"pending": 0, "running": 1, "done": 1, "hold": 1, "error": 0})
        self.cli("archive")
        code, out, _ = self.cli("overview", "-c", "00100", "--json")
        groups = json.loads(out)["groups"]
        self.assertEqual([(g["group"], g["location"]) for g in groups], [("G0001", "archive")])
        code, out, _ = self.cli("overview", "-s", "e")
        self.assertIn("G0002", out)
        self.assertNotIn("G0003", out)

    def test_filters_conflict(self):
        self.write(grouped_doc([DONE_GROUP], STANDARD_ROWS[:1]))
        code, _, err = self.cli("log", "-c", "1", "-s", "e")
        self.assertEqual(code, 2)
        self.assertIn("cannot be combined", err)

    def test_finds_progress_under_docs(self):
        (self.root / "docs").mkdir()
        (self.root / "docs" / "PROGRESS.md").write_text(grouped_doc([DONE_GROUP], STANDARD_ROWS[:1]))
        code, out, _ = self.cli("archive")
        self.assertEqual(code, 0)
        self.assertTrue((self.root / "docs" / "progress-archive" / "G0001.md").is_file())


if __name__ == "__main__":
    unittest.main()


ROUNDED_GROUP = group_section(
    "G0003", "검색", [task("T1", "DONE"), task("T2", "DONE"), task("T3", "TODO")],
    "IN_PROGRESS", "67%", started="2026-12-03",
)
ROUNDED_ROW = "G0003 | 검색 | 2026-12-03 | IN_PROGRESS | 67%"


class StaleCacheTests(unittest.TestCase):
    """Cached Progress/Status cells are hints; the task rows are the truth."""

    def test_rounded_cache_is_a_warning_not_an_error(self):
        result = parse_text(grouped_doc([ROUNDED_GROUP], [ROUNDED_ROW]))
        group = result["groups"][0]
        self.assertEqual(group["progress"], 66.67)
        self.assertEqual(group["epics"][0]["progress"], 66.67)
        self.assertTrue(any("epic Core cached progress is stale" in s for s in result["stale"]))
        with self.assertRaisesRegex(ProgressError, "stale"):
            parse_text(grouped_doc([ROUNDED_GROUP], [ROUNDED_ROW]), strict=True)

    def test_structural_errors_still_raise(self):
        bad = ROUNDED_GROUP.replace("| T3 | Core |", "| T3 | Nope |")
        with self.assertRaisesRegex(ProgressError, "unknown epic"):
            parse_text(grouped_doc([bad], [ROUNDED_ROW]))

    def test_refresh_caches_rewrites_cells(self):
        from progress import refresh_caches

        section = rhyme.refresh_section(rhyme.split_groups(ROUNDED_GROUP)[1][0])
        self.assertIn("Progress: 66.67%", section.text)
        self.assertIn("| Core | 1 | 66.67% | IN_PROGRESS | lead |", section.text)
        self.assertEqual(refresh_caches(section.text, "Progress"), section.text)


class StaleCacheCliTests(unittest.TestCase):
    setUp = CliTests.setUp
    tearDown = CliTests.tearDown
    write = CliTests.write
    cli = CliTests.cli

    def test_overview_and_log_show_derived_values_with_notice(self):
        self.write(grouped_doc([ROUNDED_GROUP], [ROUNDED_ROW]))
        code, out, err = self.cli("overview")
        self.assertEqual(code, 0, err)
        self.assertIn("66.67%", out)
        self.assertIn("참고:", err)
        code, out, err = self.cli("log")
        self.assertEqual(code, 0, err)
        self.assertIn("66.67%", out)
        code, out, _ = self.cli("overview", "--json")
        self.assertTrue(json.loads(out)["stale"])

    def test_sync_refreshes_section_and_archive_caches(self):
        self.write(grouped_doc([ROUNDED_GROUP], [ROUNDED_ROW]))
        archive = self.root / "progress-archive"
        archive.mkdir()
        stale_done = DONE_GROUP.replace("| Core | 1 | 100% |", "| Core | 1 | 99% |")
        (archive / "G0001.md").write_text(stale_done.replace("Progress: 100%", "Progress: 99%"))
        code, out, _ = self.cli("check")
        self.assertEqual(code, 1)
        self.assertTrue(json.loads(out)["stale"])
        self.assertEqual(self.cli("sync")[0], 0)
        code, out, err = self.cli("check")
        self.assertEqual(code, 0, out + err)
        self.assertIn("| Core | 1 | 66.67% | IN_PROGRESS | lead |", self.progress.read_text())
        self.assertIn("Progress: 100%", (archive / "G0001.md").read_text())
        _, _, err = self.cli("overview", "-c", "prdhe")
        self.assertNotIn("참고:", err)
