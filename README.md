<!--
SPDX-License-Identifier: MIT
SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
Overview, usage, and deployment instructions for LabCast.
-->

# LabCast

LabCast is a browser app for college labs and classrooms. Teachers share
their screen, give coding exercises, and run exams. Students join with their
own accounts and see attendance, marks, and feedback on their dashboard.

Use the public LabCast site or host your own, including on a school LAN
without internet. Python, C, C++, and Java code runs on the student's device.
Scripts, fonts, and coding tools are served locally.

### Teachers

1. Choose **Teacher Sign In**, then **Create account**. Use a password of at
   least 15 characters and verify your email with the code sent to your inbox.
2. Create a batch and import a student CSV with `roll,name,email` columns.
3. Open **Student List**, choose **Create setup link**, and share it with the
   batch. Students must activate their accounts before joining.
4. Start a class and select **Share Screen**. Share the room link or code.
   Use **Practice question builder** to add coding exercises during class.
5. For an exam, add questions, choose the allowed languages, then select
   **Publish & Start**. Use simple programs or class/function questions with
   tests. End the exam before publishing results.
6. Open submissions to review code, leave comments, and mark answers
   **Correct** or **Incorrect**. Select **Publish results** to share feedback.

Example roster:

```csv
roll,name,email
21CS014,Saba Khan,saba@college.example
21CS022,Ali Raza,ali@college.example
```

### Students

1. Open your batch setup link. Verify your roster email and choose a password
   of at least 8 characters. Your name comes from the roster.
2. Choose **Student Sign In**, then open the class or exam link. You can also
   enter a class code on your dashboard.
3. Use **Run** to try code, then submit your answer. Check **Classes** and
   **Exams** on your dashboard for history and published results.

The browser terminal runs Alpine Linux. Exam terminals have no internet
access. Terminal files are lost when you reload, close the page, or end the
session. See the [usage guide](docs/usage.md) for input, tests, and grading.

## Choose a deployment

| Mode                                    | Use it for                          |
| --------------------------------------- | ----------------------------------- |
| [Local Docker](#local-docker)           | Development and classroom tests     |
| [Without Docker](#local-without-docker) | Development with local processes    |
| [Production](#production-or-staging)    | Public access and exams             |
| [LAN exams](#exams-on-a-lan)            | Exams without internet during class |

Self-hosting needs Linux, trusted HTTPS, and SMTP for email delivery. Setup
needs internet to download missing tools and images. Prepare these before
taking a server offline.

Caddy handles HTTPS and `/livekit` signaling. Video goes directly between
browsers and LiveKit, never through Django. Local modes use SQLite;
production uses PostgreSQL. Both use Redis and a background worker.

## Local Docker

Install Docker and Docker Compose, then run:

```sh
git clone https://github.com/sabamdarif/labcast.git
cd labcast
./labcast setup --lan
./labcast up
```

Setup asks for hostnames and email settings, then saves them in `.env`.
Open the HTTPS URL printed by `up`. Use `https://localhost` on the server.
For other devices, follow the [local setup guide](docs/local.md).

## Local without Docker

From the cloned repository, run as your regular user:

```sh
LOCAL_TESTING=1 ./labcast setup
LOCAL_TESTING=1 ./labcast up
```

Open `https://localhost:8443`. Settings stay in `.env.local`, separate from
Docker settings. Setup prepares local tools and the Python environment.
See [local setup](docs/local.md) for certificates, ports, and dependencies.

## Production or staging

Use a Linux VM with systemd, a stable public address, and a DNS name for
LabCast. Setup needs administrator access.

```sh
./labcast setup
./labcast up
./labcast production ps
```

Setup saves settings in `.env` and enables `labcast.service` to start at boot.
Follow the [production guide](docs/production.md) for ports, backups, upgrades,
and release checks. Keep the site private until those checks pass.

## Exams on a LAN

Use the production stack with local DNS and trusted HTTPS. Download images,
verify teachers, and activate students before going offline. Follow the
[LAN exam steps](docs/production.md#exams-on-a-lan).

## Daily commands

| Command             | Action                                               |
| ------------------- | ---------------------------------------------------- |
| `./labcast up`      | Start services and print URLs                        |
| `./labcast down`    | Stop services, keep data                             |
| `./labcast restart` | Restart services, keep data                          |
| `./labcast logs`    | Follow logs                                          |
| `./labcast check`   | Check settings, assets, ports, and LAN media address |
| `./labcast urls`    | Print site URLs                                      |

For native mode, prefix commands with `LOCAL_TESTING=1`. Press **Ctrl+C** to
leave logs without stopping services. **`./labcast clean` is destructive.**

## More help

- [Usage](docs/usage.md): accounts, practice, grading, and terminal controls.
- [Local setup](docs/local.md): email, HTTPS, firewall, and tunnel tests.
- [Production](docs/production.md): deployment, LAN exams, and backups.
- [Development](docs/development.md): automated and browser tests.
- [Offline assets](scripts/README.md): update bundled browser tools.

## Page paths

| Page                          | Path                          |
| ----------------------------- | ----------------------------- |
| Student and teacher sign-in   | `/accounts/login/`            |
| Student dashboard             | `/students/`                  |
| Teacher dashboard             | `/dashboard/`                 |
| Batches                       | `/dashboard/batches/`         |
| After-class submissions       | `/dashboard/submissions/`     |
| Account settings              | `/accounts/settings/`         |
| Teacher invitations           | `/accounts/invitations/`      |
| Class controls and attendance | `/classes/<code>/`            |
| Exam builder                  | `/dashboard/exams/<pk>/edit/` |
| Exam monitor                  | `/dashboard/exams/<pk>/`      |
| Student class                 | `/<code>/`                    |
| Student exam                  | `/exam/<code>/`               |
| Liveness and readiness checks | `/health/`, `/ready/`         |

## Development

Run `./check-before-commit.py` from the repository root before committing.
Django code is in `backend/`, proxy settings in `caddy/`, and media settings
in `livekit/`. See the [test guide](docs/development.md) for individual checks.

## License

MIT. See [LICENSE](LICENSE).
