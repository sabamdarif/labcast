<!--
SPDX-License-Identifier: MIT
SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
Project requirements and contributor guidance for LabCast.
-->

# CLAUDE.md

## Project goal

LabCast is an open-source classroom site for live screen sharing, coding
practice, and exams. Most classes use the public LabCast URL. Schools can run
their own instance, including on a college LAN without internet access.
Django handles accounts and classroom state. LiveKit forwards screen video.
Caddy provides the browser entry point.

Keep hosting cost close to zero at light usage and let a small server handle
as many simultaneous classes as it can measure and sustain. Prioritize server
CPU and process usage first, database work second, and bandwidth third.
Run student code and visible tests in browser workers with local runtimes,
including WebAssembly. Use committed state changes to update open pages and
measure join bursts, exams, and video viewers separately.

### Hard requirements

These are not preferences. A change that breaks one of them is wrong even if it
works:

- **Django never carries video.** Signaling is proxied through Caddy, media goes
  browser to LiveKit directly. Nothing video-shaped passes through a Django view.
- **One public host.** Pages and the LiveKit signaling WebSocket share the same
  origin, with signaling at `/livekit`. Anything the browser connects to must be
  derivable from the request's `Host` header.
- **Student identity comes from the roster.** A student signs in with a
  separate `StudentAccount` linked to roster rows. The Django session binds
  room access to a roster entry. A student's display name comes from the roster.
- **Assets are served locally.** The classroom LAN can work without internet
  access. Ship JS, CSS, fonts, and runtimes with the deployment.
- **High student concurrency.** Keep idle classrooms and exams free of
  periodic application requests. Fetch authorized state on entry, when it
  changes, and after a connection is lost.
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

`README.md` is the user-facing reference for setup, the `./labcast` launcher,
routes, teacher and student workflows, and deployment. Update it when
user-visible behavior changes.

What belongs here instead of the README is internal: things a contributor
needs that a user does not.

- Native mode keeps its venv and generated Caddy and LiveKit configs under
  `.labcast/`. Docker installs its own environment in the image.
- Native and Docker LAN modes use separate SQLite files. Stop both modes
  before copying between them. Production uses PostgreSQL.

## Architecture

```
browser -> Caddy -> /livekit -> LiveKit signaling
                -> /static/ -> Caddy files in production
                -> Django ASGI -> PostgreSQL or LAN SQLite
                               -> Redis cache, room events, and maintenance queue
browser <-> LiveKit directly for WebRTC media
```

Django issues LiveKit JWTs and updates challenge metadata after a database
commit. LiveKit room deletion disconnects students when a class ends.
Gunicorn's ASGI worker authorizes a room event stream through Django once per
connection. Redis notifications carry invalidations. Existing authorized HTTP
endpoints provide snapshots.

### Launcher configuration

`scripts/setup.sh` writes the setup marker into the env file after dependency
checks and production service registration succeed. Production uses
`compose.production.yml` under `labcast.service`. Docker LAN testing uses
`docker-compose.yml`. Native testing uses `.env.local` and runs Caddy,
LiveKit, and Django as detached processes. Keep local and production env
files independent so a native run cannot load production credentials.

- `caddy/Caddyfile`: three listeners (LAN http, LAN https, tunnel). Only the
  tunnel listener sets `trusted_proxies`, because on the LAN a student could
  otherwise spoof `X-Forwarded-Proto`. Caddy authorizes `/livekit` through Django, then the
  prefix is stripped before LiveKit handles the WebSocket handshake.
- `livekit/config/livekit.yaml`: ports only. The launcher passes the reachable
  address with `--node-ip`, refreshed from the detected interface in Docker LAN
  and native modes. `NODE_IP=<ip>` pins it. Production passes the IP through
  Compose.
- Both files are single-file bind mounts Docker pins to an inode, so an editor
  that writes-and-renames leaves the container on the old copy. `./labcast up`
  compares host and container inodes and recreates the affected service.

### Control plane

- `backend/accounts/` owns teacher accounts, student accounts, sign-in,
  invitations, and dashboards. Teachers verify email. Operators can bootstrap
  a teacher with a management command.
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

1. A signed-in student's account must own an enrolled roster row in the
   class batch. Entry checks batch bans before creating or reusing attendance.
2. The `labcast_student` session grant binds the browser to the class,
   attendance row, and signaling credentials. Django rechecks that grant
   when Caddy authorizes the LiveKit handshake.
3. `student_identity(attendance)` produces `student-<attendance.pk>`. The
   token and moderation paths use the same identity.

