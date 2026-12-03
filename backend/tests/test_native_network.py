# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Check that native startup follows LAN address and host changes."""

import os
from pathlib import Path
from subprocess import run

import pytest

ROOT = Path(__file__).resolve().parents[2]
DETECTED = "192.168.50.20"
PUBLIC = "203.0.113.7"


def read_env(path):
    return dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)


@pytest.mark.parametrize(
    ("saved", "forced", "expected"),
    [
        ("10.229.148.88", "", DETECTED),
        (PUBLIC, "", PUBLIC),
        ("10.229.148.88", "192.168.50.99", "192.168.50.99"),
    ],
)
def test_native_start_refreshes_lan_address(tmp_path, saved, forced, expected):
    env_file = tmp_path / "env"
    env_file.write_text(
        f"LIVEKIT_NODE_IP={saved}\n"
        f"ALLOWED_HOSTS=localhost,127.0.0.1,labcast.local,{saved}\n"
        f"CSRF_TRUSTED_ORIGINS=https://localhost:8443,https://{saved}:8443\n"
    )
    env = dict(
        os.environ, LOCAL_TESTING="1", LABCAST_STATE_DIR=str(tmp_path), DETECTED=DETECTED
    )
    env.pop("NODE_IP", None)
    env.pop("LIVEKIT_NODE_IP", None)
    env.pop("DOMAIN", None)
    env.pop("HOST_HTTPS_PORT", None)
    if forced:
        env["NODE_IP"] = forced

    result = run(
        ["bash", "-c", """
source ./labcast help >/dev/null
ip() { printf '1.1.1.1 via 10.0.0.1 dev wlo1 src %s uid 1000\n' "$DETECTED"; }
ENV_FILE="$1"
_sync_node_ip
_sync_allowed_hosts
_sync_node_ip
_sync_allowed_hosts
""", "network-test", str(env_file)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    values = read_env(env_file)
    nip_host = expected.replace(".", "-") + ".nip.io"
    assert values["LIVEKIT_NODE_IP"] == expected
    assert values["ALLOWED_HOSTS"] == (
        f"localhost,127.0.0.1,labcast.local,{expected},{nip_host}"
    )
    assert values["CSRF_TRUSTED_ORIGINS"] == (
        f"https://localhost:8443,https://{expected}:8443,https://{nip_host}:8443"
    )
