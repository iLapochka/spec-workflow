#!/usr/bin/env bash

set -euo pipefail

INPUT=$(cat)

COMMAND=$(echo "$INPUT" | jq -r '.tool_input.command // empty' 2>/dev/null)
[[ -z "$COMMAND" ]] && exit 0

deny() {
  jq -n --arg reason "$1" '{
    "hookSpecificOutput": {
      "hookEventName": "PreToolUse",
      "permissionDecision": "deny",
      "permissionDecisionReason": $reason
    }
  }'
  exit 0
}

NORM=$(echo "$COMMAND" | tr '\n' ' ' | tr -s ' ')
USE_THE_TOOL="Blocked by CLAUDE.md: edit files with the Write/Edit tools, not the shell — the repo's spec and layering hooks only run on those. Offending form:"

# In-place stream edits.
if echo "$NORM" | grep -qE '(^|[;&|(]\s*)(sed|perl|gsed)\s+(-[^ ]*\s+)*-i'; then
  deny "$USE_THE_TOOL in-place sed/perl."
fi

# Python or Node one-liners and heredocs that write files.
if echo "$NORM" | grep -qE '\.write_text\(|\.writelines\(|open\([^)]*[",'"'"']w|writeFileSync|writeFile\(|appendFileSync' \
  && echo "$NORM" | grep -qE '(^|[;&|(]\s*)(python|python3|uv run python|node|npx tsx)\b'; then
  deny "$USE_THE_TOOL a script writing a file."
fi

# Redirects and tee into a source or config file that is not a scratch path.
if echo "$NORM" | grep -qE '(>>?|tee(\s+-[^ ]+)*)\s+"?'"'"'?[^ ;&|"'"'"']*\.(py|md|toml|json|ya?ml|cfg|ini|txt|sh|html|css|js|jsx|mjs|cjs|ts|tsx)\b'; then
  if ! echo "$NORM" | grep -qE '(>>?|tee(\s+-[^ ]+)*)\s+"?'"'"'?(/tmp|/private/tmp|/dev/null)'; then
    deny "$USE_THE_TOOL a shell redirect into a source file."
  fi
fi

exit 0
