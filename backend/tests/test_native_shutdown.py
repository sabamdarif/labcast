# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif
"""Check native shutdown waits for services and retains tracking on failure."""

import os
import sys
from pathlib import Path
from subprocess import run

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("shutdown", ["slow", "stuck"])
def test_native_stop_waits_for_exit_or_preserves_process_files(tmp_path, shutdown):
    service = tmp_path / "service.py"
    service.write_text("""
import signal
import sys
import time
from pathlib import Path

state = Path(sys.argv[1])

def stop(*args):
    time.sleep(6)
    (state / 'finished').touch()
    raise SystemExit(0)

signal.signal(signal.SIGTERM, stop if sys.argv[2] == 'slow' else signal.SIG_IGN)
(state / 'ready').touch()
while True:
    time.sleep(1)
""")
    result = run(
        ["bash", "-c", """
source ./labcast help >/dev/null
_native_launch django "$1" "$2" "$LABCAST_STATE_DIR" "$3"
service_pid="$(cat "$NATIVE_RUN_DIR/django.pid")"
trap '
    kill -KILL -- "-$service_pid" 2>/dev/null || true
    wait "$service_pid" 2>/dev/null || true
' EXIT
for ((i = 0; i < 500; i++)); do
    [ -f "$LABCAST_STATE_DIR/ready" ] && break
    command sleep 0.01
done
[ -f "$LABCAST_STATE_DIR/ready" ] || exit 1
if [ "$3" = stuck ]; then
    sleep() { :; }
    if _native_stop; then exit 1; fi
    [ "$(cat "$NATIVE_RUN_DIR/django.pid")" = "$service_pid" ]
    [ -s "$NATIVE_RUN_DIR/django.pid.start" ]
else
    _native_stop
    [ -f "$LABCAST_STATE_DIR/finished" ]
    [ ! -f "$NATIVE_RUN_DIR/django.pid" ]
    [ ! -f "$NATIVE_RUN_DIR/django.pid.start" ]
fi
""", "shutdown-test", sys.executable, str(service), shutdown],
        cwd=ROOT,
        env=dict(os.environ, LOCAL_TESTING="1", LABCAST_STATE_DIR=str(tmp_path)),
        capture_output=True, text=True, timeout=20,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert ("did not stop within 35 seconds" in result.stderr) == (shutdown == "stuck")


def test_native_stop_forces_livekit_on_second_sigterm(tmp_path):
    service = tmp_path / "livekit.py"
    service.write_text("""
import signal
import sys
import time
from pathlib import Path

state = Path(sys.argv[1])
terms = 0

def stop(*args):
    global terms
    terms += 1
    if terms >= 2:
        (state / 'forced').touch()
        raise SystemExit(0)

signal.signal(signal.SIGTERM, stop)
(state / 'ready').touch()
while True:
    time.sleep(1)
""")
    result = run(
        ["bash", "-c", """
source ./labcast help >/dev/null
_native_launch livekit "$1" "$2" "$LABCAST_STATE_DIR"
service_pid="$(cat "$NATIVE_RUN_DIR/livekit.pid")"
trap '
    kill -KILL -- "-$service_pid" 2>/dev/null || true
    wait "$service_pid" 2>/dev/null || true
' EXIT
for ((i = 0; i < 500; i++)); do
    [ -f "$LABCAST_STATE_DIR/ready" ] && break
    command sleep 0.01
done
[ -f "$LABCAST_STATE_DIR/ready" ] || exit 1
_native_stop
[ -f "$LABCAST_STATE_DIR/forced" ]
[ ! -f "$NATIVE_RUN_DIR/livekit.pid" ]
[ ! -f "$NATIVE_RUN_DIR/livekit.pid.start" ]
""", "livekit-shutdown-test", sys.executable, str(service)],
        cwd=ROOT,
        env=dict(os.environ, LOCAL_TESTING="1", LABCAST_STATE_DIR=str(tmp_path)),
        capture_output=True, text=True, timeout=20,
    )
    assert result.returncode == 0, result.stdout + result.stderr
