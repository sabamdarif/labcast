<!--
SPDX-License-Identifier: MIT
SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
Production deployment and cutover procedures.
-->

# Public release and verified LAN exams

## Staging infrastructure

Use a Linux VM with systemd, a public IPv4 address, and a DNS record for
the LabCast hostname. Keep PostgreSQL, Redis, gunicorn, and LiveKit signaling
on the Compose network. Expose TCP 80/443 for Caddy, TCP 7881 and UDP 7882 for
LiveKit, and TCP 5349 for TURN/TLS. Use the same hostname for HTTPS, signaling,
and TURN.

For TURN, run coturn on the app VM with a publicly trusted certificate for
the same hostname. Use TCP TLS port 5349, TURN REST authentication with the
same random `TURN_SECRET` in LabCast and coturn, and a restricted relay range.
Configure the relay to reach only the LiveKit media address. Set per-user
allocation quotas and deny private and loopback peer ranges. Keep plaintext
TURN listeners off the public interface. Manage and reload the TURN
certificate independently from the container filesystem. Force relay mode
in a browser on an external network to verify that the configured peer and
relay rules permit the real media path.

Run `./labcast setup` from an interactive terminal. It prompts for the domain,
media IP, and optional SMTP, Google OAuth, and TURN settings. It generates the
database password, Django secret, and LiveKit keys, then registers
`labcast.service`. Run the wizard with access to `sudo` or as an administrator.
Use a separate Google client for staging and register the exact callback
`https://<host>/accounts/auth/google/login/callback/`. Deploy on a private
staging network or restrict access at the firewall before DNS cutover.

```sh
./labcast setup
./labcast up
./labcast production ps
./labcast manage check --deploy
./labcast manage bootstrap_operator --email operator@example.edu
```

Sign in with the operator email and open **Teacher invitations** from the
account menu. Send yourself an invite on staging to verify delivery,
confirmation, password reset, and Google onboarding. A teacher can link
Google after signing in from **Connected sign-in methods**. For an existing
teacher, provide their legacy username when inviting them so the invite
verifies their address without changing their account ID.

For verified LAN exams, deploy the same PostgreSQL, Redis, and worker on
the LAN. Point the LabCast hostname at the LAN server in classroom DNS and set
`LIVEKIT_NODE_IP` to the server's LAN address. Copy `caddy/Caddyfile.public` and
put `tls internal` inside the site block, then set `LABCAST_CADDYFILE` in the
production env file to that copy and install the Caddy root CA on classroom
browsers before class.
Google and SMTP settings can be empty in this mode. A previously verified
teacher can sign in with email and password without internet access.
Load the app and service images before taking the network offline.

## Cutover and rollback

1. Copy the selected SQLite database with its writer stopped. Keep an
   untouched backup. Remove stale sessions from the import by omitting them
   from the export. Compare user emails case-insensitively and resolve
   missing and duplicate addresses using legacy invitations.
2. Against the copy, migrate the SQLite schema and export the application
   fixtures. Create the target schema with the staging migration service.
   Load into an empty PostgreSQL database and verify counts and sample
   record relationships. Freeze writes for the final export and import.
3. Test backups in a separate database and record the restoration time.
   Take a PostgreSQL backup immediately before switching traffic. Keep
   maintenance mode during the cutover checks. Use the previous tested
   images and restore into a separate database if rollback requires
   reversing the schema. Export writes made after cutover before restoring
   an older backup.
4. Alert on Django 5xx rates, worker retry and queue age, LiveKit connection
   failures, TURN allocations and bandwidth, disk usage, and failed backups.
   Keep classroom names, access credentials, and submission source out of
   request logs.

Use a monitoring account with read access to the maintenance queue. Check the
oldest job ready to run and the number of terminal job failures:

```sql
SELECT now() - min(COALESCE(j.scheduled_at, e.at))
       FILTER (WHERE j.status = 'todo') AS oldest_ready,
       count(*) FILTER (WHERE j.status = 'failed') AS failed_jobs
FROM procrastinate_jobs j
LEFT JOIN procrastinate_events e ON e.job_id = j.id AND e.type = 'deferred'
WHERE j.queue_name = 'maintenance'
  AND (j.status = 'failed' OR
       (j.status = 'todo' AND (j.scheduled_at IS NULL OR j.scheduled_at <= now())));
```

Alert when ready jobs remain stalled or when failures rise.
Use separate LiveKit and coturn metrics for media and relay bandwidth.

Example export on the source host, using the copied SQLite database and
valid local application settings:

```sh
cd backend
DB_PATH=/path/to/copy.sqlite3 uv run manage.py migrate --noinput
DB_PATH=/path/to/copy.sqlite3 uv run manage.py dumpdata accounts account socialaccount \
    classes attendance security exams \
    --all --output /secure/location/labcast.json
```

Import on the destination with
`./labcast production exec -T django /opt/labcast/bin/python manage.py loaddata --format=json - < labcast.json`.
Keep the export protected. Compare row counts, ownership, roster history, and
final submissions before inviting the legacy teachers.

## Acceptance before opening the site

Exercise teacher verification and Google sign-in, student join and reset,
screen share, network loss and recovery, and TURN fallback on staged clients.
Exercise each language and question mode in the exam workspace, verifying
code draft saves and final submissions.

Test 300 concurrent student sessions, including a room with 150 viewers.
Separately run a synchronized 300-student exam. Target p95 status requests
under 250 ms, p95 join-to-first-frame under 5 seconds with a teacher already
sharing, and under 0.5% server errors. Require no lost or duplicate final
submissions. Record the hardware, media bitrate, TURN share, languages, and
number of test cases.

Have three teachers new to LabCast each create a two-question exam with
visible and hidden cases and start it within five minutes without assistance.
Check guest entry on mobile and keyboard navigation. Keep the release private
until these gates pass.
