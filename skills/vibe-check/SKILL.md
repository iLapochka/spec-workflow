---
name: "vibe-check"
description: "For a branch whose code was written before its spec (vibe-coded): grill the user without looking at the code, write the spec from the answers, change the code to match, then always run code review, ponytail review and spec-verify. Use when the user wants to check, clean up or finish a vibe-coded branch."
argument-hint: "What the branch is meant to do, or an issue number"
user-invocable: true
disable-model-invocation: true
---

## User Input

```text
$ARGUMENTS
```

The code on this branch is a draft; the user's answers are the source of truth. This is
`/spec-workflow:spec-driven-development` for code that already exists: where the two differ, this
skill wins.

## Step 1 — Show the brief, then be on the task's branch

Run `git branch --show-current` and `git status --short`. If the branch (`<type>/#<n>-...`) or
`$ARGUMENTS` names an issue, read it. Then, before any question, show the user in their language:

- **Task** — what the branch is meant to do, in one or two sentences.
- **Problem** — what is wrong or missing without it, and for whom.
- **Example** — one concrete case with realistic values: what the user does, what happens without
  this task, what should happen with it.

Take it only from the sources Step 2 allows, never from the code. Mark what you inferred as a guess;
the grilling settles it. If those sources don't say what the task is, ask that one question first,
then show the brief.

If the branch already names an issue, go on to Step 2. Otherwise follow Steps 1–3 of `/spec-workflow:start-task` to find or create the issue and work out
the branch name, with the user's yes. Then, **instead of its Step 4**, branch from where the code is,
so commits and uncommitted changes both come along: `git switch --no-track -c <branch>`. Never start
from `origin/dev` here: the vibe-coded commits would be left behind. If `<branch>` already exists,
stop and ask.

## Step 2 — Grill blind

Until the grilling is over, do not open source files, tests, the diff, commit contents or existing
specs, and send no sub-agent to do so. Allowed: `$ARGUMENTS`, the issue, the branch name,
`CLAUDE.md` and `.claude/rules/specs.md`.

If this session has already read or written the branch's code, say so and recommend running the skill
again after `/clear`; go on here only if the user prefers to.

Invoke the `grilling` skill with the Skill tool on what the branch is meant to do. One change to its
rules: do not look up facts in the code. When a question seems to need one, ask what the behavior
**should** be. Never say or hint what the code does now. Settle outcomes, failures, edge cases,
permissions and what is out of scope, until the user confirms a shared understanding.

## Step 3 — Write the spec from the answers

Follow Steps 2–5c of `/spec-workflow:spec-driven-development` (read
`${CLAUDE_PLUGIN_ROOT}/skills/spec-driven-development/SKILL.md`), except its Step 1c, already done
here: INDEX lookup, path, format, quality gate, clarifying, conflicts with other specs. Existing
specs may be read from here on. Differences:

- The behavior comes only from the answers. Source files are opened only to fill `context`, never
  to decide what a behavior is.
- An existing spec that contradicts an answer: show both and ask which holds.
- Skip its Step 6: the confirmed grilling is the go-ahead.

## Step 4 — Compare the code with the spec

Read the branch's whole change: `git diff $(git merge-base <integration branch> HEAD)`, plus the
untracked files from `git status --short`. The integration branch is the one Step 4 of `start-task`
defines, as `origin/<name>`. Read the surrounding code the behavior depends on too. Report:

| Spec item | Status | Where |
| --- | --- | --- |
| <behavior> | matches / differs / missing | `path:line` |

Below it, list **behavior in the change that no answer covers**. Ask about all of it in one round,
each with a recommended answer: keep (add it to the spec) or remove. Never remove it, and never add
it to the spec, without an answer.

## Step 5 — Change the code

If nothing differs, is missing or is to be removed, say so and go to Step 6.

Otherwise make the changes without asking again: the code moves to the spec, never the spec to the
code. Write the failing test first where `CLAUDE.md` puts tests. Leave code that already matches
alone.

Ask first only when a change would delete stored data, needs a migration, or breaks a public API.

## Step 6 — The chain: always, without asking

Run it even when Step 5 changed nothing. In this order:

1. **Check command** — the one `CLAUDE.md` names; green before going on.
2. **Code review** — invoke `code-review` on the branch's whole change, uncommitted and untracked
   files included. Fix the confirmed findings; say why each other one was dropped.
3. **Ponytail review** — invoke `ponytail:ponytail-review` on the same change. Show the findings and
   apply only those the user says yes to.
4. **Check command** again, green.
5. **Spec verify** — invoke `/spec-workflow:spec-verify` for every spec written or changed, and
   handle FAIL and UNCLEAR as Step 8.4 of `/spec-workflow:spec-driven-development` says, leaving out
   its merge of dev. Done only when every row is PASS or ACCEPTED.

A review fix that would contradict the spec is not applied: ask the user. If a skill of the chain or
the check command is not available, say which step was skipped; never pass over it silently.

## Step 7 — Report

The spec's path, what differed and was changed, what was kept or removed on the user's answer, and
the result of each step of the chain. Leave the working tree uncommitted.

## Guardrails

- **Never read the code before the grilling is confirmed.**
- **Never change the spec to match the code** without the user's answer.
- **Never skip the chain**, even when the code already matched.
- **Never run `git commit` or `git push`.**
