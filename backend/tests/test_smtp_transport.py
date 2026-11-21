# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Send a real verification message to an isolated TLS SMTP test server."""

import ssl
from base64 import b64encode
from email import message_from_bytes
from socketserver import StreamRequestHandler, TCPServer
from subprocess import run
from threading import Thread

import pytest
from django.core.mail.backends.smtp import EmailBackend

from .test_account_security import PASSWORD


@pytest.mark.django_db
@pytest.mark.parametrize("transport", ["starttls", "ssl"])
def test_signup_sends_verification_over_authenticated_smtp(
    client, settings, tmp_path, monkeypatch, transport,
):
    cert, key = (tmp_path / name for name in ("cert.pem", "key.pem"))
    run([
        "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
        "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
        "-days", "1", "-keyout", str(key), "-out", str(cert),
    ], check=True, capture_output=True)
    tls_server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls_server.load_cert_chain(cert, key)
    tls_client = ssl.create_default_context(cafile=str(cert))
    monkeypatch.setattr(EmailBackend, "ssl_context", tls_client)
    received = []

    class SMTPHandler(StreamRequestHandler):
        def reply(self, line):
            self.wfile.write(line + b"\r\n")
            self.wfile.flush()

        def handle(self):
            self.reply(b"220 localhost")
            authenticated = False
            while command := self.rfile.readline().strip():
                verb, _, arguments = command.partition(b" ")
                verb = verb.upper()
                if verb == b"EHLO":
                    self.reply(b"250-localhost")
                    self.reply(b"250-STARTTLS")
                    self.reply(b"250 AUTH PLAIN")
                elif verb == b"STARTTLS":
                    self.reply(b"220 Ready for TLS")
                    self.connection = tls_server.wrap_socket(self.connection, server_side=True)
                    self.rfile = self.connection.makefile("rb")
                    self.wfile = self.connection.makefile("wb")
                elif verb == b"AUTH" and arguments == b"PLAIN " + b64encode(
                    b"\0test-user\0test-password",
                ):
                    authenticated = True
                    self.reply(b"235 Authenticated")
                elif verb in {b"MAIL", b"RCPT"} and authenticated:
                    self.reply(b"250 OK")
                elif verb == b"DATA" and authenticated:
                    self.reply(b"354 End with a single dot")
                    lines = []
                    while (line := self.rfile.readline()) and line != b".\r\n":
                        lines.append(line)
                    received.append(message_from_bytes(b"".join(lines)))
                    self.reply(b"250 Accepted")
                elif verb == b"QUIT":
                    self.reply(b"221 Goodbye")
                    return
                else:
                    self.reply(b"550 Rejected")

    with TCPServer(("127.0.0.1", 0), SMTPHandler) as server:
        if transport == "ssl":
            server.socket = tls_server.wrap_socket(server.socket, server_side=True)
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            settings.MAILERS = {"default": {
                "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
                "OPTIONS": {
                    "host": "localhost", "port": server.server_address[1],
                    "username": "test-user", "password": "test-password",
                    "use_ssl": transport == "ssl", "use_tls": transport == "starttls",
                    "timeout": 3,
                },
            }}
            response = client.post("/accounts/signup/", {
                "email": "teacher@example.test", "password1": PASSWORD, "password2": PASSWORD,
            })
        finally:
            server.shutdown()
            worker.join()
    assert response.status_code == 302
    assert len(received) == 1
    assert received[0]["To"] == "teacher@example.test"
    assert "verification code" in str(received[0].get_payload())
