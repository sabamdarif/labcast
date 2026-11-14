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
Operators invite teachers by email. Teachers can verify their address and
choose a password, or continue with Google when Google sign-in is configured.
LabCast supports password resets, attendance records, roster CSV imports,
and exam result exports.

## Choose a deployment

| Mode                                                | Use it for                                        | What runs                                                                             |
| --------------------------------------------------- | ------------------------------------------------- | ------------------------------------------------------------------------------------- |
| [Local Docker](#local-docker)                       | Development and classroom broadcast testing       | Caddy, Django, LiveKit, and SQLite                                                    |
| [Local without Docker](#local-without-docker)       | Development with native processes                 | Caddy, Django, LiveKit, and a separate SQLite database                                |
| [Production or staging](#production-or-staging)     | Public access and verified exams                  | Caddy, Django, LiveKit, PostgreSQL, Redis, and a worker connected to a private grader |
| [Verified exams on a LAN](#verified-exams-on-a-lan) | Exams in classrooms with no internet during class | The production stack with local DNS, trusted HTTPS, and a LAN grader                  |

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
cp .env.example .env
```

Edit `.env` before starting.

| Setting                                    | Local value                                                                                              |
| ------------------------------------------ | -------------------------------------------------------------------------------------------------------- |
| `SECRET_KEY`                               | Generate a random value with `python3 -c 'import secrets; print(secrets.token_urlsafe(64))'`.            |
| `LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET` | Generate both with the command below. The secret must be at least 32 bytes.                              |
| `ALLOWED_HOSTS`                            | Include the hostnames you use to open LabCast, such as `localhost` and your LAN hostname.                |
| `DEBUG`                                    | Set `True` for the local test account setup below.                                                       |
| `SECURE_SSL_REDIRECT` and `SECURE_COOKIES` | Use `False` for loopback HTTP. Set both to `True` for an HTTPS-only local deployment with `DEBUG=False`. |

For this self-hosted LiveKit server, generate both credentials locally.

```sh
python3 -c 'import secrets; print("LIVEKIT_API_KEY=" + secrets.token_hex(16)); print("LIVEKIT_API_SECRET=" + secrets.token_hex(32))'
```

Replace the two existing lines in `.env` with the printed lines. Use the
same credentials for Django and LiveKit, which the launcher configures
from `.env`. Then start LabCast.

```sh
./labcast up
```

The launcher checks prerequisites, syncs LiveKit's advertised LAN address,
applies migrations, prints the site URLs, and follows the logs. Press
`Ctrl+C` to leave the log view. Docker keeps the services running. Use
`NODE_IP=192.168.1.100 ./labcast up` to pin the media address when needed.

The LiveKit browser bundle and Monaco editor are included in the checkout.
See the [asset instructions](scripts/README.md) if you need to refresh them.

### Create a local test teacher

Run the following in a second terminal with the server running and `DEBUG=True`.

```sh
./labcast add-teacher --username teacher --email teacher@example.test --password 'local-test-password'
```

Open [the local portal](http://localhost/accounts/login/), choose
**Teacher Sign In**, and enter `teacher@example.test` and the test password.
Use a separate browser profile or private window to test student guest access.
The default local stack supports broadcasts, practice, and exam authoring.
Starting an exam requires [local grader mode](#test-verified-exams-locally) or the [verified deployment](#production-or-staging).

### Use LabCast from another device

Use a hostname that resolves to the server on the LAN and include it in
`ALLOWED_HOSTS`. For example, to use `labcast.home.arpa`, change the HTTPS
site label in [the local Caddyfile](caddy/Caddyfile) to
`https://labcast.home.arpa:{$LABCAST_HTTPS_PORT:443}` and keep `tls internal`.
After creating the test teacher, set `DEBUG=False`, `SECURE_SSL_REDIRECT=True`,
and `SECURE_COOKIES=True` in `.env`, then run
`DOMAIN=labcast.home.arpa ./labcast up` again. Install the Caddy root CA
certificate on classroom devices and open the same HTTPS origin on each
device. Share guest links generated on that origin. Screen sharing requires
a secure browser context. During loopback development, the teacher can
share from localhost over HTTP.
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

**The local Docker commands `./labcast down`, `./labcast restart`, and
`./labcast clean` remove the SQLite data volume.** Use `docker compose stop`
when you want to keep local data. SQLite lives at `/data/labcast.db` in the
Django container.

After editing `caddy/Caddyfile` or `livekit/config/livekit.yaml`, rerun
`./labcast up` so it can recreate affected containers if the editor replaced
a mounted file. If a service fails to start, inspect it with
`docker compose logs django` or `docker compose logs livekit`.

## Local without Docker

On Linux, run from the repository root as your regular user.

```sh
LOCAL_TESTING=1 ./labcast up
```

The launcher creates a local `.env` with random credentials if needed.
Missing `uv`, Caddy, and LiveKit binaries can be downloaded into `.labcast/`.
The first dependency sync needs internet and shows progress. If it exceeds
five minutes, it exits with the dependency error. Restarting uses the local
virtual environment again.

Open [the native portal](http://127.0.0.1:8080/accounts/login/). With
`DEBUG=True`, create a test teacher using the command above with
`LOCAL_TESTING=1` in front. To test invitations and password resets, create
an operator with `LOCAL_TESTING=1 ./labcast manage bootstrap_operator --email operator@example.test`.
With `EMAIL_HOST` empty, email messages and their confirmation links go to
the Django log. Google sign-in still requires OAuth credentials, and the
callback for this origin is
`http://127.0.0.1:8080/accounts/auth/google/login/callback/`.

```sh
LOCAL_TESTING=1 ./labcast logs
LOCAL_TESTING=1 ./labcast restart
LOCAL_TESTING=1 ./labcast down
```

The app continues running when the start command exits or you leave the log
view. The launcher manages its processes directly and keeps service files
inside the checkout. `NO_DOCKER=1` remains an alias.

### Test verified exams locally

Have the PostgreSQL server tools, Bubblewrap with unprivileged user namespace
support, `prlimit`, GCC, G++, and a JDK available on your Linux host. If
the PostgreSQL tools are installed outside your PATH, make their binary
directory available in PATH. For manual Bubblewrap setup, see the
[Bubblewrap documentation](https://github.com/containers/bubblewrap).

```sh
LOCAL_TESTING=1 ./labcast up --grader
```

This starts a checkout-specific PostgreSQL database, grading worker, and
grader. Open the test portal at `http://127.0.0.1:8080` on the same machine.
The launcher generates the shared key in `.labcast/grader.key` and configures
the URL automatically. Create your test teacher or operator
again for this database, then start an exam and submit a sample answer as a
guest. The SQLite and PostgreSQL modes have separate accounts and data.
For real student submissions, use the production grader on a private host.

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

Use a Linux VM with Docker Compose, a stable public address, and a DNS name
for LabCast. Deploy the grader on a private Linux VM with Docker and the
gVisor `runsc` runtime. Set up SMTP for invitations, verification, and
password resets. If you enable Google sign-in, register this OAuth callback
for each deployment hostname.

```text
https://<host>/accounts/auth/google/login/callback/
```

Copy `.env.example` to a protected file and fill in the deployment settings.

| Setting                                                                                    | What to configure                                                                  |
| ------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------- |
| `LABCAST_PUBLIC_HOST`, `LIVEKIT_NODE_IP`                                                   | The DNS hostname without a scheme or port, and the IP that browsers use for media. |
| `SECRET_KEY`, `POSTGRES_PASSWORD`                                                          | Separate random secrets for Django and PostgreSQL.                                 |
| `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`                                                    | Generate a fresh pair for each deployment using the [command above](#configure-and-start). |
| `GRADER_URL`, `GRADER_KEY`                                                                 | The private grader URL and the secret shared with the grader service.              |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | Your SMTP server and sender settings.                                              |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`                                                 | Credentials for Google sign-in.                                                    |
| `TURN_SECRET`                                                                              | The secret shared with the separately deployed coturn relay.                       |

```sh
export LABCAST_ENV_FILE=/secure/location/labcast.env
./labcast production config --quiet
./labcast production up -d --build
./labcast production ps
./labcast production exec django /opt/labcast/bin/python manage.py check --deploy
./labcast production exec django /opt/labcast/bin/python manage.py bootstrap_operator --email operator@example.edu
```

The production launcher uses [compose.production.yml](compose.production.yml).
A one-off service applies migrations before Django and the worker start.
The launcher starts the worker. The private grader gateway must be set up
on its own Linux host using the runbook.
Caddy uses TCP 80 for HTTP and TCP 443 for HTTPS. LiveKit accepts media on TCP
7881 and UDP 7882. For TURN fallback, configure coturn with trusted TLS on
TCP 5349 on the same hostname. Keep Django, LiveKit signaling, PostgreSQL,
and Redis on the private Compose network. Allow access to the grader's
TCP 8090 only from the application host.

Check `/ready/` over HTTPS to confirm Django can reach PostgreSQL and Redis.
Verify the private grader separately. Sign in with the operator email once
bootstrap completes and use **Teacher invitations** in the account menu.
Enter a legacy teacher's username when inviting that account to preserve
its batches, classes, and exams.

Keep the deployment private until you have verified SMTP and configured
OAuth, screen sharing and TURN, sandbox grading in all four languages, backup
and restore, and the launch load and usability targets. Follow the
[production runbook](docs/production.md) for grader setup, ports, migration,
rollback, monitoring, and release tests.

## Verified exams on a LAN

Run the production stack and grader on the LAN. Point the LabCast hostname
to the LAN server in local DNS and set `LIVEKIT_NODE_IP` to its reachable LAN
address. Use Caddy's internal CA and install the root certificate on
classroom devices. The [verified LAN procedure](docs/production.md#staging-infrastructure)
covers the Caddy configuration override and certificate setup.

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

2. **Give students access.** Open **Private student access** from the class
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
   hidden tests as needed. Use **Review and start** to preview the student
   view before locking the questions and opening the exam.
5. **Turn in and review.** Students can run samples, save drafts in Python,
   C, C++, or Java, and turn in their latest saved work. The grader
   evaluates submissions and the teacher can check progress, review
   results, and export grades. Historical browser grades are marked
   unverified.

| Page                             | Path                                                    |
| -------------------------------- | ------------------------------------------------------- |
| Guest access and teacher sign-in | `/accounts/login/`                                      |
| Teacher dashboard and batches    | `/dashboard/`, `/dashboard/batches/`                    |
| Teacher invitations              | `/accounts/invitations/`                                |
| Class controls and attendance    | `/classes/<code>/`                                      |
| Exam builder and monitor         | `/dashboard/exams/<pk>/edit/`, `/dashboard/exams/<pk>/` |
| Student class and exam pages     | `/<code>/`, `/exam/<code>/`                             |
| Liveness and readiness checks    | `/health/`, `/ready/`                                   |

## Test from another network

For a temporary multi-device test, install `cloudflared` and configure
`CLOUDFLARE_TURN_KEY_ID` and `CLOUDFLARE_TURN_API_TOKEN` in `.env`. Create
the test teacher first, then set `DEBUG=False` and `SECURE_COOKIES=True`.
Rerun `./labcast up` and start `./labcast tunnel` in a second terminal. The
script adds the HTTPS origin to the app settings. For the native stack,
prefix both commands with `LOCAL_TESTING=1`. Use `./labcast tunnel-stop` to stop
the tunnel.

Open the printed origin as the teacher and generate the private student
link there. Check that the browser opens a WebSocket under `/livekit` and
that media plays on a device outside the LAN. Use the production stack for a
stable public deployment.

## Development

Run the project checks from the repository root.

```sh
./check-before-commit.py
```

For backend tests and migrations, run the following from `backend/` with
`uv`.

```sh
uv sync --locked
uv run pytest
uv run manage.py makemigrations
```

Django code lives in `backend/`, proxy settings in `caddy/`, media settings
in `livekit/`, and the isolated grading service in `grader/`.

## License

MIT. See [LICENSE](LICENSE).
