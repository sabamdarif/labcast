<!--
SPDX-License-Identifier: MIT
SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
Overview, usage, and deployment instructions for LabCast.
-->

# LabCast

LabCast is a browser app for college labs and classrooms. Teachers share a
screen, window, or browser tab, run coding practice during class, and prepare
coding exams. Students activate an account from their batch roster and sign in
to join classes and exams. The student dashboard shows class attendance,
exam marks, and confirmed solves. Student names come from the roster.

The landing page offers **Student Sign In** and **Teacher Sign In**.
Teachers can sign up with an email address and password, then verify their
address with a six-digit code. Google sign-in is available when configured.
Operators can also send invitations by email.
LabCast supports password resets, attendance records, roster CSV imports,
and exam result exports.

The public LabCast site is the usual entry point. Schools can also self-host
LabCast, including on a LAN without internet access. Student code and visible
tests run in the browser.

### Browser terminal

LabCast boots Alpine Linux in your browser when the classroom scratchpad
terminal or the **Console** tab of a simple-output challenge or exam becomes
visible. Use shell commands, history, completion, pipes, and terminal editors
such as `vi`. To clear the screen, press **Ctrl+L** in the terminal. The guest
includes tools that work offline. The Linux console in classrooms,
after-class practice, and exams can reach public HTTP and HTTPS sites,
including Alpine package mirrors, when the server has internet access.
Graded code runs in an offline browser worker.
The terminal keeps files, history, and scrollback in browser memory. Ending
the class or exam, closing the page, or reloading discards them.

The guest has 128 MiB of allocated RAM. It uses two virtual CPUs on
cross-origin isolated browsers with at least four logical processors and the
required worker support. Otherwise it uses one. `nproc` shows the actual
count. These CPUs run on the student's device. In a Chromium comparison, two
CPUs finished two concurrent sorts in 0.98 s versus 1.60 s on the previous
release with one CPU, and added about 0.3 s to startup. The single shell loop
took 1.52 s versus 1.33 s. Batching terminal output cut the time to display
15,000 lines from about 0.80 s to 0.32 s in a one-CPU classroom test.
`free -h` shows usable guest RAM.

Click **Run** to compile and run editor code with the browser's WebAssembly
runner. Program output and diagnostics remain in the terminal when control
returns to the Linux shell. Run status appears beside the **Run** button. For a
simple-output challenge or exam, enter standard input in the **Input** tab
before running. Exercises with tests use their configured inputs.

For a Python scratchpad run, type when the program requests input and press
**Enter**. An empty line is valid input. **Ctrl+D** in an empty input field
sends end-of-file. **Stop** or **Ctrl+C** cancels the run. Waiting for input
does not count toward the 25-second execution limit. Interactive Python input
requires trusted HTTPS and browser shared memory support.

Linux requires a browser with WebAssembly JSPI support. The WASM code runner
also works in supported browsers without JSPI. LabCast ships its terminal
assets and license notices locally. To update the assets, use
`python scripts/helpers/download_terminal_assets.py` from the repository root.
The helper selects the latest published Unkernel release and verifies that
the SDK and Alpine image come from that release.

Caddy exposes the relay on the LabCast HTTPS origin. It needs outbound access
to public web servers on TCP ports 80 and 443, and never needs a public listen
port of its own. Native setup needs Node.js 22.12 or newer and npm to install
the relay's locked dependencies. Prepare dependencies and Docker images before
moving the server to an offline LAN.

## Choose a deployment

