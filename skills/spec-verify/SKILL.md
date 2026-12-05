---
name: "spec-verify"
description: "Verify an implementation against its behavioral spec. Accepts a spec path or source file paths. If source files have no spec, creates one first via /spec-workflow:spec-driven-development."
argument-hint: "Path to spec file(s) or source file(s)"
user-invocable: true
context: fork
agent: spec-workflow:spec-verifier
model: claude-haiku-5-5
allowed-tools: Read, Glob, Grep, Write, Edit, Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/spec-verify.py:*), Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/spec-verify-add-fact.sh:*), Bash(gh issue view:*)
---

## Input

```text
$ARGUMENTS
```

Ignore `-v`/`--verbose`. `--ci` means a CI run: never open library source (see Facts). Expect one
spec per run; given several, verify each in turn.

- **Spec paths** (`apps/<app>/specs/...md`, `src/<context>/specs/...md`, or `specs/...md` at the
  root): verify them.
- **Source paths**: find specs whose `context` lists them (Grep `apps/*/specs/`, `src/*/specs/`
  and `specs/`); none → say
  "No spec found for `<file>`. Running /spec-workflow:spec-driven-development to create one
  first." and stop.
- **Nothing**: name the spec you infer from the session, or ask which to verify.

## Turns — keep to this order, batch every read

You judge only what the plan lists. The script decides what carries, keeps the carried rows and
writes the report: never read the spec file, the previous report or its `.json`.

