# LabCast — Agent Working Rules

## Plan and tasks

- `master_plan.md` is the canonical project plan and architecture reference. Read it before any change.
- `master_tasks.md` is the live task tracker. Mark tasks complete only after verification passes.
- Before starting a task, read the relevant implementation plan under `planning/`.

## Tech stack

| Layer         | Tool            |
|---------------|-----------------|
| Application   | Django          |
| Database      | SQLite WAL mode |
| Media server  | LiveKit         |
| Reverse proxy | Caddy           |
| Deployment    | Docker Compose  |
| Python env    | uv              |

## Architecture constraints

- Django never carries video — media plane is LiveKit only.
- Custom User model is `accounts.User`. Set before the first migration; never change mid-project.
- SQLite WAL mode is already configured; do not change the journal mode.
- The LiveKit integration app is named `broadcast` (avoids import conflict with the `livekit` package).
- No Redis, no Django Channels unless a future phase proves they are required.

## Dependency policy — YAGNI, stdlib first, small diff wins

1. Does this need to exist? If the feature can be cut, cut it.
2. Can the stdlib or an already-installed package do it? Use that.
3. Is the smallest change that works acceptable? Ship it; do not future-proof.

No new dependency without a concrete, present requirement it uniquely satisfies.

## Code style

- SPDX header on every new file (Python, YAML, config, scripts, etc.):
  `# SPDX-FileCopyrightText: <year> <name> <email>`
  Each contributor adds their own copyright line. Example:
  `# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>`
  If a second contributor edits the file, they add a new line below.
- Comments state constraints the code cannot show — not what the next line does.
- Match the style of surrounding code.

## Python tooling — uv

```bash
uv add <package>        # add a dependency
uv run manage.py ...    # Django management commands
uv run pytest           # run tests
```

## Testing

- Every non-trivial model or view gets at least one test.
- Use pytest with pytest-django. Run via `uv run pytest`.
- Do not mark a task complete in `master_tasks.md` until tests pass.

## Research before implementing

Before starting any non-trivial task:

1. Use Context7 to fetch current docs for every library, framework, or SDK involved — even familiar ones like Django, LiveKit, or gunicorn. Always target the latest stable version.
2. Identify edge cases (auth failures, race conditions, empty inputs, permission boundaries, migration conflicts) and decide how each will be handled before writing a line of code.

## Pre-commit checks

Before every commit, run the check script and fix all issues it surfaces:

```bash
./check-before-commit
```

The script runs ruff, pyright, mypy, and pytest in order. A commit is only clean when all four pass.

## Commits

- Sign every commit: `git commit -S`.
- Commit only when a task is fully done, all checks pass, and migrations apply cleanly.
- Message format: `phase<N>: <short imperative description>`.
