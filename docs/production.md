<!--
SPDX-License-Identifier: MIT
SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
Production setup, LAN exams, upgrades, and release checks.
-->

# Production and LAN exams

## Set up the server

Use a Linux VM with systemd, a stable public IPv4 address, and a DNS name.
Run setup in an interactive terminal with administrator access. It asks for
the hostname, media IP, SMTP, and optional Google and TURN settings.

```sh
./labcast setup
./labcast up
./labcast production ps
./labcast manage check --deploy
./labcast manage bootstrap_operator --email operator@example.edu
```

Setup saves secrets in a protected `.env` and enables `labcast.service` at
boot. To use another env file, export `LABCAST_ENV_FILE` with its path before
running commands. Startup uses `compose.production.yml` and applies migrations
before Django and the worker start. Check `/ready/` over HTTPS for database
and Redis access.

Sign in with the operator email and open **Teacher invitations**. Test an
invite on staging. For an existing teacher, include their old username to
keep the same account and classroom history. Public signup also works after
email verification; invitations are optional.

Use a separate Google client for staging. Register the exact callback:

```text
https://<host>/accounts/auth/google/login/callback/
```

Keep staging private with a private network or firewall until release checks
pass. See [local setup](local.md#email) for SMTP help.

## Network and HTTPS

| Service              | Public ports               |
| -------------------- | -------------------------- |
| Caddy HTTP and HTTPS | TCP 80 and 443             |
| LiveKit media        | TCP 7881 and UDP 7882      |
| coturn fallback      | TCP 5349 for TURN over TLS |

Use the same hostname for HTTPS, LiveKit signaling, and TURN. Keep Django,
LiveKit signaling, PostgreSQL, and Redis on the private Compose network.

For coturn, use a publicly trusted certificate and the same random
`TURN_SECRET` in LabCast and coturn. Limit the relay port range and per-user
allocations. Allow only the LiveKit media address as a peer; deny other
private and loopback peers. Do not expose plaintext TURN listeners. Manage
certificate renewal and reloads outside the container filesystem. From an
external network, force browser relay mode to test the real video path.

For a custom Caddyfile, keep the signaling authorization and static routes
from `caddy/Caddyfile.public`. Authorization needs plain HTTP before the
WebSocket upgrade. Static files are in `/srv/static` in the production image.
Proxy `/room-events/` to Django and allow long-lived event streams.

## Exams on a LAN

1. Use the production stack with PostgreSQL, Redis, and the worker.
2. Point the LabCast hostname to the server in local DNS. Set
   `LIVEKIT_NODE_IP` to its reachable LAN address.
3. Copy `caddy/Caddyfile.public` and add `tls internal` inside the site block.
   Set `LABCAST_CADDYFILE` in the production env file to that copy.
4. Install Caddy's root CA on classroom devices before class.
5. Download images and assets, configure SMTP, verify teachers, and activate
   students before going offline. They can then sign in with passwords.

Google sign-in and email delivery need internet. An unavailable SMTP server
does not block password or passkey sign-in for verified teachers, but missing
SMTP settings prevent startup.

## Upgrade safely

- Deploy between classes and exams so students load the new browser scripts.
- Back up the database before migrations. Rerun setup, then use
  `./labcast restart` to apply settings. `down` and `restart` keep data volumes.
- Keep all SMTP settings and exactly one enabled TLS mode: `EMAIL_USE_TLS`
  or `EMAIL_USE_SSL`.
- Back up `MFA_ENCRYPTION_KEY` separately. Do not replace it: losing it makes
  saved authenticator secrets and recovery codes unreadable.
- Run `./labcast manage audit_accounts`. It reports email problems without
  changing accounts. Review old verification claims and fix duplicates
  manually; do not merge or delete accounts just to pass migration.
- Invite old unverified teacher accounts with their usernames. Invitations
  keep ownership but cannot replace a different verified email address.
- Set `LABCAST_TIME_ZONE` to the campus IANA time zone, such as `Asia/Kolkata`.
  Add missing roster emails and ask students to activate. Old shared codes
  and guest links no longer work; attendance and saved answers are kept.
- If upgrading from Procrastinate, drain its queue and stop the old worker.
  Keep its PostgreSQL tables during the upgrade.

## Move SQLite data to PostgreSQL

1. Stop the source database writer. Copy SQLite and keep an untouched backup.
2. Migrate and export from the copy with valid local settings. Omit stale
   login sessions. Resolve missing emails and case-insensitive duplicates.

    ```sh
    cd backend
    DB_PATH=/path/to/copy.sqlite3 uv run manage.py migrate --noinput
    DB_PATH=/path/to/copy.sqlite3 uv run manage.py dumpdata \
        accounts account socialaccount mfa usersessions \
        classes attendance security exams \
        --all --output /secure/location/labcast.json
    ```

3. Create the target schema using the production migration service, then load
   the export into an empty PostgreSQL database on the destination:

    ```sh
    ./labcast production exec -T django /opt/labcast/bin/python manage.py \
        loaddata --format=json - < /secure/location/labcast.json
    ```

4. Check row counts, ownership, roster history, and final submissions.
   Keep exports protected. Stop writes during the final export and import.

## Backups and rollback

Test a restore in a separate database and record how long it takes. Take a
PostgreSQL backup just before switching traffic. Keep users out while checking
the switch. If rollback needs an older schema, use the previous tested images
and restore into a separate database. Save any writes made after the switch
before restoring an older backup.

## Monitoring

Alert on server errors, worker retries, old queued jobs, missing worker
heartbeats, LiveKit failures, TURN usage, disk space, and failed backups.
Use `./labcast manage rqstats` and worker logs to check jobs. Django-RQ uses
persistent Redis data separate from the cache. Keep its dashboard private.
Do not log classroom names, credentials, or submission code.

## Release checks

- Test real email delivery, verification, password resets, Google sign-in,
  MFA and recovery, passkeys, email changes, and session sign-out.
- Test student activation, join, and reset; screen sharing; network recovery;
  and TURN fallback. Check every language and question type, draft saves,
  and final submissions.
- Leave a class and exam idle for five minutes. After entry, expect no
  recurring status or results requests. Event-stream keepalives are allowed.

Start load tests with 25 students, then 100, 300, and double until a target
fails. Test joins, idle rooms, simultaneous practice submissions, exam
turn-in, and video separately. Record CPU, memory, database work, bandwidth,
errors, and the first limit reached, with and without video.

Before release, test 300 student sessions with a 150-viewer room and a
separate 300-student exam. Use these targets. For timings, p95 means 95% finish
within the listed limit.

| Check                                              | Target          |
| -------------------------------------------------- | --------------- |
| Live Challenge appears                             | Under 1 second  |
| Status snapshot                                    | Under 250 ms    |
| Join to first video frame, teacher already sharing | Under 5 seconds |
| Server errors                                      | Under 0.5%      |
| Lost or duplicate final submissions                | None            |

Record hardware, video bitrate, TURN use, languages, and test-case counts.
Have three new teachers each create and start a two-question exam with visible
and hidden cases within five minutes without help. Check mobile sign-in and
keyboard navigation. Keep the site private until these checks pass.