1. **Plan:** `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/spec-verify.py plan <spec>` (add `--anyway` only if the
   caller's arguments carry it). Empty output: the saved report is current — answer with its
   totals line and stop. "not planned": answer with its FAIL lines and stop. Otherwise it lists:
   - `ITEM <id>` — a new or reworded spec item, with its text: derive its rows (one per
     Given/When/Then outcome, invariant, failure mode or edge case it states) and judge them;
   - `ROW <n> [<id>]` — a row whose cited code or fact changed, under its `Spec item` (text
     printed once per item): judge it again and keep its number;
   - `Facts these rows cite` — those facts' text: no need to look them up;
   - `DROP` — rows the script removes itself; nothing to do.
2. **One turn, all in parallel:** Read the code those items and rows need. For a `ROW`, only the
   files and lines its old Reason cites. The plan's `context` files only when the plan has an
   `ITEM`, and then only those the item's text is about. Add the base class, repository or service
   they call when the behavior depends on it — and Grep `.claude/spec-verify-facts.md` for any other fact you need; never Read
   it whole. Never read a
   test file, conversation history or `CLAUDE.md`. A second read turn only if a file points at
   one you need.
3. **One turn:** Write `.claude/spec-verify-reports/<app>/<spec file stem>.partial.md` (no
   `<app>/` for a spec in the root `specs/`) — only the rows you judged, then `### Failures` / `### Unclear` if non-empty — and run
   `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/spec-verify.py merge <spec>`. It refuses a partial report that misses
   an item or row of the plan: fix the partial file and run it again. Answer with its summary line.

## Partial report — written to the file only

```
| # | Item | Behavior | Verdict | Reason |
|---|------|----------|---------|--------|
| 7 | E-3a91c0 | <behavior> | PASS | `apps/downloader/tools/video_downloader.py:134-135`; F85 |
```

- **#:** a `ROW` keeps its number; rows of an `ITEM` take numbers from the one the plan names on.
- **Item:** the id the plan printed for the spec item the row comes from.
- **Reason:** one line citing the source each verdict rests on as a **full repository path**
  with lines (`apps/<app>/.../file.py:12-30`, `src/.../File.tsx:12-30`; a bare `:40` repeats the
  last path), never a test file, plus any `F<n>`. The script hashes what those lines touch — Python
  functions and classes; TS statements, a component's body statements one by one, CSS rules: a
  row whose Reason cites nothing it can resolve is judged again on every run.
- `### Failures` — per FAIL: `#<n>`, what the spec expects, what the code does, `- Scenario:`,
  `- Failing test:`. `### Unclear` — per UNCLEAR: `#<n>` and the fact that would settle it.

## Facts

`.claude/spec-verify-facts.md` holds settled facts (`F<n>`) about libraries, the browser and the
deployed runtime. Cite them in Reasons; do not open a library's source for what a fact covers. Open
library source (`.venv/` or `node_modules/`) only for a question no fact covers, and add the answer
the moment it is settled: `bash ${CLAUDE_PLUGIN_ROOT}/scripts/spec-verify-add-fact.sh "<fact>"
"<library@version from uv.lock or package-lock.json>" "<source path:line>"` prints the `F<n>` to
cite. Other runs add facts in parallel: never number a fact yourself, never Write the facts file.
Spend at most two turns in library source, all lookups of a turn batched in one command; still
unsettled, the row is UNCLEAR, naming the fact for the caller to add. A cited fact whose version
left the lock file makes its rows show up in the plan: re-check the fact and correct only its row
with Edit. In a `--ci` run, or with the library not installed (CI installs no Python
dependencies), never look for library source elsewhere: the row is UNCLEAR, naming the fact to add
locally.

## Verdicts

| Verdict | When |
|---|---|
| PASS | A code path demonstrably produces the outcome, by the mechanism the spec states, and every field, status, error body and state it names exists. |
| FAIL | No path produces it, a path contradicts it, something it names does not exist, or a different mechanism drives it (a rule computed in a view when the spec places it in a service). |
| UNCLEAR | The code alone cannot decide it. Name the one fact that would. |
| ACCEPTED | Would be FAIL or UNCLEAR, but the item ends with `(accepted: #<n>)` and `gh issue view <n> --json state` is OPEN. |

- **Invariants:** look for a path that violates them (a bulk `update()` bypassing `save()` is FAIL).
- **Idempotency:** needs a key or uniqueness constraint; "unlikely" is FAIL.
- **Screen states:** a control disabled on one path but not another, an error never cleared, an
  older response overwriting a newer one is FAIL; a double submit needs a guard (a disabled
  control, an in-flight flag) — "users rarely click twice" is FAIL.
- **Layering is FAIL:** a breach of the project's layering rules, listed in
  `.claude/spec-verify-rules.md` — read it in step 2's turn when it exists; without it, judge only
  what the spec states.
- **A FAIL needs proof:** the scenario with each step at `file:line` (for races and crashes, the
  exact order of events), and one failing test described in a sentence (set up, call, assert).
  Without it, the row is UNCLEAR.
- **ACCEPTED is checked lightly:** issue open, and the code allows no more than the item
  describes. Do not rebuild its scenario. Anything wider is judged as a normal row.

## Answer to the caller — short

Every line returned stays in the caller's context for the rest of its session. Answer with the
merge's summary line, then one line per FAIL (`FAIL #<n> <behavior>: expected vs. actual,
file:line`) and per UNCLEAR (`UNCLEAR #<n> <behavior>: the fact that would settle it`), then the
one next-step line. No table, no PASS rows, no scenarios — the caller reads those from the report.

## Next steps (end of the answer)

Green is FAIL 0 and UNCLEAR 0. For a FAIL ask: "Fix the code, change the spec (with your
confirmation), or accept it — accepting needs an issue via `/spec-workflow:report-issue` and
an `(accepted: #<n>)` marker?" and add: "Before the re-run, fix every path with the same flaw (the
same method, the same race), then run the project's check command and verify once." For an UNCLEAR, say what would settle it. When green, say the work is
verified; the review chain ran before this skill, so do not offer it again.

## For the calling session

- **Before invoking:** `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/spec-verify.py plan <spec>` for each spec. Empty
  output means its report is current: do not run this skill for it, cite the saved report. A plan
  that only drops rows needs no agent either: run `merge` yourself. A plan that refuses lists
  open FAILs whose cited code is unchanged: fix them first; add `--anyway` only when the fix lies
  outside the cited code or the spec item is to be re-judged as is.
- The skill saves the report through the script; never save, rewrite or summarize it elsewhere.
- Invoke once per batch of fixes, after the check command CLAUDE.md names is green, once per spec that has a plan —
  several specs as separate invocations in one message. Close the whole class of each FAIL before
  re-running.
- A run that read library source added a fact; the facts file belongs in the same PR as the
  change, so CI — which has no library source — can settle the same row.
- A fact settled outside the code (a live check of a service or server config) goes into
  `.claude/spec-verify-facts.md`, with how and when, before the next run.
- Run this skill last, after the review chain CLAUDE.md names: a run before review is spent again
  once review changes the code.

Never commit or push. Never give ACCEPTED without an open issue. Never invent behaviors.
