#!/usr/bin/env bash
# file-size-check.sh
# PostToolUse hook: warns when a written/edited file is over the project's size budget, as the
# project's own code_quality/check_file_size.py judges it; a project without that script is skipped.
# Non-blocking — emits additionalContext so Claude splits the file before finishing.

set -euo pipefail

INPUT=$(cat)

FILE_PATH=$(echo "$INPUT" | jq -r '.tool_input.file_path // empty' 2>/dev/null)
[[ -z "$FILE_PATH" ]] && exit 0
[[ -f "$FILE_PATH" ]] || exit 0

PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$PWD}"
# An agent in its own worktree: CLAUDE_PROJECT_DIR still names the main checkout.
[[ "$FILE_PATH" =~ ^(.*/\.claude/worktrees/[^/]+)/ ]] && PROJECT_DIR="${BASH_REMATCH[1]}"
cd "$PROJECT_DIR"
[[ -f code_quality/check_file_size.py ]] || exit 0

REPORT=$(python3 code_quality/check_file_size.py "$FILE_PATH" 2>&1) && exit 0

WARNING=$(printf "File size check — %s\n%s\nSplit it before finishing, then run the check command CLAUDE.md names." "$FILE_PATH" "$REPORT")

jq -n --arg msg "$WARNING" '{
  "hookSpecificOutput": {
    "hookEventName": "PostToolUse",
    "additionalContext": $msg
  }
}'

exit 0
