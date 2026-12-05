---
name: "spec-driven-development"
description: "Spec-first workflow: write the behavioral specification before touching any code."
argument-hint: "Describe the service, endpoint, business rule, or flow you want to build or change"
user-invocable: true
---

## User Input

```text
$ARGUMENTS
```

## Step 0 — Be on the task's branch

Run `git branch --show-current`. Unless it already names this task's issue (`<type>/#<n>-...`), run
`/spec-workflow:start-task` first: it finds or creates the issue and switches to its branch, with the user's yes
at each step. Write no spec on the integration branch or on another task's branch.

## Step 1 — Understand intent

Use `$ARGUMENTS` if the intent is clear. Otherwise, infer from the session context — which app or
service has been discussed, which files are open, what was last changed. State your
inference:

> "Inferred from session: [one-sentence summary]. Let me know if that's wrong."

If neither arguments nor context yield a clear subject, ask:

> "What do you want to build or change?"

Do not proceed without a clear subject.

## Step 1b — Scope check (this repo owns the business rules)

**The project's conventions win.** The placement, spec types, paths, template and quality gate in
this skill fit a backend that owns its business rules. A project that sets its own — in the Specs
section of `CLAUDE.md`, or in `.claude/rules/specs.md` (read it now when it exists) — follows those
wherever they differ. A frontend, for one, leaves every business rule to its backend, keeps its
specs in a root `specs/<type>/<area>/` folder with one `specs/INDEX.md`, and has `component` specs.

Otherwise, this repository is the **system of record**. Every business decision — validation, permissions,
workflow state, computed values — is decided here and returned to clients as a result.

Before writing the spec, check where the behavior belongs:

- A rule, calculation, or invariant → a **service** (spec type `unit`).
- Data access, constraints, ordering, replica reads → a **repository** (spec type `unit`, or
  `integration` when it only shows up against a real database).
- The request/response shape and error surface a client depends on → **contract**.
- A journey spanning several services or tasks → **flow**.

If the request would put a business rule in a view, a Celery task, or a repository, **stop and say
so**: the rule belongs in a service, and the view only maps input and output.

## Step 1c — Grill before writing

Invoke the `grilling` skill with the Skill tool on the intent from Step 1 and the placement from
Step 1b. Settle every open decision of the behavior — outcomes, failures, edge cases, what is out
of scope — and write nothing until the user confirms a shared understanding. The answers are the
spec's starting intent; Step 5b then only covers what the written text still leaves open.

## Step 2 — Read the app's INDEX.md

Specs live inside the app they describe. Work out which app the behavior belongs to (the packages
under `apps/`), then check if `apps/<app>/specs/INDEX.md` exists. If it does, read it. A project
that keeps its packages under `src/` (a bounded context per package) uses `src/<context>/` wherever
this skill says `apps/<app>/`; follow the INDEX format that project's existing indexes use. A
project with one root `specs/` folder reads `specs/INDEX.md`.

Never glob or grep a specs directory to find a spec — the index is the lookup mechanism.

Scan for any existing spec whose name or description semantically overlaps with the current request.
If a match is found:

- Note its file path
- Plan to **update** that spec rather than create a new one
- Inform the user: "Found an existing spec at `<path>` — I'll update it rather than create a duplicate."

## Step 3 — Classify and choose file path

### Spec type

| Type        | When to use                                                                                       |
| ----------- | ------------------------------------------------------------------------------------------------- |
| unit        | Behavior of one service or repository in isolation — its dependencies mocked                      |
| integration | Behavior that only shows up across layers: a repository against a real database, a Celery task, a migration |
| contract    | What a client may rely on from an endpoint: request shape, response shape, status codes, error bodies |
| flow        | A business journey across several services or tasks — sign-up to first result, request to delivery  |

The type determines the subdirectory inside the app:

```
apps/<app>/specs/
├── INDEX.md
├── unit/<behavior-name>.md
├── integration/<behavior-name>.md
├── contract/<behavior-name>.md
└── flow/<behavior-name>.md
```

### Path rules

**New spec:**

- Path: `apps/<app>/specs/<type>/<behavior-name>.md`
- `<app>`: the package under `apps/` the behavior belongs to, e.g. `references`, `utils`
- `<type>`: one of `unit`, `integration`, `contract`, `flow`
- `<behavior-name>`: kebab-case describing the **behavior**, not source files — e.g.
  `account-archiving-rules`, not `AccountService.py`

