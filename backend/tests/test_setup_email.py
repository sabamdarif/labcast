# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif
"""Exercise Gmail and custom SMTP setup without external services."""

import os
from pathlib import Path
from subprocess import run

import pytest
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]


def configure_email(tmp_path, answers, initial=""):
    env_file = tmp_path / ".env.local"
    env_file.write_text(initial)
    replies = tmp_path / "replies"
    replies.write_text("\n".join(answers) + "\n")
    result = run(
        ["bash", "-c", """
source ./labcast help >/dev/null
source ./scripts/setup.sh
setup_env="$1"
exec 9<"$2"
_dialog() { local answer; IFS= read -r answer <&9 || return 1; printf '%s' "$answer"; }
_dialog_width() { printf '80'; }
_setup_smtp
""", "setup-email-test", str(env_file), str(replies)],
        cwd=ROOT, env=dict(os.environ, LOCAL_TESTING="1"), capture_output=True, text=True,
    )
    return result, dotenv_values(env_file)


@pytest.mark.parametrize("keep_password", [False, True])
def test_gmail_setup_configures_transport_and_sender(tmp_path, keep_password):
    initial = "EMAIL_HOST_USER='teacher@gmail.com'\nEMAIL_HOST_PASSWORD='abcdefghijklmnop'\n"
    result, env = configure_email(
        tmp_path, ["gmail", "teacher@gmail.com", "" if keep_password else "abcd efgh ijkl mnop"],
        initial if keep_password else "",
    )
    assert result.returncode == 0, result.stderr
    assert env["EMAIL_HOST"] == "smtp.gmail.com"
    assert env["EMAIL_PORT"] == "587"
    assert env["EMAIL_USE_TLS"] == "true"
    assert env["EMAIL_USE_SSL"] == "false"
    assert env["EMAIL_HOST_USER"] == "teacher@gmail.com"
    assert env["EMAIL_HOST_PASSWORD"] == "abcdefghijklmnop"
    assert env["DEFAULT_FROM_EMAIL"] == "LabCast <teacher@gmail.com>"
    assert "abcdefghijklmnop" not in result.stdout + result.stderr


def test_custom_smtp_setup_keeps_provider_settings(tmp_path):
    result, env = configure_email(tmp_path, [
        "custom", "smtp.example.test", "465", "ssl", "smtp-user", "smtp-password",
        "LabCast <teacher@example.test>",
    ])
    assert result.returncode == 0, result.stderr
    assert env["EMAIL_HOST"] == "smtp.example.test"
    assert env["EMAIL_PORT"] == "465"
    assert env["EMAIL_USE_TLS"] == "false"
    assert env["EMAIL_USE_SSL"] == "true"
    assert env["EMAIL_HOST_USER"] == "smtp-user"
    assert env["EMAIL_HOST_PASSWORD"] == "smtp-password"
    assert env["DEFAULT_FROM_EMAIL"] == "LabCast <teacher@example.test>"


def test_gmail_setup_rejects_invalid_app_password_without_saving(tmp_path):
    result, env = configure_email(tmp_path, ["gmail", "teacher@gmail.com", "invalid"])
    assert result.returncode != 0
    assert "16 letters or numbers" in result.stderr
    assert not env