### Frontend

Server-rendered Django templates use vanilla JS. `teacher.js` keeps the
teacher in the room as screen sharing starts and stops. `student.js` receives
challenge revisions on the existing LiveKit connection. Waiting rooms, exam
workspaces, and teacher monitors consume server-sent events. Large compiler
assets load on demand from versioned local URLs. The LiveKit browser bundle
and editor assets are vendored by `scripts/helpers/`. Icons come from a
subsetted Symbols Nerd Font in `backend/static/fonts/icons.woff2`.

### UI and UX (Material 3 Expressive)

Follow Material 3 Expressive across templates, CSS, and vanilla JS interactions.
Build on existing semantic CSS tokens (`--surface*`, `--primary*`,
`--secondary*`, `--tertiary*`, `--error*`, `--link*`, `--outline*`, `--inverse-*`,
`--radius-*`, `[data-theme="dark"]`) in `backend/static/css/labcast.css`,
keeping all fonts, icons, and scripts local (`backend/static/fonts/`).

#### Restraint, intensity budget, and layout

Assign every region an emphasis level so primary actions stand out quickly:

- `quiet`: page background, body copy, dense rosters, tables, routine forms.
- `clear`: navigation, selected tabs/rows, section headers, secondary actions.
- `expressive`: one primary CTA, key state transition, active toolbar/group, or
  loading/progress moment per view.

Never wrap routine content in frosted glass (`backdrop-filter: blur`),
alpha-washed cards, decorative gradients, or hover-lift shadows. Use opaque
semantic surface roles (`--surface` through `--surface-container-highest`).

Never add a vertical accent stripe along a component's left or right edge,
including active navigation, notices, and cards. This applies to borders,
shadows, pseudo-elements, and any other way of drawing the stripe.

Design for the available viewport, not a fixed mobile frame: constrain prose
and form widths on wide screens, let grids and split panes reflow instead of
stretching single columns, keep destination order stable across widths, and
avoid fixed heights on text-bearing controls so text stays readable up to 200%
zoom.

#### Color, typography, shape, and containment

- **Color**: pair `--*` backgrounds with their matching `--on-*` foreground
  tokens in light and `[data-theme="dark"]` themes; never hardcode hex values
  in templates or inline styles. Meet WCAG 2.2 AA (`>= 4.5:1` body text,
  `>= 3:1` large text, control borders, and focus rings). Light mode keeps a
  blue `--primary*` / `--secondary*` palette; `[data-theme="dark"]` uses a
  neutral monochrome charcoal palette (`#131313` `--surface`, `#1f1f1f` tonal
  borderless cards) with `--link` / `--link-hover` for clickable text links
  without hover underlines. Reserve `--primary` for key actions/active
  indicators and `--error*` for destructive or failed states; never convey
  selection, error, or status by color alone.
- **Typography**: use local `--font-display`, `--font-body`, and `--font-mono`
  across M3 roles (`display`, `headline`, `title`, `body`, `label`). Reserve
  emphasized scale and heavy weights for screen titles, primary metrics, and
  primary CTAs; keep forms, tables, and exam prompts calm and skip generic
  all-caps tracking. Use `font-variant-numeric: tabular-nums` on timers, PINs,
  scores, and live counts. When variable font axes (`wght`/`wdth`) animate on
  active states, avoid changing line wraps or box sizes. Never use placeholders
  as sole input labels.
- **Shape and containment**: mix pill (`9999px` for static pills, or exact
  `height / 2` such as `18px`/`22px`/`25px`/`28px` when `border-radius`
  animates) and rounded-rect (`4px`, `8px`, `12px`, `16px`, `28px`) corners to
  separate interactive controls from content containers instead of making
  everything a pill or card. Never transition `border-radius` to or from
  `9999px`, because CSS interpolates numerically and clamps above `height / 2`
  until the edge of the curve, causing a snap. Reserve M3 decorative shapes
  (scalloped flowers, soft polygons, custom avatar crops) for hero badges,
  empty/loading states, or media frames where control identity stays
  unmistakable. Prefer spacing and tonal steps (`--surface-container-low` on
  `--surface`) over bordered cards. Cap explicit nesting at 1 nested container
  per 3 content items and 2 levels deep; never nest cards or combine fill,
  outline, and shadow on one surface. Reserve `--outline` for control
  boundaries and `--outline-variant` for subtle dividers, using `border-box`.

#### Motion physics tokens

