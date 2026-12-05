---
name: "report-issue"
description: "Draft a GitHub issue (bug, feature or question) with a clear title, description and label, and create it after the user confirms. Use whenever a bug, a spec mismatch or a missing feature is found — after /spec-workflow:spec-verify, during a review, or while working on something else."
argument-hint: "What was found, or a /spec-workflow:spec-verify report to turn into issues"
user-invocable: true
---

## User Input

```text
$ARGUMENTS
```

## When to use

Whenever you find something that is not fixed in the current task — a `/spec-workflow:spec-verify` FAIL or
UNCLEAR, a bug noticed in passing, a missing feature — **offer** an issue instead of leaving it in
chat. Do not fix it silently and do not drop it. One line is enough:

> "Found X. Create an issue for it?"

Never create an issue without the user's confirmation of the draft.

`gh` works on the repository of the project's `origin` remote; run it from the project root.

## Step 1 — Check for duplicates

```bash
gh issue list --state all --search "<keywords>" --limit 20
```

If an open issue already covers it, propose adding a comment there instead. If a closed one does,
link it in the new issue as related.

## Step 2 — Pick the label

The label carries the type. **Never** prefix the title with `BUG |`, `URGENT |` or similar.

| Label | When |
| --- | --- |
| `bug` | The code does something wrong: a race, data loss, wrong output, a `/spec-workflow:spec-verify` FAIL in code |
| `enhancement` | New behavior or a refactor: a feature, a mixin, moving a rule to a service |
| `question` | A decision is needed: spec vs code mismatch, UNCLEAR items, "should this field exist?" |
| `documentation` | Only a spec, CLAUDE.md or README needs to change |

Add exactly one priority label too, and say in one line of the draft why that one:

| Label | When |
| --- | --- |
| `P0` | Broken or exposed now in production: data loss, a security hole, a feature that does not work |
| `P1` | Blocks the next release or the current epic, or a security gap outside production |
| `P2` | Should be done: a real but bounded problem, a planned feature |
| `P3` | Nice to have: a rare edge case, a cosmetic flaw, an idea without a plan |

## Step 3 — Write the title

- English, plain, no trailing period.
- `<Area>: <what goes wrong, as the user sees it>` — the consequence, not the mechanism:
  `Browser agent: the same video can be published twice`, not `SUBMITTING missing from ACCEPTED_STATUSES`.
- Features start with a verb: `Add video trimming`, `Upload to TikTok`.
- Questions may end with `?`: `Remove SocialAccount.phone_number?`

## Step 4 — Write the description

Short. Every claim points at a file and line. Use these templates and drop any section with nothing
to say.

**bug**

```markdown
**Problem**
<What the code does, with `path/file.py:line`. When it happens.>

**Impact**
<What the user or the data suffers. One or two sentences.>

**Fix**
<The smallest change that removes the cause; name an existing pattern in the repo to copy if any.>

**Spec failing**
`<app>/<type>/<spec-name>` — <row or behavior name>

Related: #<n>
```

**enhancement**

```markdown
<One to three sentences: what it does and why.>

<Where in the code it lands, constraints from CLAUDE.md that apply — e.g. a new API must be
authenticated.>

Related: #<n>
```

**question** — several items: a checklist grouped by app with `### <app>` headings, each item
`- [ ] <what disagrees> (<path:line>)`, and one line on top saying what to decide for each.

When the finding came from `/spec-workflow:spec-verify`, end with:

```markdown
---
_Found by `/spec-workflow:spec-verify`, <YYYY-MM-DD>._
```

## Step 5 — Grouping

- One `bug` issue per independent root cause. The same cause failing several specs is **one**
  issue listing every spec.
- All spec-vs-code mismatches from one run: **one** `question` issue, checklist.
- All UNCLEAR items from one run: **one** `question` issue, checklist.

## Step 6 — Show the draft, then create

Show every draft (label, title, body) and wait for the user to confirm or edit. Then create:

```bash
gh issue create --label "<label>,<P0-P3>" --title "<title>" --body-file <file>
```

Write the body to a file in the scratchpad with the Write tool and pass `--body-file` — inline
`--body` breaks on quotes. If `gh` answers "Could not resolve to a Repository", the active account
has no access: run with `GH_TOKEN=$(gh auth token --user <account with access>)` (see
`gh auth status`) instead of switching the active account.

Report each created issue's number and link.

## Guardrails

- Never create, edit, close or comment on an issue without the user's confirmation.
- Never put secrets, cookies, tokens or personal data in an issue.
- Never invent a cause: if it is not traced to code, say so and use `question`.
- Creating an issue is the only remote write this skill allows — never commit, push or open a PR.
