# spec-workflow

A Claude Code plugin for spec-first work: behavior is written down as a spec before it is coded,
the code is then checked against the spec, and every task and every found bug lives in a GitHub
issue and its own branch.

## Why

These skills, hooks and scripts used to be copied into each project's `.claude/`. A fix to one
copy never reached the others, and every project drifted. Here they live once: one change is one
edit, and every project that enables the plugin gets it on its next update.

The plugin holds only what is the same in every project. Each project keeps its own rules —
`CLAUDE.md`, its check command, its layers — and the plugin reads them from there.

## What it gives

| Command | What it does |
| --- | --- |
| `/spec-workflow:start-task` | Finds or creates the task's issue, then switches to its `<type>/#<n>-<Title>` branch |
| `/spec-workflow:spec-driven-development` | Grills the task, writes the behavioral spec, waits for a yes, then implements it |
| `/spec-workflow:vibe-check` | For a vibe-coded branch: shows the task, the problem and an example, grills without looking at the code, writes the spec, changes the code to match, then runs code review, ponytail review and spec-verify |
| `/spec-workflow:strict-vibe` | Fixes one issue, all issues or only bugs without the user: per issue, a fresh agent grills itself, opens a PR with every question, answer and why, writes the specs, then the code, and runs the review chain. `#11 #12 #13 parallel 3` works on three at once, each in its own git worktree; list `.env` and the like in the project's `.worktreeinclude` so they are copied there. Never merges |
| `/spec-workflow:spec-verify` | Checks the code against a spec, row by row: PASS, FAIL, UNCLEAR or ACCEPTED |
| `/spec-workflow:report-issue` | Drafts a bug, feature or question issue and creates it once you confirm |
| `/spec-workflow:grill-me`, `/spec-workflow:grilling` | Stress-tests a plan with rounds of questions, each with a recommended answer |

Hooks, on in every session of a project that enables the plugin:

- **block-git-write** — refuses `git commit`, `git push`, changing remotes, and a branch that would
  track `origin/<branch>`. The user commits and pushes. One exception: once the user types
  `/spec-workflow:strict-vibe`, **grant-git-write** lets that session commit and push, on a
  `feature/#<n>-` or `bug/#<n>-` branch only, never with force.
- **block-shell-file-writes** — refuses `sed -i`, redirects into source files and Python or Node
  one-liners that write files: edits go through Write/Edit, so the other hooks see them.
- **remind-claude-md** — before a source file (`.py`, `.ts`, `.tsx`, `.js`, `.mjs`, `.css`) is
  edited, puts the bullet list of `CLAUDE.md`'s `## Rules` section in front of Claude.
- **spec-staleness-check** — after a source file is edited, names every spec whose `context` lists
  it, with the `plan` command to see whether it needs verifying again.
- **file-size-check** — after an edit, runs the project's `code_quality/check_file_size.py` if it
  has one.

## How `/spec-workflow:spec-verify` stays cheap

A run judges only what changed. `scripts/spec-verify.py plan <spec>` compares the spec's items and
the code each earlier row cited (Python by `ast`; TS, TSX, JS and CSS by
`scripts/spec_verify_symbols.mjs` with the project's own Vite parser — so comments and formatting
do not count) with the last
report, and prints only new items and rows whose cited code or fact changed. Empty output: the
report is current, no agent starts. An open FAIL whose cited code has not changed refuses to plan,
so a known failure is fixed — with every path that shares it — before tokens are spent finding it
again; `--anyway` overrides that.

## What a project provides

```
CLAUDE.md                        # rules (## Rules bullets), the check command, the review chain
apps/<app>/specs/INDEX.md        # the lookup list of an app's specs
apps/<app>/specs/<type>/*.md     # specs; frontmatter `context:` lists the source files they cover
.claude/spec-verify-facts.md     # settled facts about libraries and the runtime (F<n>)
.claude/spec-verify-reports/     # reports and their hashes, written by the script
.claude/spec-verify-rules.md     # optional: the layering breaches spec-verify judges as FAIL
code_quality/check_file_size.py  # optional: the file size budget
```

Specs live under `apps/<app>/specs/` (a Django project), `src/<context>/specs/` (a DDD one) or in
one root `specs/<type>/<area>/` folder with `specs/INDEX.md` (a frontend). A report keeps its
spec's path under `specs/`, in `.claude/spec-verify-reports/<app>/` (no `<app>/` for the root
`specs/`), so two specs of one name in different types never share a report. Cited paths sit under `apps/`, `src/`, `core/`,
`docker_files/`, `docker/`, `scripts/`, `public/` and `.github/`. Another layout needs `CITED_PATH`
in `scripts/spec_verify_citations.py` widened.

A project whose conventions differ from the backend defaults of `/spec-workflow:spec-driven-development`
(spec types, the template, the quality gate) writes its own in `.claude/rules/specs.md`; the skill
reads it.

## Enable it in a project

For yourself only:

```
/plugin install spec-workflow --marketplace iLapochka/spec-workflow
```

For everyone on the project, in its `.claude/settings.json`, so teammates and cloud sessions get it
too:

```json
{
  "extraKnownMarketplaces": {
    "spec-workflow": {
      "source": { "source": "github", "repo": "iLapochka/spec-workflow" }
    }
  },
  "enabledPlugins": {
    "spec-workflow@spec-workflow": true
  }
}
```

Before the repository is on GitHub, or to try a change, point Claude Code at this folder instead:

```bash
claude --plugin-dir ~/Desktop/My/projects/plugins/spec-workflow
```

In CI, check this repository out next to the project and pass `--plugin-dir` to Claude.

## Requirements

`bash`, `jq`, `python3` (3.11 or newer), and `gh` signed in for the issue and branch skills. A
project with TS or CSS code also needs `node`, and `vite` installed in its `node_modules/`; without
Vite its scripts are hashed as whole files.

## Tests

```bash
python3 -m unittest discover -s tests
```
