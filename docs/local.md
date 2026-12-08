<!--
SPDX-License-Identifier: MIT
SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
Local setup, email, HTTPS, and network troubleshooting.
-->

# Local setup

Use the [README](../README.md#local-docker) to start Docker or native mode.
Run setup in an interactive terminal. It can install missing packages on
Debian, Ubuntu, and Arch-based hosts; other hosts get a dependency list.
Rerunning setup keeps existing secrets. Restart after changing settings.

## Email

SMTP is required in every mode for signup, verification, and password resets.
Emails are sent, not printed in logs. Use `.env` for Docker or `.env.local`
for native mode. Setup protects these files so only the owner can read them.

Choose **Gmail** in setup and enter the sending address and a
[Google app password](https://myaccount.google.com/apppasswords). This needs
Google 2-Step Verification. Spaces in the app password are accepted.
For another provider, choose **Other SMTP provider**.

For manual Gmail settings:

```dotenv
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=true
EMAIL_USE_SSL=false
EMAIL_HOST_USER=your-address@gmail.com
EMAIL_HOST_PASSWORD=<your-app-password>
DEFAULT_FROM_EMAIL="LabCast <your-address@gmail.com>"
```

The Google sign-in client secret is a different credential.

## HTTPS on classroom devices

1. Give the server a stable LAN address, preferably on wired Ethernet.
2. Set up local DNS, such as `labcast.home.arpa`, pointing to that address.
   Add the hostname during setup.
3. After starting Caddy, install its public root CA certificate in each
   device's operating system or browser trust store.
4. Open the HTTPS hostname. Use the same hostname and port when creating and
   opening batch setup links.

For Docker, copy the public certificate with:

```sh
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt \
    ./labcast-local-root.crt
```

In native mode, the certificate is at
`.labcast/caddy-data/caddy/pki/authorities/local/root.crt`.
See [Caddy local HTTPS][caddy-https] for certificate trust instructions.

The launcher updates the media address and allowed hosts on startup. Use
`NODE_IP=192.168.1.100 ./labcast up` to pin the address if needed.
It also adds `<dashed-ip>.nip.io`, such as `192-168-0-140.nip.io`.
That hostname needs public DNS, so use local DNS for offline exams.

## Google sign-in

In [Google Cloud][google-clients], open **Google Auth Platform > Clients**.
Select the web client matching `GOOGLE_CLIENT_ID` and register the callback
for the HTTPS hostname and port you use. Native examples:

```text
https://localhost:8443/accounts/auth/google/login/callback/
https://<dashed-ip>.nip.io:8443/accounts/auth/google/login/callback/
```

Google rejects bare LAN IP origins. Use nip.io or a hostname registered with
the client. The scheme, hostname, port, path, and final slash must match
exactly. Use Caddy's HTTPS port, not Django's port 8000. Editing downloaded
client JSON does not change Google's registered callbacks.

## Firewall and video

Run `./labcast firewall` for Docker, or
`LOCAL_TESTING=1 ./labcast firewall` for native mode. This opens access from
any source IP and needs administrator access plus active UFW or firewalld.
No other launcher command adds firewall rules.

- Docker: TCP 80, 443, 7881 and UDP 7882.
- Native: TCP 8080, 8443, 7881 and UDP 7882.
- For another firewalld zone, use `./labcast firewall internal`, for example.
  Rules are both temporary and permanent. Pass native port overrides to both
  `up` and `firewall`.

If pages open but video fails, check `LIVEKIT_NODE_IP`, client network
isolation, and the LiveKit media ports. For startup failures, use
`./labcast logs`; in Docker, try `docker compose logs django` or
`docker compose logs livekit`. After editing `caddy/Caddyfile` or
`livekit/config/livekit.yaml`, run `./labcast up` to refresh mounted files.

## Native tools and data

Setup prepares `uv`, Caddy, LiveKit, and Python in `.labcast/`. It also needs
`redis-server`, `redis-cli`, Node.js 22.12 or newer, and npm. Startup syncs
Python dependencies with `backend/uv.lock`; an unchanged environment works
offline. If shutdown times out, retry `LOCAL_TESTING=1 ./labcast down`.

| Native listener   | Port | Override            |
| ----------------- | ---- | ------------------- |
| Caddy HTTP        | 8080 | `HOST_HTTP_PORT`    |
| Caddy HTTPS       | 8443 | `HOST_HTTPS_PORT`   |
| Caddy tunnel      | 8081 | `HOST_TUNNEL_PORT`  |
| Django            | 8000 | `HOST_DJANGO_PORT`  |
| LiveKit signaling | 7880 | `HOST_LIVEKIT_PORT` |
| LiveKit media TCP | 7881 | `HOST_RTC_TCP_PORT` |
| LiveKit media UDP | 7882 | `HOST_RTC_UDP_PORT` |

Native logs and tools stay in `.labcast/`; Redis data stays in
`.labcast/redis/`. SQLite is at `backend/data/labcast.db` in native mode and
`/data/labcast.db` in the Docker Django container. These databases are separate.
Stop both modes before copying SQLite files. `down` and `restart` keep data;
`clean` is destructive. `NO_DOCKER=1` is an alias for `LOCAL_TESTING=1`.

## Test from another network

Install `cloudflared`, then set `CLOUDFLARE_TURN_KEY_ID` and
`CLOUDFLARE_TURN_API_TOKEN` in your mode's env file. Create a verified teacher
and an activated student first.

Run `./labcast up`, then `./labcast tunnel` in a second terminal. For native
mode, prefix both with `LOCAL_TESTING=1`. The tunnel adds its HTTPS URL to the
app settings. Open that URL as the teacher and share a room link with the
student on another network. Check `/livekit` WebSocket access and video.
Stop with `./labcast tunnel-stop`, using the same mode prefix.

Use production for a permanent public site. The terminal's web relay uses the
same HTTPS origin and needs outbound TCP 80 and 443, not another public port.
Prepare dependencies and images before taking a classroom LAN offline.
See [offline assets](../scripts/README.md) to update bundled tools.

[caddy-https]: https://caddyserver.com/docs/automatic-https#local-https
[google-clients]: https://console.cloud.google.com/auth/clients