**Existing spec:** reuse its current path.

## Step 4 — Write or update the spec

### Format

```markdown
---
type: unit | integration | contract | flow
name: <Human-readable name>
context:
  - apps/accounts/models.py
  - apps/accounts/servic_layer/accounts.py
created: YYYY-MM-DD
---

## Purpose

One or two sentences: what behavior this spec describes and why it matters.

## Behaviors

### <Behavior Name>

- **Given** <precondition — e.g. "an account with no active subscription">
- **When** <action or trigger — e.g. "a quote is requested for a closed listing">
- **Then** <observable outcome — what is returned, persisted, published, or rejected>
- **Why** <optional — the rationale when the correct behavior is not obvious>

### <Invariant Name>

<Plain assertion describing a property that must always hold.>

## Invariants

- <Property the aggregate enforces at all times, regardless of the path taken to it.>

## Failure Modes

- <What happens when a dependency is unavailable, a conflict occurs, or input is invalid — including
  the status code and error body for a contract spec.>

## Edge Cases

- <Edge case and expected outcome>

## Out of Scope

- <What this spec intentionally does not cover>
```

### Format guidance

- Use **Given/When/Then** for stateful behaviors with clear preconditions and transitions.
- Use **plain assertions** for invariants and always-true properties — e.g. "An archived record is
  never returned by a default listing, whatever filters are applied".
- Add **Why** when the correct behavior would surprise a developer reading only the happy path.
- `context` lists the source files this spec relates to — never test files, which `/spec-workflow:spec-verify`
  does not read. Omit the field entirely if not applicable.
- **State observable behavior, not implementation.** Describe what is returned, persisted, published,
  or refused — never class names, method names, SQL, model fields, or library APIs.
- Cover the states a service actually has: success, invalid input, conflicting state, missing
  record, unauthorized, dependency unavailable, and — where money or external effects are involved —
  **repeated delivery** (is it idempotent?).
- For a `contract` spec, describe the exchange in behavioral terms: which fields a client may rely
  on, which are optional, what each failure returns. Not the view or the serializer.
- **Money, time, and identity** get explicit treatment: currency and rounding, timezone and
  expiry boundaries, who is allowed to see or change the record.
- **A rule already specified elsewhere is referenced, never restated.** Name the spec that owns it
  (`unit/one-time-code.md`) and state only what differs here; a rule shared by several specs gets
  its own spec. A restated rule means one change edits every copy and re-verifies every spec.
  But a verified item never rests on the reference alone: `/spec-workflow:spec-verify` reads no
  other spec, so "as `<spec>` says" is UNCLEAR. Keep the item's own outcome in it, in a few words
  ("fails with an error; the account is unchanged"), and the reference for the rest.

### Granularity

One spec file covers **one cohesive behavior area**: one service's rules, one repository, one
endpoint contract, or one journey. Use separate `###` blocks for distinct behaviors within that area.

Create a **separate spec file** when behaviors belong to a different app or share no
preconditions.

If a spec grows past ~15 behavior blocks, it's probably two specs. Split by sub-domain or with
numbers (e.g. `account-rules-1`).

### Quality gate

Before writing the file, verify each of these. If any fails, revise before saving:

1. Every behavior is stated in terms of **observable outcomes** — what is returned, persisted,
   published, or refused.
2. No framework, ORM, library, class, method, or column names appear in the spec body.
3. Every Given/When/Then is independently testable with the repository mocked (for `unit`).
4. Business rules are specified as **service** behavior, never as view or repository behavior.
5. Every write path states whether it is **idempotent**, and under which key.
6. Failure modes cover at least: invalid input, missing record, conflicting state, unauthorized
   access, and dependency unavailable. For a `contract` spec each one names a status code.
7. Edge cases cover boundary values (zero, empty, maximum), concurrency where two callers race, and
   previously fixed bugs — explaining *why* the correct behavior is necessary, not how it was fixed.
