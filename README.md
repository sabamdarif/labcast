<!--
SPDX-License-Identifier: MIT
SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
Overview, usage, and deployment instructions for LabCast.
-->

# LabCast

LabCast is a browser app for college labs and classrooms. Teachers share a
screen, window, or browser tab, run coding practice during class, and prepare
coding exams. Students join as guests from the class roster using a private
link or a room code and private passcode. Their display name comes from the
roster.

The landing page offers **Join a class or exam** and **Teacher Sign In**.
Teachers can sign up with an email address and password, then verify their
address with a six-digit code. Google sign-in is available when configured.
Operators can also send invitations by email.
LabCast supports password resets, attendance records, roster CSV imports,
and exam result exports.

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

The launcher checks prerequisites, syncs LiveKit's advertised LAN address,
applies migrations, prints the site URLs, and follows the logs. Press
`Ctrl+C` to leave the log view. Docker keeps the services running. Use
`NODE_IP=192.168.1.100 ./labcast up` to pin the media address when needed.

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

Use individual guest links from a classroom's guest-access page to test students
in a separate browser profile. Shared teacher passcodes are no longer accepted.

### Use LabCast from another device

Use a hostname that resolves to the server on the LAN, such as
`labcast.home.arpa`. Add it to the allowed hostnames during setup. Install
the Caddy root CA certificate on each classroom device and use the same HTTPS
origin when generating and opening guest links. Use `https://localhost` for
Docker testing on the server itself.

[Caddy local HTTPS](https://caddyserver.com/docs/automatic-https#local-https) ·
[Screen Capture specification](https://www.w3.org/TR/screen-capture/#dom-mediadevices-getdisplaymedia)

In Docker, copy the public root certificate after Caddy has started.

```sh
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt ./labcast-local-root.crt
```

Allow the browsers to reach LiveKit on TCP 7881 and UDP 7882. If the page
opens but video fails, check the advertised `LIVEKIT_NODE_IP`, network
isolation between clients, and the host firewall.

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
Trust Caddy's local CA on each test device. Its public certificate is under
`.labcast/caddy-data/caddy/pki/authorities/local/root.crt` after startup; install
it in your operating system or browser trust store.

For local Google sign-in, open **Google Auth Platform > Clients** in the
[Google Cloud console](https://console.cloud.google.com/auth/clients), select
the web client matching `GOOGLE_CLIENT_ID`, and add these **Authorized redirect URIs**:

```text
https://localhost:8443/accounts/auth/google/login/callback/
https://127.0.0.1:8443/accounts/auth/google/login/callback/
```

Use the portal hostname and HTTPS port you actually open if they differ.
The scheme, hostname, port, path, and trailing slash must match exactly.
The Django upstream on port 8000 is not the browser callback. Changing the
downloaded client JSON does not update the redirect URIs registered with Google.

Local mode runs Redis, the maintenance worker, Caddy, LiveKit, and Gunicorn.
Starting again waits for the previous processes to stop before replacing them.
If a process has not stopped after 35 seconds, the command fails and keeps its
process files so a later stop can retry.
Docker launches Redis automatically on its private network. Native setup
requires `redis-server` and `redis-cli`. The launcher starts a dedicated local
instance on `127.0.0.1:6380` by default and stores its queue data in
`.labcast/redis/`. Redis holds cached data and rate limits, and the maintenance
worker uses a separate Redis database for disconnect retry jobs.

Only SQLite, DEBUG, and browser reload differ from production application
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

Have Bubblewrap with unprivileged user namespace support, `prlimit`, GCC, G++,
and a JDK available on your Linux host. For manual Bubblewrap setup, see the
[Bubblewrap documentation](https://github.com/containers/bubblewrap).

```sh
LOCAL_TESTING=1 ./labcast setup
LOCAL_TESTING=1 ./labcast up
```

This starts the local services in the background using SQLite. Open the
test portal at `https://localhost:8443`. Start an exam and submit a sample answer
as a guest.

| Listener                   | Default | Override            |
| -------------------------- | ------- | ------------------- |
| Caddy HTTP                 | 8080    | `HOST_HTTP_PORT`    |
| Caddy HTTPS                | 8443    | `HOST_HTTPS_PORT`   |
| Caddy tunnel               | 8081    | `HOST_TUNNEL_PORT`  |
| Django upstream            | 8000    | `HOST_DJANGO_PORT`  |
| LiveKit signaling upstream | 7880    | `HOST_LIVEKIT_PORT` |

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
verified teachers can sign in with email and password offline. Google
sign-in and email delivery depend on access to those services.

## Using the site

1. **Set up a batch.** Sign in as a teacher. Create a batch for the cohort
   and add students or upload a roster CSV. Uploading the same roll number
   again updates the student's name.

    ```csv
    roll,name
    21CS014,Saba Khan
    21CS022,Ali Raza
    ```

2. **Give students access.** Open **Guest credentials** from the class
   page or exam builder. Download credentials for roster entries without a
   link, or generate one for a single student. Send each credential
   privately to the named student. Generating a replacement invalidates
   the previous admission.
3. **Run a class.** Start it from the batch and select **Share Screen**.
   Students who open their private link or enter their room code and
   passcode can wait for the class to start. The class page shows the live
   roster and attendance. In-class coding practice is checked in the
   student's browser.
4. **Run an exam.** Choose **Create Exam**, enter the details, and add
   questions with a prompt and at least one visible sample case. Add
   hidden tests as needed. Use **Publish & Start** to lock the questions and
   open the exam.
5. **Turn in and review.** Students can save drafts in Python, C, C++,
   or Java, and turn in their latest saved work. The teacher can check
   progress, review code submissions, and export answers.

| Page                             | Path                                                    |
| -------------------------------- | ------------------------------------------------------- |
| Guest access and teacher sign-in | `/accounts/login/`                                      |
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

Open the printed origin as the teacher and generate the private student
link there. Check that the browser opens a WebSocket under `/livekit` and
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

Legacy shared-code student sessions no longer grant admission. Issue individual
credentials using the existing guest-access page. Explicit teacher credential
reset is required after a kick. The reset revokes the previous browser's access.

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