| Mode                                                | Use it for                                        | What runs                                                                             |
| --------------------------------------------------- | ------------------------------------------------- | ------------------------------------------------------------------------------------- |
| [Local Docker](#local-docker)                       | Development and classroom broadcast testing       | Caddy, Django, LiveKit, SQLite, Redis, and a worker                                                    |
| [Local without Docker](#local-without-docker)       | Development with native processes                 | Caddy, Django, LiveKit, SQLite, Redis, and a worker                                |
| [Production or staging](#production-or-staging)     | Public access and exams                           | Caddy, Django, LiveKit, PostgreSQL, Redis, and a worker                               |
| [Exams on a LAN](#exams-on-a-lan)                   | Exams in classrooms with no internet during class | The production stack with local DNS and trusted HTTPS                                 |

Caddy is the browser entry point for pages and LiveKit signaling at
`/livekit`. Browsers exchange WebRTC media directly with LiveKit, with TURN
relay when needed. Django manages accounts, admissions, attendance, and exams.
The JavaScript, CSS, icons, and editor assets are served from LabCast.

## Local Docker

Use a Linux host with Docker and Docker Compose. For classroom viewing,
give the server a stable LAN address, preferably on wired Ethernet.

### Configure and start

```sh
git clone https://github.com/sabamdarif/labcast.git
cd labcast
./labcast setup --lan
./labcast up
```

Run setup in an interactive terminal. The wizard uses `dialog`, offers to
install missing packages on Debian, Ubuntu, and Arch-based hosts, and lists
dependencies to install manually on other hosts. It asks for allowed hostnames,
SMTP credentials, and optional Cloudflare TURN settings. It writes the app
secrets and settings to `.env` with owner-only permissions.
Rerun setup to configure an existing checkout. Setup keeps its existing secrets.

The launcher checks prerequisites, syncs LiveKit's advertised LAN address, adds
the current address and its `<dashed-ip>.nip.io` hostname to `ALLOWED_HOSTS`
and `CSRF_TRUSTED_ORIGINS`, applies migrations, prints the site URLs, and
follows the logs. Press `Ctrl+C` to leave the log view. Docker keeps the
services running. Use `NODE_IP=192.168.1.100 ./labcast up` to pin the media
address when needed.

The LiveKit browser bundle and Monaco editor are included in the checkout.
See the [asset instructions](scripts/README.md) if you need to refresh them.

### Create a teacher account

Open the HTTPS portal, choose **Teacher Sign In**, then **Create account**.
Use a real email address and a password of at least 15 characters. Enter the
six-digit verification code from your inbox within 15 minutes. Three incorrect
attempts end verification; sign in again to request a new code. Resends are
throttled. Both local and production modes require working SMTP.

Choose **Gmail** during `./labcast setup` (or `LOCAL_TESTING=1 ./labcast setup`)
to enter the sending address and Google app password. Setup configures the
server, port, encryption, and sender address. It accepts the app password with
or without spaces. Choose **Other SMTP provider** to enter custom settings.

For manual Gmail configuration, set `EMAIL_HOST=smtp.gmail.com`, `EMAIL_PORT=587`,
`EMAIL_USE_TLS=true`, and `EMAIL_USE_SSL=false` in the env file for your mode.
Set `EMAIL_HOST_USER` to the sending Gmail address and `DEFAULT_FROM_EMAIL`
to `LabCast <your-address@gmail.com>`. Enable Google 2-Step Verification, then
create a [Google app password](https://myaccount.google.com/apppasswords)
and save it in `EMAIL_HOST_PASSWORD`. The OAuth client secret used for Google
sign-in is a separate credential. Restart LabCast after changing the env file.

Open **Account settings** from the teacher menu to change your email or
password, manage Google sign-in, review sessions, and optionally enable
an authenticator app. Save recovery codes when enabling protection.
They are displayed once, can be downloaded from that page, and each works once.
Regenerating them invalidates the previous codes. Password resets preserve MFA.
Sensitive changes ask you to authenticate again. Changing or resetting your
password invalidates other signed-in sessions.

To test student access, add an email you can check to the batch roster and
open the batch setup link in a separate browser profile.

### Use LabCast from another device

Use a hostname that resolves to the server on the LAN, such as
`labcast.home.arpa`. Add it to the allowed hostnames during setup. Install
the Caddy root CA certificate on each classroom device and use the same HTTPS
origin when generating and opening batch setup links. Use `https://localhost` for
Docker testing on the server itself.

The launcher also registers `<dashed-ip>.nip.io` (for example
`192-168-0-140.nip.io`), which resolves to the LAN address through public DNS.
Use that hostname when signing in with Google, because Google rejects bare IP
redirect origins. It needs internet DNS to resolve, so local DNS is still the
better choice for offline exams.

[Caddy local HTTPS](https://caddyserver.com/docs/automatic-https#local-https) ·
[Screen Capture specification](https://www.w3.org/TR/screen-capture/#dom-mediadevices-getdisplaymedia)

In Docker, copy the public root certificate after Caddy has started.

```sh
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt ./labcast-local-root.crt
```

To allow connections from any source IP, run the firewall command on the host.
Choose the command for your deployment.

| Deployment | Command | Ports opened by default |
| ---------- | ------- | ----------------------- |
| Docker LAN or production | `./labcast firewall` | TCP 80, 443, 7881 and UDP 7882 |
| Native | `LOCAL_TESTING=1 ./labcast firewall` | TCP 8080, 8443, 7881 and UDP 7882 |

Only this command adds firewall rules. It uses administrator privileges and
requires active UFW or firewalld. With firewalld, it adds runtime and permanent
rules to the default zone. If the lab interface uses another zone, pass its
name, for example `./labcast firewall internal`. In native mode, pass the same
port overrides you use for `up`.

If the page opens but video fails, check the advertised `LIVEKIT_NODE_IP`,
network isolation between clients, and the LiveKit media ports on the host firewall.

### Stop and troubleshoot

| Command               | Purpose                                                                         |
| --------------------- | ------------------------------------------------------------------------------- |
| `./labcast check`     | Check Docker, settings, assets, and ports. Sync the LAN media address.          |
| `./labcast urls`      | Print the site addresses.                                                       |
| `./labcast logs`      | Follow service logs.                                                            |
| `docker compose stop` | Stop the local containers and keep their volumes. Run `./labcast up` to resume. |

`./labcast down` and `./labcast restart` preserve data volumes. `./labcast clean`
is destructive. SQLite lives at `/data/labcast.db` in the Django container;
Redis queue data also has a persistent volume.

After editing `caddy/Caddyfile` or `livekit/config/livekit.yaml`, rerun
`./labcast up` so it can recreate affected containers if the editor replaced
a mounted file. If a service fails to start, inspect it with
`docker compose logs django` or `docker compose logs livekit`.

## Local without Docker

On Linux, run from the repository root as your regular user.

```sh
LOCAL_TESTING=1 ./labcast setup
LOCAL_TESTING=1 ./labcast up
```

Setup writes `.env.local` with its own credentials so the same checkout
can also hold production settings. Setup offers to download missing `uv`,
Caddy, and LiveKit binaries into `.labcast/` and prepares the Python virtual
environment. The first dependency sync needs internet. If it exceeds five
minutes, it exits with the dependency error. Run setup again after changing
Python dependencies.

Open [the native HTTPS portal](https://localhost:8443/accounts/login/).
The launcher also prints `https://<lan-ip>:8443` and follows the address on
every start, including a static address on a Wi-Fi network.
Trust Caddy's local CA on each test device. Its public certificate is under
`.labcast/caddy-data/caddy/pki/authorities/local/root.crt` after startup; install
it in your operating system or browser trust store.

For local Google sign-in, open **Google Auth Platform > Clients** in the
[Google Cloud console](https://console.cloud.google.com/auth/clients), select
the web client matching `GOOGLE_CLIENT_ID`, and add these **Authorized redirect URIs**:

```text
https://localhost:8443/accounts/auth/google/login/callback/
https://127.0.0.1:8443/accounts/auth/google/login/callback/
https://<dashed-ip>.nip.io:8443/accounts/auth/google/login/callback/
```

Use the portal hostname and HTTPS port you actually open if they differ.
Google rejects bare IP origins, so a LAN address needs the nip.io hostname or
a local DNS name registered in the client.
The scheme, hostname, port, path, and trailing slash must match exactly.
The Django upstream on port 8000 is not the browser callback. Changing the
downloaded client JSON does not update the redirect URIs registered with Google.

Local mode runs Redis, the maintenance worker, Caddy, LiveKit, and Gunicorn.
Gunicorn uses `uvicorn_worker.UvicornWorker` in every mode. Its 125-second
keep-alive timeout exceeds Caddy's 120-second upstream idle timeout.
Native startup syncs its Python environment to `backend/uv.lock` before
replacing services. An unchanged environment passes the check offline.
Starting again waits for the previous processes to stop before replacing them.
If a process has not stopped after 35 seconds, the command fails and keeps its
process files so a later stop can retry.
Docker launches Redis automatically on its private network. Native setup
requires `redis-server` and `redis-cli`. The launcher starts a dedicated local
instance on `127.0.0.1:6380` by default and stores its queue data in
`.labcast/redis/`. Redis holds cached data and rate limits, and the maintenance
worker uses a separate Redis database for disconnect retry jobs.

SQLite and DEBUG differ from production application
behavior. Sign up and verify email through the same flow. SMTP is required;
emails are never printed as a replacement for delivery. Local credentials stay
in `.env.local`, separate from production credentials.

```sh
LOCAL_TESTING=1 ./labcast logs
LOCAL_TESTING=1 ./labcast restart
LOCAL_TESTING=1 ./labcast down
```

The app continues running when the start command exits or you leave the log
view. The launcher manages its processes directly and keeps service files
inside the checkout. `NO_DOCKER=1` remains an alias.

### Test verified exams locally

```sh
LOCAL_TESTING=1 ./labcast setup
LOCAL_TESTING=1 ./labcast up
```

This starts the local services in the background using SQLite. Open the
test portal at `https://localhost:8443`. Start an exam and submit a sample answer
using an activated student account.

| Listener                   | Default | Override            |
| -------------------------- | ------- | ------------------- |
| Caddy HTTP                 | 8080    | `HOST_HTTP_PORT`    |
| Caddy HTTPS                | 8443    | `HOST_HTTPS_PORT`   |
| Caddy tunnel               | 8081    | `HOST_TUNNEL_PORT`  |
| Django upstream            | 8000    | `HOST_DJANGO_PORT`  |
| LiveKit signaling upstream | 7880    | `HOST_LIVEKIT_PORT` |
| LiveKit media TCP          | 7881    | `HOST_RTC_TCP_PORT` |
| LiveKit media UDP          | 7882    | `HOST_RTC_UDP_PORT` |

Native mode keeps its tools, logs, configuration, and Python environment in
`.labcast/`. It stores SQLite in `backend/data/labcast.db`. The Docker and
native databases are separate. Stop the database writer before copying
SQLite files.

## Production or staging

Use a Linux VM with systemd, a stable public address, and a DNS name for
LabCast. Setup needs administrator access to register and enable the system
service. Set up SMTP for invitations, verification, and password resets.
If you enable Google sign-in, register this OAuth callback for each deployment hostname.

```text
https://<host>/accounts/auth/google/login/callback/
```

```sh
./labcast setup
./labcast up
./labcast production ps
./labcast manage check --deploy
./labcast manage bootstrap_operator --email operator@example.edu
```

The wizard asks for the public hostname, IPv4 media address, and required SMTP
credentials. It also accepts Google OAuth and coturn settings. It generates the
Django, PostgreSQL, LiveKit, and MFA secrets and writes a protected `.env`. If you already keep
production settings elsewhere, export `LABCAST_ENV_FILE=/secure/location/labcast.env`
before running the commands.

Setup enables `labcast.service` for future boots. `./labcast up` starts it
using [compose.production.yml](compose.production.yml). A one-off service
applies migrations before Django and the worker start. `./labcast logs`
follows the container logs, and `./labcast down` stops the service and keeps
its volumes. After rerunning setup on a running deployment, use
`./labcast restart` to apply the settings.

Caddy uses TCP 80 for HTTP and TCP 443 for HTTPS. LiveKit accepts media on TCP
7881 and UDP 7882. For TURN fallback, configure coturn with trusted TLS on
TCP 5349 on the same hostname. Keep Django, LiveKit signaling, PostgreSQL,
and Redis on the private Compose network.

Check `/ready/` over HTTPS to confirm Django can reach PostgreSQL and Redis.
Sign in with the operator email once bootstrap completes and use
**Teacher invitations** in the account menu. Enter a legacy teacher's username
when inviting that account to preserve its batches, classes, and exams.

Keep the deployment private until you have verified SMTP and configured
OAuth, screen sharing and TURN, backup and restore, and the launch load and
usability targets. Follow the [production runbook](docs/production.md) for
ports, migration, rollback, monitoring, and release tests.

## Exams on a LAN

Run the production stack on the LAN. Point the LabCast hostname to the LAN
server in local DNS and set `LIVEKIT_NODE_IP` to its reachable LAN address.
Use Caddy's internal CA and install the root certificate on classroom devices.
The [LAN procedure](docs/production.md#staging-infrastructure) covers the
Caddy configuration override and certificate setup.

Build or preload the images before taking the network offline. Previously
verified teachers and activated students can sign in with their passwords
offline. Activate accounts before class if students will be unable to receive
email on the LAN.

## Using the site

1. **Set up a batch.** Import a CSV with the columns below. Re-uploading a roll
   updates its roster details and keeps existing history. Existing two-column
   rosters can be re-uploaded with email addresses to enable activation.

    ```csv
    roll,name,email
    21CS014,Saba Khan,saba@college.example
    21CS022,Ali Raza,ali@college.example
    ```

   Use **Edit** in the student list or re-upload the CSV to correct an email,
   including after activation. Edits save in place without leaving **Student List**;
   validation errors stay in the edit dialog. The student must verify the new email through
   the batch setup link before accessing that batch again. History stays with
   the roster row. Other batch enrollments and the old account are unchanged.

2. **Set up or reset student accounts.** Open **Student List** in the batch and
   choose **Create setup link**. Share the link with the batch. Students
   enter their roster email, verify the six-digit code sent to that address,
   and choose a password of at least 8 characters. Uppercase letters and symbols
   are not required; common and entirely numeric passwords are rejected.
   Codes expire after 15 minutes. Choose **Replace setup link** to retire the
   old link. Activated students use the same setup page to reset their password
   with a new email code. Resetting also changes the password used across their
   batches and signs out older student sessions. Students with a new account
   go to their dashboard; existing students sign in with their new password.
3. **Run a class.** Start the class and select **Share Screen**. Students sign
    in and open the room link or enter its code on their dashboard. The teacher
    can use the **Practice question builder** on the class page
    to publish a Live Challenge with screen sharing on or off. It uses the
    exam builder's simple-output and typed-test question types. Choose the
    languages students can use. Challenges appear on open student pages
    automatically, and students can run programs or check visible tests in
    their browser. Practice and exam editors show progress while the browser
    downloads the runtime, compiles, and runs code. The teacher can review
    code in the live results. Published questions stay in class history
    after withdrawal.
    Opening a class or exam link while signed out shows the unified portal with
    **Student Access** selected, a brief highlight, and a sign-in reminder.
    Signing in returns the student to that link. The highlight stays still when
    the browser requests reduced motion.
4. **Review class submissions.** Open **Live submissions** from the class or
   **After-class submissions** from the teacher dashboard. Each row groups one
   student's answers for a class. The latest attempt per question counts
   separately for live and after-class work. Published correct answers count
   toward the student's learning graph on the submission day, using the campus
   time zone. Each challenge counts once. Students find both result types in
   class history and can still submit new practice attempts.
5. **Run and review an exam.** Give each question a name and Markdown prompt.
   Choose **Simple output** for programs students run with optional input.
   Choose **Class/function with tests** to define an entry point, typed
   inputs, and visible cases for each exam language. Set expected output
   types and values in the first case, then enter values in later cases.
   Supply field names when checking object fields or returning a native
   result with multiple fields. You can edit the generated starter.
   **Publish & Start** opens the first field that needs attention or opens
   the exam when it is ready.
   Students run their code with the local Python, C, C++, or Java engine and
   see compiler diagnostics in the editor. The **Testcase** and **Test Result**
   panels show one case at a time, with labeled input, output, and expected
   value blocks. Select a case tab or use the arrow keys to switch cases.
   Java uses Java 21 and the `java.base` library. The browser must support
   WebAssembly GC to run Java.
   After ending the exam, select **See all submissions** under **Student
   Attendance & Submissions**. The CSV shows **Answered** and **Marked
   correct** separately.
6. **Grade and publish.** Select a student's name in any submission list.
   Switch questions, read the code, run visible tests locally, and leave
   comments on specific lines. Mark each submitted answer **Correct** or
   **Incorrect**. Marks stay **Pending** until all submitted answers are
   marked. Correct answers earn one point each out of all questions. Missing
   answers earn zero. Once the session ends, select **Publish results** to
   share marks and feedback with that student. New feedback or an after-class
   retry needs another publication. Students switch between **Classes** and
   **Exams** on their dashboard and open results to review their answers.

| Page                             | Path                                                    |
| -------------------------------- | ------------------------------------------------------- |
| Student and teacher sign-in      | `/accounts/login/`                                      |
| Student dashboard                | `/students/`                                            |
| After-class submissions          | `/dashboard/submissions/`                               |
| Teacher dashboard and batches    | `/dashboard/`, `/dashboard/batches/`                    |
| Account settings                 | `/accounts/settings/`                                  |
| Teacher invitations              | `/accounts/invitations/`                                |
| Class controls and attendance    | `/classes/<code>/`                                      |
| Exam builder and monitor         | `/dashboard/exams/<pk>/edit/`, `/dashboard/exams/<pk>/` |
| Student class and exam pages     | `/<code>/`, `/exam/<code>/`                             |
| Liveness and readiness checks    | `/health/`, `/ready/`                                   |

## Test from another network

For a temporary multi-device test, install `cloudflared` and configure
`CLOUDFLARE_TURN_KEY_ID` and `CLOUDFLARE_TURN_API_TOKEN` in `.env`. Create
a verified teacher first. Secure cookies and HTTPS are required in every mode.
Rerun `./labcast up` and start `./labcast tunnel` in a second terminal. The
script adds the HTTPS origin to the app settings. For the native stack,
prefix both commands with `LOCAL_TESTING=1`. Use `./labcast tunnel-stop` to stop
the tunnel.

Open the printed origin as the teacher and copy the room link. Sign in with an
activated student account on the test device. Check that the browser opens a WebSocket under `/livekit` and
that media plays on a device outside the LAN. Use the production stack for a
stable public deployment.

## Account security deployment

Run setup again after upgrading. The env file must contain SMTP host, port,
username, password, sender address, and exactly one enabled TLS mode
(`EMAIL_USE_TLS` or `EMAIL_USE_SSL`). Setup generates `MFA_ENCRYPTION_KEY` once.
Back up this key separately from the database. Losing it prevents existing
TOTP secrets and recovery codes from being decrypted. Do not replace it during
routine setup. Existing passwords and verified email addresses are preserved.

Before applying migrations, back up the database. Run
`./labcast manage audit_accounts` to report missing, duplicate, or unverified
teacher emails. It changes no accounts. The retired test provisioning command
did not record verification provenance, so those historical claims need operator
review. Unverified teachers must verify before using teacher endpoints.
Operators can invite legacy accounts without verified emails to preserve their
classroom ownership. Invitations cannot replace a different verified address.

Deploy the student account cutover between classes or exams. Set
`LABCAST_TIME_ZONE` to the campus IANA time zone in each deployment env file
(for example, `Asia/Kolkata`). Backfill roster emails and ask students to
activate before their next class. The old teacher passcodes and guest links
are retired. Existing attendance and saved Live Challenge answers are kept.
Legacy classes with no attendance or enrollment record show **Unknown**.

See [the production runbook](docs/production.md) for backups and release checks.

## Development

Run `./check-before-commit.py` from the repository root. Automated checks use
isolated test configuration and in-memory mail, never deployment credentials.
From `backend/`, run `uv sync --locked`, then `uv run pytest`.

To run real service integration tests, set `TEST_REDIS_URL` to a dedicated Redis
cache database and `TEST_RQ_REDIS_URL` to a different dedicated queue database,
then run `uv run pytest tests/test_service_integration.py`. These databases must
be disposable. For PostgreSQL, also set `TEST_POSTGRES_HOST`,
`TEST_POSTGRES_PORT`, `TEST_POSTGRES_DB`, `TEST_POSTGRES_USER`, and
`TEST_POSTGRES_PASSWORD`, then run the whole suite. The user must be allowed to
create the test database. CI runs both database configurations.

For browser checks, install Chromium with `uv run playwright install chromium`,
then run `RUN_BROWSER_TESTS=1 uv run pytest tests/test_browser_auth.py`.
`BROWSER_EXECUTABLE` can point to an existing Chromium executable instead.
Browser tests exercise signup, authenticator recovery, CSP, and account layout against
an isolated local test server.

Django code lives in `backend/`, proxy settings in `caddy/`, and media settings
in `livekit/`.

## License

MIT. See [LICENSE](LICENSE).