Separate **Spatial** motion (position, scale, width, `border-radius` morphs,
with subtle spring overshoot) from **Effects** motion (color, opacity,
state-layer tints, with zero overshoot):

- `--md-spring-fast-spatial`: `350ms cubic-bezier(0.42, 1.67, 0.21, 0.90)`
  (button/toggle press morphs, switches, sliders, chips, FAB items)
- `--md-spring-default-spatial`: `500ms cubic-bezier(0.38, 1.21, 0.22, 1.00)`
  (connected button groups, nav pill slide, floating toolbars, menus, accordions)
- `--md-spring-slow-spatial`: `650ms cubic-bezier(0.39, 1.29, 0.35, 0.98)`
  (sheets, dialogs, layout pane transitions)
- `--md-spring-fast-effects`: `150ms cubic-bezier(0.31, 0.94, 0.34, 1.00)`
  (hover/press state layers, label color, opacity)
- `--md-spring-default-effects`: `200ms cubic-bezier(0.34, 0.80, 0.34, 1.00)`
  (active fills, crossfades)
- `--md-spring-slow-effects`: `300ms cubic-bezier(0.34, 0.88, 0.34, 1.00)`
  (modal scrims, theme changes)

Animate explicit properties (`transform`, `opacity`, `border-radius`, colors),
never `transition: all`, and keep state transitions CSS-driven and interruptible
so rapid clicks reverse mid-flight. Under `@media (prefers-reduced-motion: reduce)`,
drop spatial morphs, overshoot, shimmer, and wave motion, keeping instant or
`100ms` opacity/color cues.

#### UI element specifications

- **Buttons (Filled, Tonal, Outlined, Text, Icon) and click feedback**:
  rest at exact half-height pill (`1.375rem` at `44px`, `1.125rem` at `36px`,
  `0.9375rem` at `30px`, `1.5625rem` at `50px`) or rounded (`12px` to `16px`),
  min `44px x 44px` hit target (`48px` on touch), one filled primary CTA per
  action group.
  - Hover and focus: add an `8%` `currentColor` state-layer tint (`150ms`
    effects) and a `2px` `:focus-visible` ring with `2px` offset; no hover lift.
  - Press (`:active, .m3-press-active`): morph corner radius inward toward a
    squircle (`8px` for XS/S, `12px` for M, `16px` for L/XL) plus `scale(0.96)`
    on `--md-spring-fast-spatial`. `m3_expressive.js` holds `.m3-press-active`
    for at least `150ms` (`PRESS_MIN_MS`) so quick taps finish the inward morph
    instead of cancelling on `pointerup`, paired with a feathered radial-gradient
    ripple (`::after` expanding from `scale(0.05)` over
    `580ms cubic-bezier(0.22, 0.61, 0.36, 1)` after a `25ms` delay, cleared at
    `640ms`).
  - Label-swapping action buttons (such as Copy Link): lock `min-width`
    (`6.75rem`) with `justify-content: center` so text changes do not jump
    width, and morph `.copied` state radius to `--shape-md` (`12px`) on
    `--md-spring-default-spatial` / `--md-spring-default-effects`.
  - Icon toggles: morph between circle (`height / 2`) when unselected and
    rounded square (`12px` to `16px`) with filled container and filled icon when
    selected.
  - Pending and disabled: lock button `min-width`, keep label visible with a
    compact inline indicator while busy (`aria-busy="true"`), and prevent
    duplicate form submits; disabled uses `38%` content / `12%` container opacity.
- **Connected button groups and split buttons**: outer ends use half-height
  pill (`18px` / `14px` for XS) or `16px` radius, inner shared edges use `4px`
  to `8px` with `2px` to `4px` gap. Selecting an item morphs its radius to
  half-height pill, fills with `--primary` / `--secondary-container`, and
  slightly widens it while neighbors yield on `--md-spring-default-spatial`.
  Split buttons pair a primary action segment with a separated chevron trigger
  whose inner corner rounds to half-height pill (`1.375rem`) and icon flips
  `180deg` while open.
- **FABs and FAB menus**: at most one FAB per screen (`16px` to `28px` rounded
  square, elevation shadow only while floating). Opening a FAB menu morphs the
  trigger into a circle (`1.75rem` at `56px`, `+` rotates `45deg` to close) and
  reveals stacked pill action items (`9999px`) staggered `30ms` apart via
  `--md-spring-fast-spatial`.
