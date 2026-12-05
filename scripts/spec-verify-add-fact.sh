#!/usr/bin/env bash
# Appends one fact to .claude/spec-verify-facts.md under a lock and prints the F<n> it was given.
# Usage: bash ${CLAUDE_PLUGIN_ROOT}/scripts/spec-verify-add-fact.sh "<fact>" "<library@version>" "<settled by>"
set -euo pipefail

if [[ $# -ne 3 || -z "$1" || -z "$2" || -z "$3" ]]; then
    echo 'usage: spec-verify-add-fact.sh "<fact>" "<library@version>" "<settled by>"' >&2
    exit 2
fi

# The project's facts file, not the plugin's folder.
cd "${CLAUDE_PROJECT_DIR:-$PWD}"
facts_file=".claude/spec-verify-facts.md"
lock_directory=".claude/.spec-verify-facts.lock"

# mkdir is atomic: parallel runs wait here, so two facts never get the same number.
lock_taken=false
for _ in $(seq 100); do
    mkdir "$lock_directory" 2>/dev/null && { lock_taken=true; break; }
    sleep 0.1
done
"$lock_taken" || { echo "lock $lock_directory held for 10 s; remove it if stale" >&2; exit 1; }
trap 'rmdir "$lock_directory"' EXIT

# A `|` inside a cell would split the table row.
escape_cell() { printf '%s' "$1" | tr '\n' ' ' | sed 's/|/\\|/g'; }

last_number="$(grep -oE '^\| F[0-9]+ ' "$facts_file" | grep -oE '[0-9]+' | sort -n | tail -1 || true)"
fact_id="F$(( ${last_number:-0} + 1 ))"

# A file saved without a trailing newline would glue the new row to the last one.
[[ -z "$(tail -c1 "$facts_file")" ]] || echo >> "$facts_file"
printf '| %s | %s | %s | %s | %s |\n' "$fact_id" "$(escape_cell "$1")" "$(escape_cell "$2")" \
    "$(escape_cell "$3")" "$(date +%F)" >> "$facts_file"

echo "$fact_id"
