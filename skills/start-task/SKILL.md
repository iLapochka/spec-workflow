---
name: "start-task"
description: "Before any new work: find the task's GitHub issue (or offer to create one), then switch to its branch, named the way this repo names branches, and only then start the spec."
argument-hint: "What the task is, or an issue number"
user-invocable: true
---

## User Input

```text
$ARGUMENTS
```

Every piece of work lives on its own issue's branch. Run this before `/spec-workflow:spec-driven-development`
whenever the current branch does not already name the task's issue.

GitHub access: if `gh` answers "Could not resolve to a Repository", the active account has no
access — prefix each `gh` call with `GH_TOKEN=$(gh auth token --user <account with access>)` (see
`gh auth status`) instead of switching the active account.

## Step 1 — Find the issue

- If `$ARGUMENTS` names an issue (`#15`, `15`), read it:
  `gh issue view <n> --json number,title,labels,state`.
- Otherwise search for one that already covers the task:
  `gh issue list --state open --search "<keywords>" --limit 10`.

## Step 2 — Ask before switching

**An issue covers the task:** ask, in one line, naming both:

> "Work on #<n> <title>? I'll switch to `<branch>`."

**No issue covers it:** ask:

> "No issue covers this. Create one with /spec-workflow:report-issue, then switch to its branch?"

On yes, run `/spec-workflow:report-issue` (it shows the draft and creates only on confirmation), then continue
with the new issue's number and title.

Never switch or create a branch without the user's yes.

## Step 3 — The branch name

`<type>/#<number>-<Issue-title>`, where:

- `<type>` is `bug` for an issue labelled `bug`, and `feature` for anything else;
- `<Issue-title>` is the issue title as written — case kept — with each space, and each character
  git refuses in a branch name (`?`, `:`, `~`, `^`, `*`, `[`, `\`), replaced by `-`.

Examples:

- `#15 Add video search and suggestions` → `feature/#15-Add-video-search-and-suggestions`
- `#77 Telegram: face-swapped and background-replaced videos arrive square` (bug) →
  `bug/#77-Telegram-face-swapped-and-background-replaced-videos-arrive-square`

## Step 4 — Switch

1. `git status --short`. If the working tree has changes, ask whether they belong to this task:
   yes → they move with the switch; no → stop and let the user decide what to do with them.
2. If the branch already exists locally: `git switch <branch>`. If only on `origin`:
   `git switch --track origin/<branch>`.
3. Otherwise create it from the latest integration branch — the one CLAUDE.md names, else the
   repository's default (`gh repo view --json defaultBranchRef`); `dev` below: `git fetch origin dev`,
   then `git switch --no-track -c <branch> origin/dev` — or, when the working tree's changes move
   with it, `git switch --no-track -c <branch>` from where they are. Never let the new branch track
   `dev`: a plain push would then land on `dev`. Its first push is `git push -u origin <branch>`.
4. Report the branch now checked out, and confirm `git status -sb` shows no `...origin/dev`.

## Step 5 — Hand over

Continue with `/spec-workflow:spec-driven-development` for the task. Read the issue's body as the starting
intent.

## Guardrails

- Never commit, push, or open a PR — creating and switching a local branch is all this skill does.
- Never switch branches with uncommitted changes the user has not placed.
- Never create an issue without `/spec-workflow:report-issue` and the user's confirmation of the draft.
