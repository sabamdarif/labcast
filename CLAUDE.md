# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## PROJECT NAME

LabCast: a browser-only classroom screen-broadcasting system for a college LAN.
One teacher shares a screen, student browsers watch live. Django is
the control plane, LiveKit is the media plane, Caddy is the single entry point.

### Hard requirements

These are not preferences. A change that breaks one of them is wrong even if it
works:

- **Django never carries video.** Signaling is proxied through Caddy, media goes
  browser to LiveKit directly. Nothing video-shaped passes through a Django view.
- **One public host.** Pages and the LiveKit signaling WebSocket share the same
  origin, with signaling at `/livekit`. Anything the browser connects to must be
  derivable from the request's `Host` header.
- **Students are not Django users.** A student is a roster row plus a Django
  session. The display name always comes from the roster, never from input.
- **Assets are served locally.** The classroom LAN has no internet during class,
  so JS/CSS/fonts are vendored under `backend/static/` (see `scripts/`) rather
  than pulled from a CDN at runtime. `templates/base.html` still links Google
  Fonts; it degrades to system fonts offline.
- **High student concurrency.** Any per-student periodic HTTP work has to
  survive large concurrent cohorts (roster polling, TURN credential fetch).
- **No hardcoded environment fallbacks.** Never hardcode fallback values (such as
  `127.0.0.1` or default URLs) for configuration. Always read from the
  environment or fail fast with a clear error when a required variable is missing.

## How to Work Here

### Output style

No narration: don't explain what you're checking or why. No reasoning trace,
no tool-call list. Work silently: speak only for a blocking question or a
finding the user genuinely needs to know, in a 1-2 line status, e.g.:
`tasks 1-5 (engine) done, tasks 6-13 (commands, tests, frontend) remain.`

Never use an em dash (or `--` standing in for one) in a sentence, anywhere:
replies, comments, commit messages, docs. A comma, a colon, parentheses or two
sentences always say it.

No AI tells, anywhere the same: plain words (use, not utilize/leverage; is/has,
not serves as/boasts/features), name the mechanism or the number not a feeling,
active voice, and no "not just X but Y", rule-of-three, or metaphor nouns.

### Before implementing a feature

For anything past a small fix, switch to plan mode before writing code.
Research how this is typically solved, specifically the idiomatic way in
this project's language, not just the generic pattern that shows up first.
Once a candidate solution turns up, don't take it on faith: ask why it's
actually the best fit, whether a better option exists, and what could go
wrong with it given this project's specific constraints. Only start
implementing once it survives that scrutiny.

Plan history is not kept in the repo; past phase plans and summaries were
removed. Never cite a gitignored file from a code comment; cite only committed
docs.

### YAGNI

Default to the laziest solution that actually works, and write nothing that is
not needed. This governs code, comments and commit messages alike.

Stop at the first rung that holds:

1. does this need to exist at all (skip speculative work);
2. does this repo already have a helper or pattern for it;
3. does the stdlib do it;
4. can it be one line;
5. only then, the minimum new code.

No unrequested abstractions: no interface for one implementation, no config
option for a value that never changes, no scaffolding "for later". Write it
when there is a reason to, not because the shape of the file suggests it.

If it takes a paragraph to justify, do not do it. A workaround that needs a
long explanation to look acceptable is the wrong workaround, so fix the code
instead. The length of the justification is the signal.

Never skimp on: input validation at trust boundaries, error handling that
prevents data loss, security, or anything explicitly requested. Being lazy is
about not adding; it is never about dropping a check.

#### Third-party modules

Don't let this ladder tip into reinventing a wheel. Reach for a well-maintained
third-party module over hand-rolling or stretching the stdlib when either
holds:

- the stdlib can technically do it, but not performantly enough for what
  this needs;
- doing it yourself would take enough work that you'd effectively end up
  building your own version of the module.

