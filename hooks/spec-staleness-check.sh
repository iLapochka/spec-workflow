#!/usr/bin/env bash
# spec-staleness-check.sh
# PostToolUse hook: names the specs whose `context` lists the modified source file.
# Non-blocking — Claude receives the warning as additionalContext and can
# mention it when it finishes its current task.

set -euo pipefail

INPUT=$(cat)

FILE_PATH=$(echo "$INPUT" | jq -r '.tool_input.file_path // empty' 2>/dev/null)
[[ -z "$FILE_PATH" ]] && exit 0

# Only application code is spec-covered.
case "$FILE_PATH" in
  *.py|*.ts|*.tsx|*.js|*.jsx|*.mjs|*.css) ;;
  *) exit 0 ;;
esac
case "$FILE_PATH" in
  */.venv/*|*/migrations/*|*/alembic/*|*/tests/*|*_test.py|test_*.py|*/__init__.py) exit 0 ;;
  */node_modules/*|*/__tests__/*|*.test.*|*.d.ts) exit 0 ;;
esac

PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$(echo "$INPUT" | jq -r '.cwd // empty' 2>/dev/null)}"
[[ -z "$PROJECT_DIR" ]] && exit 0
# An agent in its own worktree: CLAUDE_PROJECT_DIR still names the main checkout.
[[ "$FILE_PATH" =~ ^(.*/\.claude/worktrees/[^/]+)/ ]] && PROJECT_DIR="${BASH_REMATCH[1]}"
# Matched by repository-relative path: models.py exists in every app.
RELATIVE_PATH="${FILE_PATH#"$PROJECT_DIR"/}"

# Specs live inside the app they describe: apps/<app>/specs/ (Django) or src/<context>/specs/;
# or in one specs/ folder at the root (a frontend).
MATCHES=()
while IFS= read -r spec_file; do
  # The whole `context:` list of the frontmatter, however long it runs.
  if awk -v target="$RELATIVE_PATH" '
      /^---$/ { fences++; if (fences == 2) exit; next }
      fences == 1 && /^context:/ { in_context = 1; next }
      fences == 1 && in_context && /^  - / { sub(/^  - /, ""); if ($0 == target) { found = 1; exit } next }
      fences == 1 && in_context { in_context = 0 }
      END { exit !found }
    ' "$spec_file"; then
    MATCHES+=("${spec_file#"$PROJECT_DIR"/}")
  fi
done < <(find "$PROJECT_DIR/apps" "$PROJECT_DIR/src" "$PROJECT_DIR/specs" -path '*/specs/*' -name '*.md' -not -name 'INDEX.md' 2>/dev/null)

if [[ ${#MATCHES[@]} -gt 0 ]]; then
  WARNING=$(printf "Spec coverage detected for: %s\nCheck each spec's plan; run /spec-workflow:spec-verify only on one that prints something:" "$RELATIVE_PATH")
  for match in "${MATCHES[@]}"; do
    WARNING=$(printf "%s\n-> python3 %s/scripts/spec-verify.py plan %s" "$WARNING" "$CLAUDE_PLUGIN_ROOT" "$match")
  done

  # Non-blocking: additionalContext is silently added to Claude's context.
  jq -n --arg msg "$WARNING" '{
    "hookSpecificOutput": {
      "hookEventName": "PostToolUse",
      "additionalContext": $msg
    }
  }'
fi

exit 0