- **Switches, checkboxes, radios, chips, and sliders**: use switches only for
  immediate settings (never paired with Save). Toggling a switch stretches the
  thumb briefly (`150ms`), grows it from `16px` (off) to `24px` (on with check
  icon), and settles with `--md-spring-fast-spatial`. Checkboxes and radios pop
  in (`scale(0.85)` to `1`) with `>= 3:1` outline when unselected. Filter chips
  morph from `8px` rounded-rect to half-height pill (`1.125rem`) and
  `--secondary-container` fill with checkmark when active. Sliders use a thick
  rounded track (`12px` to `16px`) with an end stop dot and a tall pill thumb
  (`4px` wide, `4px` to `6px` track gap) that compresses smoothly while dragging.
- **Navigation, toolbars, and scroll behavior**:
  - Navigation bar/rail/tabs: active destination slides a `--secondary-container`
    pill indicator on `--md-spring-default-spatial` and swaps icon from
    outlined to filled. Use tabs only for peer views in one screen, with
    roving `aria-selected` keyboard navigation.
  - Floating and docked toolbars: group contextual controls inside a
    `--surface-container-high` pill (`9999px`) with an optional separated
    squircle primary CTA beside it; collapse to a FAB when space requires.
  - Scroll behavior: compact or hide secondary chrome on scroll down and reveal
    on scroll up, shifting top bars from `--surface` to `--surface-container`
    after scroll instead of adding drop shadows. Reserve
    `scrollbar-gutter: stable` so dynamic panels do not jump horizontally.
- **Lists, tables, cards, and accordions**: render uniform collections as flat
  list rows (`>= 48px` height) separated by spacing or `1px` `--outline-variant`
  dividers, never a card per row. Rows get a `4%`/`8%` hover/press state-layer
  and `--secondary-container` `12px` to `16px` highlight + check when selected.
  Data tables stay calm and scannable with `tabular-nums`, sticky headers on
  `--surface-container-low`, and horizontal scroll wrappers on narrow screens.
  Cards (`12px` to `24px` radius, `--surface-container-low`/`--surface-container`)
  stay flat unless draggable or overlapping. Expandable panels animate
  `grid-template-rows: 0fr` to `1fr` plus chevron rotation on
  `--md-spring-default-spatial`.
- **Forms, text fields, and validation**: filled or outlined fields (`4px` top /
  `12px` radius), persistent `<label>` above or floating inside (never
  placeholder-only), `1px` `--outline` resting border and `2px` `--primary`
  focus via inset `box-shadow` or `outline` so height never jumps. Set
  `inputmode`, `autocomplete`, and `enterkeyhint` explicitly. Validate on blur
  or submit, not per keystroke; keep entered values on error and place
  actionable recovery text (`aria-describedby`) next to the field.
- **Dialogs, menus, sheets, tooltips, and snackbars**: dialogs (`28px` radius,
  `--surface-container-high`) and anchored menus enter with `scale(0.94)` to `1`
  and fade on `--md-spring-default-spatial` (side/bottom sheets slide from edge
  on `--md-spring-slow-spatial`) and exit faster (`150ms`,
  `--md-spring-fast-effects`). Dismiss overlays with `Escape`, trap focus
  inside modals, and restore focus to the trigger on close. Tooltips and
  snackbars use `--inverse-surface` / `--inverse-on-surface`; keep tooltips
  short on hover/focus-visible for icon controls, and keep snackbars
  non-blocking with at most one action (never for errors that drop work). Empty
  states explain what is missing and give the next action cleanly.
- **Progress, loading, and skeletons**:
  - Indeterminate short waits (`< 5s` or live activity): use a rotating
    morphing-polygon `LoadingIndicator` (7-to-9-lobe rounded SVG/CSS path morph)
    inside optional `--surface-container-high` circular backing, or a wavy
    linear track. Live status badges may show a calm pulse dot disabled under
    `prefers-reduced-motion`.
  - Determinate progress: render the active track as a smooth sinusoidal SVG
    wave (or segmented pill track) with a straight `--surface-container-highest`
    remaining track and end stop dot, animating value smoothly (`200ms`).
  - Skeletons and refresh: match final block geometry with static tonal fills
    (or subtle shimmer disabled under `prefers-reduced-motion`). Never blank
    loaded content during refresh; keep stale data visible with a local
    `aria-busy` indicator.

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

Adding an icon: add the codepoint to `UNICODES` in `scripts/helpers/download_icons.py`,
run `python scripts/helpers/download_icons.py` to regenerate `icons.woff2`, and
declare the class in `backend/static/css/icons.css`.
