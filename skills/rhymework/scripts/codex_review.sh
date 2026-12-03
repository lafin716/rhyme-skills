#!/usr/bin/env bash
# Run an independent Codex review for Rhymework (read-only by default).
#
# Usage:
#   codex_review.sh --repo <dir> --prompt <prompt.md> --out <review-dir> \
#                   [--image <png>]... [--ui-run] [--effort high] [--model <name>]
#
# --ui-run  full-access sandbox so Codex can start the app, drive a headless
#           browser and save screenshots into <review-dir>/shots (UI review).
# Writes into <review-dir>:
#   codex-result.json  structured findings (templates/codex-review-schema.json)
#   codex-events.log   Codex stdout/stderr for debugging
# Exit codes: 0 ok, 2 usage, 3 codex unavailable, 4 codex failed, 5 invalid result,
#             6 --ui-run changed tracked source files.
set -euo pipefail

SKILL_DIR="$(cd "$(dirname "$0")/.." && pwd)"
SCHEMA="$SKILL_DIR/templates/codex-review-schema.json"

repo="" prompt="" out="" effort="high" model="" sandbox="read-only"
images=()

usage() { sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }

while [ $# -gt 0 ]; do
  case "$1" in
    --repo)   repo="${2:-}"; shift 2 ;;
    --prompt) prompt="${2:-}"; shift 2 ;;
    --out)    out="${2:-}"; shift 2 ;;
    --image)  images+=("${2:-}"); shift 2 ;;
    --effort) effort="${2:-}"; shift 2 ;;
    --model)  model="${2:-}"; shift 2 ;;
    --ui-run) sandbox="danger-full-access"; shift ;;
    -h|--help) usage ;;
    *) echo "unknown argument: $1" >&2; usage ;;
  esac
done

[ -n "$repo" ] && [ -n "$prompt" ] && [ -n "$out" ] || usage
[ -d "$repo" ] || { echo "repo not found: $repo" >&2; exit 2; }
[ -f "$prompt" ] || { echo "prompt not found: $prompt" >&2; exit 2; }

if ! command -v codex >/dev/null 2>&1; then
  echo "CODEX_UNAVAILABLE: codex CLI not found in PATH" >&2
  exit 3
fi

mkdir -p "$out"
out="$(cd "$out" && pwd)"
[ "$sandbox" = read-only ] || mkdir -p "$out/shots"
result="$out/codex-result.json"
log="$out/codex-events.log"
rm -f "$result"

args=(exec
  --sandbox "$sandbox"
  --skip-git-repo-check
  --ephemeral
  --cd "$repo"
  --output-schema "$SCHEMA"
  --output-last-message "$result"
  --disable multi_agent
  --disable hooks
  -c "model_reasoning_effort=\"$effort\"")
[ -n "$model" ] && args+=(--model "$model")
for img in ${images[@]+"${images[@]}"}; do
  [ -f "$img" ] || { echo "image not found: $img" >&2; exit 2; }
  args+=(--image "$img")
done

tree_state() { git -C "$repo" status --porcelain=v1 --untracked-files=no 2>/dev/null && git -C "$repo" diff 2>/dev/null | shasum; }
before=""
[ "$sandbox" = read-only ] || before="$(tree_state || true)"

started=$(date +%s)
if ! codex "${args[@]}" - <"$prompt" >"$log" 2>&1; then
  echo "CODEX_FAILED: see $log" >&2
  tail -n 20 "$log" >&2 || true
  exit 4
fi
elapsed=$(( $(date +%s) - started ))

if [ "$sandbox" != read-only ] && [ "$(tree_state || true)" != "$before" ]; then
  echo "SOURCE_CHANGED: tracked files in $repo changed during --ui-run; inspect git status/diff" >&2
  exit 6
fi

if ! python3 - "$result" <<'PY'
import json, sys
path = sys.argv[1]
with open(path, encoding="utf-8") as f:
    data = json.load(f)
for key in ("verdict", "summary", "findings", "checked_areas", "not_checked"):
    if key not in data:
        raise SystemExit(f"missing key: {key}")
sev = {}
for item in data["findings"]:
    sev[item["severity"]] = sev.get(item["severity"], 0) + 1
counts = ", ".join(f"{k}={sev.get(k, 0)}" for k in ("critical", "high", "medium", "low"))
print(f"verdict={data['verdict']} findings={len(data['findings'])} ({counts})")
PY
then
  echo "CODEX_INVALID_RESULT: $result is missing or not valid JSON; see $log" >&2
  exit 5
fi

echo "result=$result log=$log elapsed=${elapsed}s"
