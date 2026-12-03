import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "skill_config.py"
sys.path.insert(0, str(ROOT / "scripts"))

import skill_config  # noqa: E402
from skill_config import resolve  # noqa: E402


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class SkillConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        base = Path(self.tmp.name)
        self.home = base / "home"
        self.xdg = self.home / ".config"
        self.project = base / "project"
        self.project.mkdir(parents=True)
        self.warnings = []
        # Keep the real installed skill folder out of the search path.
        self._orig_skill_dir = skill_config.SKILL_DIR
        skill_config.SKILL_DIR = base / "running-copy" / "rhymework"

    def tearDown(self):
        skill_config.SKILL_DIR = self._orig_skill_dir
        self.tmp.cleanup()

    def run_resolve(self, project=True):
        return resolve(self.project if project else None, home=self.home, xdg=self.xdg, warn=self.warnings.append)

    def test_default_reviewer_is_codex(self):
        values = self.run_resolve()
        self.assertEqual(values["reviewer"].value, "codex")
        self.assertEqual(values["reviewer"].source, "default")

    def test_global_skill_folder_config(self):
        write(self.home / ".agents/skills/rhymework/.config", "# comment\nreviewer = claude\n")
        self.assertEqual(self.run_resolve()["reviewer"].value, "claude")

    def test_update_safe_global_file_is_overridden_by_skill_folder(self):
        write(self.xdg / "rhyme-skills/rhymework.config", "reviewer=claude\n")
        self.assertEqual(self.run_resolve()["reviewer"].value, "claude")
        write(self.home / ".agents/skills/rhymework/.config", "reviewer=codex\n")
        self.assertEqual(self.run_resolve()["reviewer"].value, "codex")

    def test_project_overrides_global(self):
        write(self.home / ".agents/skills/rhymework/.config", "reviewer=codex\n")
        write(self.project / ".claude/skills/rhymework/.config", "reviewer=claude\n")
        values = self.run_resolve()
        self.assertEqual(values["reviewer"].value, "claude")
        self.assertIn(".claude/skills/rhymework/.config", values["reviewer"].source)

    def test_project_claude_overrides_project_agents(self):
        write(self.project / ".agents/skills/rhymework/.config", "reviewer=claude\n")
        write(self.project / ".claude/skills/rhymework/.config", "reviewer=codex\n")
        self.assertEqual(self.run_resolve()["reviewer"].value, "codex")

    def test_no_project_ignores_project_config(self):
        write(self.project / ".claude/skills/rhymework/.config", "reviewer=claude\n")
        self.assertEqual(self.run_resolve(project=False)["reviewer"].value, "codex")

    def test_invalid_value_and_unknown_key_are_ignored_with_warning(self):
        write(self.home / ".agents/skills/rhymework/.config", "reviewer=claude\n")
        write(self.project / ".claude/skills/rhymework/.config", "reviewer=gpt\ncolor=blue\nnot a pair\n")
        values = self.run_resolve()
        self.assertEqual(values["reviewer"].value, "claude")
        joined = "\n".join(self.warnings)
        self.assertIn("invalid reviewer='gpt'", joined)
        self.assertIn("unknown key 'color'", joined)
        self.assertIn("expected key=value", joined)

    def test_quoted_value(self):
        write(self.home / ".agents/skills/rhymework/.config", 'reviewer="claude"\n')
        self.assertEqual(self.run_resolve()["reviewer"].value, "claude")

    def test_symlinked_global_dirs_are_read_once(self):
        target = self.home / ".agents/skills/rhymework"
        write(target / ".config", "reviewer=claude\n")
        (self.home / ".claude/skills").mkdir(parents=True)
        (self.home / ".claude/skills/rhymework").symlink_to(target)
        files = [p for _, p in skill_config.candidate_files(self.project, self.home, self.xdg)]
        real = [p.parent.resolve() for p in files if p.name == ".config"]
        self.assertEqual(real.count(target.resolve()), 1)

    def test_cli_get(self):
        write(self.project / ".claude/skills/rhymework/.config", "reviewer=claude\n")
        out = subprocess.run(
            [sys.executable, str(SCRIPT), "--project", str(self.project), "--get", "reviewer"],
            capture_output=True,
            text=True,
            env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"},
            check=True,
        )
        self.assertEqual(out.stdout.strip(), "claude")

    def test_cli_unknown_get_key(self):
        out = subprocess.run(
            [sys.executable, str(SCRIPT), "--no-project", "--get", "nope"],
            capture_output=True,
            text=True,
            env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"},
        )
        self.assertEqual(out.returncode, 2)


if __name__ == "__main__":
    unittest.main()
