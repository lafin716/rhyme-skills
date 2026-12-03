#!/usr/bin/env python3
"""Resolve Rhymework skill config (.config) values.

Config files use one ``key=value`` per line. ``#`` starts a comment line.
Later sources override earlier ones, key by key:

1. Built-in defaults (``KEYS`` below)
2. Update-safe global file: ``${XDG_CONFIG_HOME:-~/.config}/rhyme-skills/rhymework.config``
3. Global skill folder: ``~/.agents/skills/rhymework/.config``,
   ``~/.claude/skills/rhymework/.config`` and this script's own skill folder
   (deduplicated by real path)
4. Project skill folder: ``<project>/.agents/skills/rhymework/.config``, then
   ``<project>/.claude/skills/rhymework/.config``

``npx skills add/update`` deletes and recreates the installed skill folder, so
a ``.config`` inside the global skill folder is lost on update. Keep a copy in
the update-safe global file if that matters.

Unknown keys and invalid values are reported on stderr and ignored.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

SKILL_NAME = "rhymework"
SKILL_DIR = Path(__file__).resolve().parents[1]

KEYS: dict[str, dict] = {
    "reviewer": {
        "default": "codex",
        "choices": ["codex", "claude"],
        "description": "Who performs the first-pass review when running under Claude Code. "
        "codex: reviewer subagent delegates to codex exec (references/codex-review.md). "
        "claude: the Claude reviewer subagent reviews directly. Ignored under the Codex runtime.",
    },
}


@dataclass
class Value:
    value: str
    source: str


def project_root(start: Path) -> Path:
    try:
        out = subprocess.run(
            ["git", "-C", str(start), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        if out:
            return Path(out)
    except (OSError, subprocess.CalledProcessError):
        pass
    return start


def candidate_files(project: Path | None, home: Path, xdg: Path) -> list[tuple[str, Path]]:
    """Return (scope, path) pairs in increasing precedence."""
    files: list[tuple[str, Path]] = [("global", xdg / "rhyme-skills" / f"{SKILL_NAME}.config")]

    project_dirs: list[Path] = []
    if project is not None:
        project_dirs = [
            project / ".agents" / "skills" / SKILL_NAME,
            project / ".claude" / "skills" / SKILL_NAME,
        ]
    project_real = {p.resolve() for p in project_dirs if p.exists()}

    global_dirs = [
        home / ".agents" / "skills" / SKILL_NAME,
        home / ".claude" / "skills" / SKILL_NAME,
        SKILL_DIR,
    ]
    seen: set[Path] = set()
    for d in global_dirs:
        real = d.resolve() if d.exists() else d
        # The running copy may itself live in the project; treat it as project scope.
        if real in seen or real in project_real:
            continue
        seen.add(real)
        files.append(("global", d / ".config"))

    seen_project: set[Path] = set()
    for d in project_dirs:
        real = d.resolve() if d.exists() else d
        if real in seen_project:
            continue
        seen_project.add(real)
        files.append(("project", d / ".config"))
    return files


def parse_file(path: Path, warn) -> dict[str, str]:
    result: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return result
    except OSError as exc:
        warn(f"{path}: cannot read ({exc})")
        return result
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            warn(f"{path}:{lineno}: expected key=value, ignored")
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        spec = KEYS.get(key)
        if spec is None:
            warn(f"{path}:{lineno}: unknown key '{key}', ignored (known: {', '.join(KEYS)})")
            continue
        choices = spec.get("choices")
        if choices and value not in choices:
            warn(f"{path}:{lineno}: invalid {key}='{value}', ignored (allowed: {', '.join(choices)})")
            continue
        result[key] = value
    return result


def resolve(project: Path | None, home: Path | None = None, xdg: Path | None = None, warn=None) -> dict[str, Value]:
    home = home or Path.home()
    xdg = xdg or Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    warn = warn or (lambda msg: print(f"rhymework config: {msg}", file=sys.stderr))
    values = {key: Value(spec["default"], "default") for key, spec in KEYS.items()}
    for _scope, path in candidate_files(project, home, xdg):
        for key, value in parse_file(path, warn).items():
            values[key] = Value(value, str(path))
    return values


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Resolve Rhymework .config values.")
    parser.add_argument("--project", help="project directory (default: git root of the current directory)")
    parser.add_argument("--no-project", action="store_true", help="ignore project config")
    parser.add_argument("--get", metavar="KEY", help="print one value")
    parser.add_argument("--json", action="store_true", help="print values and sources as JSON")
    parser.add_argument("--explain", action="store_true", help="show files searched, values and sources")
    args = parser.parse_args(argv)

    project = None
    if not args.no_project:
        project = project_root(Path(args.project).resolve() if args.project else Path.cwd())

    values = resolve(project)

    if args.get:
        if args.get not in KEYS:
            print(f"unknown key: {args.get} (known: {', '.join(KEYS)})", file=sys.stderr)
            return 2
        print(values[args.get].value)
        return 0
    if args.json:
        print(json.dumps({k: {"value": v.value, "source": v.source} for k, v in values.items()}, ensure_ascii=False, indent=2))
        return 0
    if args.explain:
        home = Path.home()
        xdg = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
        print(f"project: {project if project else '(ignored)'}")
        print("files (low -> high precedence):")
        for scope, path in candidate_files(project, home, xdg):
            mark = "found" if path.is_file() else "-"
            print(f"  [{scope}] {path} ({mark})")
        print("values:")
        for key, v in values.items():
            print(f"  {key}={v.value}  # {v.source}; {KEYS[key]['description']}")
        return 0
    for key, v in values.items():
        print(f"{key}={v.value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
