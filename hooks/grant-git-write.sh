#!/usr/bin/env bash
# grant-git-write.sh
# UserPromptExpansion hook: the user typing /spec-workflow:strict-vibe lets this session commit and
# push its issue branch. block-git-write.sh reads the grant and limits the commands it covers.

set -euo pipefail

INPUT=$(cat)
NAME=$(echo "$INPUT" | jq -r '.command_name // empty')
SESSION=$(echo "$INPUT" | jq -r '.session_id // empty')

[[ "$NAME" =~ (^|:)strict-vibe$ && "$SESSION" =~ ^[A-Za-z0-9_-]+$ ]] || exit 0

GRANTS="${CLAUDE_PLUGIN_DATA:?}/git-write-grants"
mkdir -p "$GRANTS"
find "$GRANTS" -type f -mtime +7 -delete
touch "$GRANTS/$SESSION"
