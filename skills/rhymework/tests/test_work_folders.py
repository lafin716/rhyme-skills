import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from test_rhyme import DONE_GROUP, STANDARD_ROWS, group_section, grouped_doc, run, task


class WorkFolderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.plans = self.root / "docs" / "plans"

    def rhyme(self, command, *argv):
        return run(command, "--root", str(self.root), *argv)

    def work(self, folder, section):
        path = self.plans / folder / "progress.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(section, encoding="utf-8")
        return path

    def test_new_work_numbers_folders_and_groups(self):
        code, out, err = self.rhyme("new-work", "--name", "booking", "--title", "예약")
        self.assertEqual(code, 0, err)
        self.assertTrue(out.startswith("G0001 "))
        self.assertTrue((self.plans / "001-booking" / "progress.md").is_file())
        self.assertFalse((self.root / "PROGRESS.md").exists())
        self.assertEqual(self.rhyme("check")[0], 0)
        self.rhyme("new-work", "--name", "login", "--title", "로그인")
        self.assertTrue((self.plans / "002-login" / "progress.md").is_file())

    def test_new_work_reuses_interview_folder_once(self):
        (self.plans / "004-cancel").mkdir(parents=True)
        (self.plans / "004-cancel" / "qna.md").write_text("# qna\n", encoding="utf-8")
        code, out, _ = self.rhyme("new-work", "--folder", "004-cancel", "--title", "취소")
        self.assertEqual((code, out[:5]), (0, "G0004"))
        self.assertEqual(self.rhyme("new-work", "--folder", "004-cancel", "--title", "취소")[0], 2)

    def test_numbers_skip_root_groups_and_roadmap(self):
        (self.root / "PROGRESS.md").write_text(
            grouped_doc([DONE_GROUP], STANDARD_ROWS[:1]), encoding="utf-8"
        )
        self.plans.mkdir(parents=True)
        (self.root / "docs" / "ROADMAP.md").write_text("| 007 알림 | 예정 | - | - |\n", encoding="utf-8")
        self.assertEqual(self.rhyme("next-id")[1].strip(), "G0008")
        # the folder number collides with root group G0001, so the group takes a free ID
        out = self.rhyme("new-work", "--folder", "001-x", "--title", "X")[1]
        self.assertTrue(out.startswith("G0008 "), out)
        self.assertEqual(self.rhyme("check")[0], 0)

    def test_rejects_unsafe_folder_names(self):
        for argv in (["--folder", "../001-x"], ["--folder", "booking"], ["--folder", "001-a/b"], ["--name", "a b"]):
            self.assertEqual(self.rhyme("new-work", *argv, "--title", "X")[0], 2, argv)

    def test_overview_and_log_merge_all_locations(self):
        (self.root / "PROGRESS.md").write_text(
            grouped_doc([DONE_GROUP], STANDARD_ROWS[:1]), encoding="utf-8"
        )
        self.assertEqual(self.rhyme("archive")[0], 0)
        self.work("002-pay", group_section("G0002", "결제", [task("T1", "DONE"), task("T2", "TODO", "T1")], "IN_PROGRESS", "50%"))
        self.work("003-login", group_section("G0003", "인증", [task("T1", "DONE")], "DONE", "100%"))
        out = self.rhyme("overview")[1]
        self.assertIn("작업 폴더 002-pay", out)
        self.assertNotIn("G0003", out)
        payload = json.loads(self.rhyme("overview", "-c", "11111", "--json")[1])
        self.assertEqual([g["location"] for g in payload["groups"]], ["archive", "work", "work"])
        log = self.rhyme("log")[1]
        for group_id in ("G0001", "G0002", "G0003"):
            self.assertIn(group_id, log)

    def test_sync_refreshes_cache_and_completed_date(self):
        path = self.work("001-a", group_section("G0001", "A", [task("T1", "DONE")], "TODO", "0%"))
        self.assertEqual(self.rhyme("check")[0], 1)
        self.assertEqual(self.rhyme("sync")[0], 0)
        text = path.read_text(encoding="utf-8")
        self.assertIn("Progress: 100%", text)
        self.assertIn("Completed: ", text)
        self.assertEqual(self.rhyme("check")[0], 0)
        self.assertIn("up to date", self.rhyme("sync")[1])
        path.write_text(text.replace("| DONE | 100% | - | PASS: ok |", "| REVIEW | 0% | - | - |"), encoding="utf-8")
        self.assertEqual(self.rhyme("sync")[0], 0)
        self.assertNotIn("Completed: ", path.read_text(encoding="utf-8"))

    def test_invalid_and_duplicate_works_are_reported(self):
        self.work("001-a", group_section("G0001", "A", [task("T1", "DONE", validation="-")], "DONE", "100%"))
        code, out, _ = self.rhyme("check")
        self.assertEqual(code, 1)
        self.assertIn("001-a", json.loads(out)["archive_errors"][0])
        self.assertEqual(self.rhyme("sync")[0], 1)
        self.work("001-a", DONE_GROUP)
        self.work("002-b", DONE_GROUP)
        self.assertEqual(self.rhyme("check")[0], 1)

    def test_archived_group_file_works_unchanged_as_work_file(self):
        progress = self.root / "PROGRESS.md"
        progress.write_text(grouped_doc([DONE_GROUP], STANDARD_ROWS[:1]), encoding="utf-8")
        self.rhyme("archive")
        moved = (self.root / "progress-archive" / "G0001.md")
        self.work("001-login", moved.read_text(encoding="utf-8"))
        moved.unlink()
        self.assertEqual(self.rhyme("check")[0], 0)
        self.assertIn("작업 폴더 001-login", self.rhyme("log")[1])

    def test_missing_everything_is_a_usage_error(self):
        self.assertEqual(self.rhyme("overview")[0], 2)


if __name__ == "__main__":
    unittest.main()
