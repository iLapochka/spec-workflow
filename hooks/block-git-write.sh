#!/usr/bin/env bash
# block-git-write.sh
# PreToolUse hook: enforces the repo's hard rules — never commit, never push.
# Blocks any Bash command that would write to history or to a remote.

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

# The user typed /spec-workflow:strict-vibe in this session (grant-git-write.sh): on an issue branch,
# exactly these commands pass. No chaining, no force, no other ref, no --no-verify.
SESSION=$(echo "$INPUT" | jq -r '.session_id // empty')
if [[ "$SESSION" =~ ^[A-Za-z0-9_-]+$ && -f "${CLAUDE_PLUGIN_DATA:-/nonexistent}/git-write-grants/$SESSION" ]]; then
  CWD=$(echo "$INPUT" | jq -r '.cwd // "."')
  BRANCH=$(git -C "$CWD" branch --show-current 2>/dev/null || true)
  COMMIT_FORM='^git commit (--allow-empty )?-F [A-Za-z0-9_./-]+$'
  PUSH_FORM='^git push (-u )?origin HEAD$'
  if [[ "$BRANCH" =~ ^(feature|bug)/#[0-9]+- ]] && [[ "$COMMAND" =~ $COMMIT_FORM || "$COMMAND" =~ $PUSH_FORM ]]; then
    exit 0
  fi
fi

# Normalize whitespace for matching.
NORM=$(echo "$COMMAND" | tr '\n' ' ' | tr -s ' ')

if echo "$NORM" | grep -qE '(^|[;&|(]\s*)git\s+(-[^ ]+\s+)*commit\b'; then
  deny "Blocked by CLAUDE.md: never run 'git commit' in this repo. Leave the changes staged/unstaged and report them to the user."
fi

if echo "$NORM" | grep -qE '(^|[;&|(]\s*)git\s+(-[^ ]+\s+)*(push|remote\s+add|remote\s+set-url)\b'; then
  deny "Blocked by CLAUDE.md: never run 'git push' or modify remotes in this repo."
fi

# A branch started from origin/<x> tracks <x>, so the user's next push from the IDE lands on <x>.
if echo "$NORM" | grep -qE '(^|[;&|(]\s*)git\s+(-[^ ]+\s+)*(switch|checkout|branch|worktree\s+add)\b[^;&|]*\sorigin/' \
  && ! echo "$NORM" | grep -qE -- '--(no-)?track\b'; then
  deny "Blocked: a branch made from origin/<branch> would track it, and a push would land on that branch. Add --no-track (git switch --no-track -c <branch> origin/dev)."
fi

exit 0