8. Out of Scope explicitly states what this spec excludes.
9. **A risk is stated as a risk, never as a guarantee.** Where the code accepts a failure it does
   not guard against (a lost lock, a crash between two writes, an outside service's behavior),
   the spec says what *may* happen and why it is accepted. It never promises an outcome the code
   cannot hold in that case. A guarantee is written only when a code path enforces it.

If a check fails, note which one and fix it. Do not skip silently.

### Updating an existing spec

- Merge new behaviors into `## Behaviors` (add new `###` blocks; do not remove existing ones)
- Extend `## Edge Cases` and `## Failure Modes` with new cases
- Revise `## Out of Scope` if the boundary changed
- If the current implementation has **diverged** from existing behaviors, **stop and ask the user**:
  > "Note: behavior X in this spec doesn't match current implementation. Should I update the spec to
  > match the code, or treat the spec as the source of truth and flag the code as non-conformant?"

  **Do not update existing specs to match the code without explicit user confirmation.** The spec is
  the source of truth until the user says otherwise.
- Do not change `created` or `name` frontmatter

## Step 5 — Update the app's INDEX.md

If `apps/<app>/specs/INDEX.md` does not exist, create it with an `# <App> Specs Index` heading.

The index is a nested numbered list mirroring the app's specs tree. Each leaf entry is the spec's
kebab-case name followed by a short description (~10 words max).

```markdown
# Accounts Specs Index

1. unit
   1. password-policy — What the service accepts as a password and why
2. integration
   1. account-persistence — Account round-trips through the repository unchanged
3. contract
   1. auth-api — Sign-in exchange, token lifetimes, and error bodies
4. flow
   1. sign-up-to-first-login — From registration through the first authenticated call
```

**New spec:** add the entry under the correct type, creating the type item if needed. Keep items
alphabetically sorted within each level.

**Existing spec:** update the description if the scope changed.

Keep the index in step with the tree — it is the only lookup mechanism for specs.

## Step 5b — Clarify what the code cannot settle

Before asking for confirmation, list every item in the new or changed spec text that a later
`/spec-workflow:spec-verify` could not settle by reading this repo's code:

- behavior of an outside service or library at runtime (what a site answers, what a library
  raises);
- concurrency and crash windows: two callers racing, a worker killed between two writes, a lost
  lock — and what the spec promises then;
- a case the spec leaves open: "is this an error?", "what does the user see?", "does an empty
  change count as a change?".

For each item, either rewrite it so the code can settle it (state the outcome the code enforces,
or state it as an accepted risk per quality check 9), or ask the user. Put the questions to the user
in one message, each with a recommended answer. Do not ask about anything the code or the spec
already decides. If the list is empty, say so in one line.

## Step 5c — Check the spec against the app's other specs

Read the other specs listed in the app's `INDEX.md` whose `context` shares a file with this one —
their text only, not the code. Look for:

- one spec promising what another rules out (a guarantee here, an accepted loss there);
- the same case described with different outcomes;
- a term used with two meanings.

Fix a contradiction in the spec being written; if the fix belongs in the other spec, show the
change and ask the user before making it. Report "no conflicts with <specs read>" or the list of
what was fixed.

## Step 6 — Confirm before implementing

```
Spec written: apps/<app>/specs/<type>/<behavior>.md  [new | updated]
INDEX.md: [created | updated]
Clarified: <n items rewritten, m answered by the user | nothing open>
Checked against: <other specs read> — <no conflicts | n fixed>

Ready to implement? Reply "yes" to proceed, or give feedback to revise the spec first.
```

Do **not** write implementation code until the user confirms.

## Step 7 — Implement

Once the user replies "yes", implement. Do not run `/spec-workflow:spec-verify` before the code exists: with
nothing to carry over it is a full run whose FAILs are known in advance. The failing tests below
are the RED check.

Write the implementation needed to make the spec's behaviors pass. Follow every rule in `CLAUDE.md`
— its layers, base classes and where settings live.

Write the tests first where `CLAUDE.md` puts them and see them fail: unit tests with the repository
mocked, and an integration test only where the spec type says so. If they all pass before any
code is written, the spec may describe existing behavior — ask the user whether to tighten it or
keep it as a retro-spec.

Only implement what the spec requires. Do not add behavior the spec does not describe.

## Step 8 — Checks, review, then verify the spec is GREEN

After implementation, in this order — `/spec-workflow:spec-verify` runs last, so review fixes are verified once:

1. Run the project's full check — the command `CLAUDE.md` names (the check command below). All
   must pass. If a target it runs is missing, say so explicitly instead of skipping it silently.
2. If the change touches the schema, generate the migration the way `CLAUDE.md` says, **read
   it**, and confirm it does what the spec implies before applying it.
3. **Ask the user before the review chain — every time, never skip the question.** Once the check
   command is green, stop and ask (with `AskUserQuestion`) whether to run the review chain from
   `CLAUDE.md` now: review → ponytail review → spec-verify → merge dev. On yes, run it; on no,
   report the work as checked but unreviewed and stop. Then the chain: review → fix the confirmed
   findings, say why each other one was dropped → the check command green → any further review
   step it names, its findings reported, applied only on the user's yes, then the check command
   green again.
4. Run `/spec-workflow:spec-verify` against the spec, now that the code will not change again.
   - The skill saves its own report and starts the next run from it; do not save or summarize it
     yourself. One invocation per spec, all sent in one message so they run in parallel and
     each prompt stays under 100k tokens.
   - Before running, `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/spec-verify.py plan <spec>` for each spec: empty
     output means its saved report is current — leave that spec out (cite the report).
   - Re-run once per batch of fixes, not after each one: fix every FAIL and UNCLEAR of the run,
     and the class each belongs to (below), then verify again.
   - The spec is green only at **FAIL: 0 and UNCLEAR: 0** — every row PASS or ACCEPTED.
   - Any FAIL → first write the failing test the report names and run it. Red: the FAIL is real —
     fix it. Green: the FAIL was wrong — keep the test, and name it to the next run as the reason
     the FAIL does not hold. Do **not** present the work as done while FAILs remain.
   - An UNCLEAR that a live check settles (a running service, server configuration): run the
     check, then add the fact to `.claude/spec-verify-facts.md` before re-running.
   - Fix the class, not the point: when a FAIL is one instance of a kind (a row deleted mid-way, a
     crash between two writes, a stale read), walk every step of the flow for that kind and close
     them all before re-running.
   - After the spec is green, finish with step 5 of the review chain in `CLAUDE.md`: update dev
     and merge it into the branch, uncommitted, resolving any conflict yourself.
   - Any UNCLEAR → resolve it: read the files that decide it, or make the spec item precise enough
     to verify, and re-run. Ask the user only about what still cannot be decided.
   - A FAIL or UNCLEAR the user agrees to leave is **accepted**, never just left: create its issue
     with `/spec-workflow:report-issue`, add `(accepted: #<n>)` to the end of that spec item, and re-run — it then
     reads ACCEPTED. No issue, no acceptance.
   - A fix for a FAIL is code: the check command green before the re-run; no second review chain.
5. **Do not commit and do not push.** Report what changed and leave the working tree to the user.

---

## Guardrails

- **Never write implementation code before the spec file exists on disk.**
- **Never include implementation details** in the spec body.
- **Never specify a business rule as view or repository behavior** — it belongs in a service.
- **Never skip the INDEX.md update.**
- **Never create a duplicate spec.** If a match exists, update it.
- **Never update a spec to match the code without user confirmation.** If a mismatch is detected,
  stop and ask. The spec is the source of truth.
- **Never present work as done while spec-verify reports any FAIL or UNCLEAR, or before
  the check command passes.** An accepted item must link its issue: `(accepted: #<n>)`.
- **Never end a coding turn without asking whether to run the review chain** (Step 8.3).
- **Never run `git commit` or `git push`.**

---

## Special Cases

**Retro-speccing from existing code:**
If the user points to an existing service or endpoint, read it, infer behaviors in pure behavioral
terms, and write a spec. Do not copy code into the spec.

**Updating a file with an existing unit spec:**
Expand or revise the spec so it still reflects the **entire behavior** of that service or repository
after the change. Do not append a narrow block that only describes the new diff.

**Schema-only change (migration, index, column type):**
Spec it as `integration`, with behaviors phrased as what the data guarantees — uniqueness, ordering,
retention, what happens to existing rows on upgrade and on downgrade. Do not spec DDL.

**The app has no `specs/` directory yet:**
Create `apps/<app>/specs/<type>/` implicitly when writing the first spec file.

**User asks to skip:**
Offer a minimal spec — Purpose + one Given/When/Then. If they decline, proceed without a spec.