Only pick a module that is actively maintained and reasonably current. An
abandoned or stale package is worse than writing the code yourself, no
matter how much it would save today. Check current documentation (for
example via Context7 MCP, or the module's own docs) for its real current
API before writing against it, rather than trusting memory.

#### Comments

Before writing a comment, check it against all four:

- A comment exists to save the next contributor time, so keep it short and
  plain.
- Does the code already say this? -> don't write it.
- Am I describing a change I just made? -> that belongs in the commit, not here.
- Would a future reader (human or agent) get this wrong without a note?
  -> only if yes, write it.

One line, two at most, atop the function or class. Never inline. A comment
that fails this check gets deleted, not kept "just in case."

#### Commit messages

Before writing a body, check it against all three:

- Does the subject line alone already say it? -> stop, no body.
- Am I about to list the diff bullet-by-bullet? -> stop, that's not a body.
- Am I recapping reasoning that already lives in a comment or this file?
  -> cut it.

Only write a body if the subject truly can't carry the why. More than 2-3
sentences means the commit is too big or the message is padded: split the
commit, don't pad the message.

Commits follow [Conventional Commits](https://www.conventionalcommits.org):
`type(scope): subject`, e.g. `fix(auth): ...`, `feat(export): ...`,
`test(e2e): ...`. Pick the type from what the commit does (`fix`, `feat`,
`test`, `refactor`, `docs`, `chore`) and the scope from the subsystem touched.
A bare `scope: subject` with no type is not acceptable.

#### This file

Same rules apply here too, and it is loaded into every request, so a line
that does not change what an agent does is pure cost. Record the invariant,
not the bug that taught it: why one commit did what it did belongs in that
commit, and why a line is the way it is belongs on the line. Each rule lives
in exactly one section; reference it from elsewhere rather than restating it,
so a change updates one place, not several.

### On long sessions

This file doesn't decay with turn count, and it doesn't come out of a
compaction any weaker than it went in. If anything you recall from earlier
in this session conflicts with what's written here, this file wins, not your
summary of your own past behavior. Before writing a comment, a commit
message, or picking a solution, re-check against the rule itself, not
against what you remember doing a few turns ago.

### Coding rules

- Don't write monolithic code; the codebase should be modular and structured,
  but don't just start making everything modular. Codebases are made modular
  so it's easy to maintain and find any relevant section fast. It's not to
  make a giant mess of thousands of files that utterly confuses the devs.
- Be careful with unrequested destructive actions (deletions, force-pushes, overwrites).
- Keep comments in sync with the code they sit on; a stale comment is worse than none.
- When referencing anything in comments or commits, make sure the thing you
  are referencing is valid in a way other users/contributors seeing it on
  their own system can understand and access: don't reference anything that
  only exists on your system or is only accessible to you.
- License header on every file: an SPDX line, a copyright line, then a short
  module docstring, a handful of lines stating what the file owns and any
  real invariant. Never a paragraph. If a file's own doc keeps growing past
  that, the excess belongs as a note at the specific lines it concerns, not
  stacked into the header.
- Fix a wrong header whenever you are in the file, even where your change
  did not touch what it got wrong. Reading enough of a file to change it is
  the only thing that catches a header that has drifted, so a stale line
  found there is repaired there, not left for a commit that happens to need it.
- Tests: focused, not slop. Skip smoke/regression tests that only confirm a deletion.
- Indentation always follows `.editorconfig` (4 spaces, 2 for YAML/JSON/HTML/JS).

### Copyright headers

A new file gets a copyright line for whoever is authoring it this session
(for example from `git config user.name`, ask if it's unset), the license
line, then at most a few lines saying what the file owns and any real
invariant. Never copy the name from another file, and never let that doc
grow into a paragraph: the excess belongs as a note at the lines it concerns.

When editing an existing file the test is originality of the change, not its
size. Read the current header first, then apply:

- Trivial, no header change: typos, whitespace, formatting or lint fixes,
  renames with no logic change, comment-only edits, reordered imports. A large
  diff of these stays trivial.
- Substantive, header changes: any change to logic, behavior, a fix, or a new
  check or feature, even a single line.
    - Already listed and the current year falls inside their range: no change.
    - Already listed, current year outside it: extend the range, so `2026 Alice`
      becomes `2026-2027 Alice`. Don't duplicate.
    - Not listed yet: append a line below the existing ones, in contribution
      order. Never replace or reorder what's there.

Fix a wrong header whenever you are in a file, including where your change did
not touch what it got wrong.

### Build, test, lint

Everything below runs from `backend/` with `uv` (Python 3.13+, Django 6.1,
SQLite in WAL mode). Run all of it before committing:

```bash
# from the repo root: ruff, pyright, mypy, pytest in that order, stops on first failure
./check-before-commit.py

# or individually, from backend/
uv run ruff check .                 # line length 100, py313 target, rules E,F,W,I,UP
uv run pyright .                    # basic mode
uv run mypy .                       # django-stubs plugin, strict = false
uv run pytest                       # DJANGO_SETTINGS_MODULE=config.settings
uv run pytest tests/test_phase8.py                       # one file
uv run pytest tests/test_phase8.py::test_student_token_cannot_publish  # one test
uv run pytest -k "roster"           # by name

uv add <package>                    # dependencies, then commit uv.lock
uv run manage.py makemigrations     # migrations are applied on start in both run modes
```

`tests/conftest.py` sets `SECURE_SSL_REDIRECT = False` for every test, because
the test client speaks plain HTTP to Django while Caddy does TLS in production.
A test that asserts redirect behavior has to set the flag back itself.

CI (`.github/workflows/ci.yml`) runs the same four checks on pushes and PRs to
`main`, with `working-directory: backend`. A green local run is the gate.

## What Is Already Documented

`README.md` is the user-facing reference and the source of truth for anything
a user can see: setup, the two run modes, make-style workflows, routes,
teacher/student flows, tunnel + TURN testing, security model. Read it there
instead of re-deriving it, and update it in the same change when behaviour
moves. Two stale spots in it today: it documents a `Makefile` that does not
exist (the entry point is `./labcast`), and it calls the check script
`./check-before-commit` (the file is `check-before-commit.py`).

What belongs here instead of the README is internal: things a contributor
needs that a user does not.

- `./labcast` native mode state lives in `.labcast/` (gitignored), with its own
  venv and generated `Caddyfile` and `livekit.yaml` copies. The Docker build
  populates `backend/.venv` as root, so sharing one venv breaks whichever mode
  runs second.
- Two separate SQLite files by design: Docker uses the `data` volume at
  `/data/labcast.db`, native mode uses `backend/data/labcast.db`. Two writers on
  one file corrupt it; copy the file with the other mode stopped.
- `skills-lock.json` and `.agents/skills/` are tooling assets from an external
  skills repo, unrelated to the Django app.

## Architecture

```
browser ──HTTPS/WS──> caddy ──/livekit──> livekit-server   (media + signaling)
                        └────everything else────> django (gunicorn) ──> sqlite
```

Django issues LiveKit JWTs and closes attendance rows; LiveKit never calls back
into Django (no webhooks). A class stops when a teacher presses Stop, and that
view disconnects every student through the LiveKit API.

### Launcher configuration

`scripts/setup.sh` writes the setup marker into the env file after dependency
checks and production service registration succeed. Production uses
`compose.production.yml` under `labcast.service`. Docker LAN testing uses
`docker-compose.yml`. Native testing uses `.env.local` and runs Caddy,
LiveKit, and Django as detached processes. Keep local and production env
files independent so a native run cannot load production credentials.

- `caddy/Caddyfile`: three listeners (LAN http, LAN https, tunnel). Only the
  tunnel listener sets `trusted_proxies`, because on the LAN a student could
  otherwise spoof `X-Forwarded-Proto`. `/livekit*` uses `handle_path` so the
  prefix is stripped; LiveKit serves `/rtc`, and an unstripped path 404s the
  WebSocket handshake.
- `livekit/config/livekit.yaml`: `rtc.node_ip` is the address clients use for
  media and LiveKit does not expand env vars in this file, so `./labcast check`
  rewrites this literal and `LIVEKIT_NODE_IP` in `.env` from the detected
  interface in Docker LAN mode. `NODE_IP=<ip>` pins it. Native mode generates
  its own copy under `.labcast/`. Production passes the IP through Compose.
- Both files are single-file bind mounts Docker pins to an inode, so an editor
  that writes-and-renames leaves the container on the old copy. `./labcast up`
  compares host and container inodes and recreates the affected service.

### Control plane

- `backend/accounts/`: `User` (`is_teacher` flag; students are never Users),
  `TeacherRequiredMixin`, the unified student/teacher login view, and the
  dashboard. Management command `add_teacher` is the only account-creation path
  (no Django admin, it is not installed).
- `backend/classes/`: `Batch` (a cohort) owns `BatchStudent` rows (the roster)
  and its `LabClass` rows. `LabClass.code` is the public 6-digit id, generated in
  `save()`; `room_id` is the internal LiveKit room name. Lifecycle is
  `PENDING -> ACTIVE -> ENDED`, one ACTIVE class per teacher, no restart.
  `classes/roster.py` parses roster CSV as a pure function over bytes so it can
  be tested without a request; `classes/batch_views.py` holds the roster, ban and
  unban views.
- `backend/attendance/`: one `Attendance` row per student per class. Presence is
  `left_at IS NULL`, so the live roster is that filter and there is no status
  column. `name` and `roll_number` are copied at join time on purpose: the row
  records who was in the room that day even if the roster changes later.
- `backend/security/`: `BannedRoll` scoped per batch, plus `SecurityEvent` and
  `log_event()`. Banning is keyed on roll number, never on a device.
- `backend/broadcast/`: the only place that talks to LiveKit. `token.py` builds
  teacher (publish + subscribe) and student (subscribe only, enforced by grant)
  JWTs, derives the browser WebSocket URL from the request host, and removes
  participants on kick/stop. `turn.py` fetches Cloudflare TURN credentials,
  memoised in Django's cache with a failure backoff so concurrent student joins do
  not trigger a flood of outbound calls. `models.py` is intentionally empty; the app is
  named `broadcast` because `livekit` clashes with the pip package.

### Student identity, end to end

1. `JoinByCodeView` (landing form) or `ClassJoinView.post` takes class code plus
   roll number, checks the roll on the batch roster, checks `BannedRoll`, and
   creates or reuses an open `Attendance` row.
2. The session key `labcast_student` stores `{class, attendance_id}`;
   `_current_student` re-checks it against the DB on every request.
3. `student_identity(attendance)` returns `student-<attendance.pk>`, and that
   exact string is both the LiveKit identity in the issued token and the identity
   the kick paths disconnect. If the two drift, kicking silently fails.
4. `ClassJoinView` renders one of four states (`pending`, `ended`, `joined`,
   `joinable`) and only the `joined` state gets a token and ICE servers.

### Frontend

Server-rendered Django templates (`backend/templates/`, plus
`accounts/templates/accounts/login.html`) with small vanilla scripts in
`backend/static/js/`: `teacher.js` publishes the screen and reports viewer count,
`student.js` subscribes, polls `/classes/<code>/status/` every 3 s and reloads on
`ENDED`, `landing.js` drives the login role tabs. `livekit-client.umd.min.js` is
vendored by `scripts/helpers/download_livekit_client.py` and must exist or both media
pages fail with `LivekitClient is not defined`. Icons are a 3.5 KB subsetted
Nerd Font (`static/css/icons.css`, `scripts/helpers/download_icons.py`), not Font Awesome.

### Route map

`config/urls.py` mounts `accounts/`, `dashboard/` (from
`accounts/dashboard_urls.py`, which delegates batch work to
`classes/batch_views.py`), then `classes/urls.py` and `broadcast/urls.py` at the
root. Class codes are matched as `<code>` and also as bare numeric paths
(`/<code>/`, `/<code>/leave/`) for link compatibility. `RootRedirectView` sends
`/` to the dashboard for signed-in teachers. The full user-facing table is in
`README.md`.

### Common tasks

Adding a route: view in the owning app, then its `urls.py` (or
`accounts/dashboard_urls.py` for dashboard pages), then the template, then a test
in `backend/tests/`.

Changing a model: edit `models.py`, `uv run manage.py makemigrations`, check the
migration for a data-loss default, then update the views that copy derived fields
(`Attendance.name`/`roll_number`) if the roster shape moved.

Adding a management command: `backend/<app>/management/commands/<name>.py`, and
wire it into `./labcast` only if it belongs in operator setup.
