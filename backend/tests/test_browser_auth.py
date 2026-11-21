# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Exercise the rendered account flows with Chromium and a virtual authenticator."""

import json
import os
from urllib.parse import parse_qs, urlsplit

import pytest
from django.core import mail
from django.urls import reverse

from accounts.models import User

from .test_account_security import PASSWORD, verification_code

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(os.environ.get("RUN_BROWSER_TESTS") != "1", reason="Opt-in Chromium tests"),
]


@pytest.fixture
def browser_server(transactional_db, settings):
    from pytest_django.live_server_helper import LiveServer

    settings.SECURE_SSL_REDIRECT = False
    settings.WHITENOISE_USE_FINDERS = True
    server = LiveServer("localhost")
    yield server
    server.stop()


@pytest.fixture
def browser_teacher():
    return User.objects.create_user("browser-key", password=PASSWORD, is_teacher=True)


@pytest.fixture
def browser_page(browser_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=os.environ.get("BROWSER_EXECUTABLE"),
            args=["--no-sandbox"],
        )
        context = browser.new_context()
        page = context.new_page()
        page.set_default_timeout(10000)
        yield page, context, browser_server.url
        browser.close()


def sign_in(page, origin, user):
    page.goto(origin + "/accounts/login/?role=teacher")
    page.locator("#teacher-username").fill(user.email)
    page.locator("#teacher-password").fill(PASSWORD)
    page.locator('#teacher-form button[type="submit"]').click()
    page.wait_for_url("**/dashboard/")


def reauthenticate(page):
    if "/reauthenticate/" in page.url:
        page.locator('input[name="password"]').fill(PASSWORD)
        page.locator('button[type="submit"]').first.click()


def test_signup_mobile_layout_and_csp(browser_page):
    page, _, origin = browser_page
    violations = []
    page.expose_function("captureCspViolation", lambda value: violations.append(value))
    page.add_init_script("""document.addEventListener('securitypolicyviolation', event => {
      window.captureCspViolation(event.effectiveDirective + ':' + event.blockedURI);
    });""")
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(origin + "/accounts/signup/")
    page.locator('[name="email"]').fill("browser@example.test")
    page.locator('[name="password1"]').fill(PASSWORD)
    page.locator('[name="password2"]').fill(PASSWORD)
    page.locator('button[type="submit"]').click()
    page.wait_for_url("**/confirm-email/**")
    page.locator('[name="code"]').fill(verification_code())
    page.locator('button[type="submit"]').first.click()
    page.wait_for_url("**/dashboard/")
    page.goto(origin + "/accounts/settings/")
    assert page.get_by_role("heading", name="Account settings").is_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not violations
    assert mail.outbox


def test_passkey_registration_login_and_replay(browser_teacher, browser_page):
    page, context, origin = browser_page
    cdp = context.new_cdp_session(page)
    cdp.send("WebAuthn.enable")
    cdp.send("WebAuthn.addVirtualAuthenticator", {"options": {
        "protocol": "ctap2", "transport": "internal", "hasResidentKey": True,
        "hasUserVerification": True, "isUserVerified": True,
        "automaticPresenceSimulation": True,
    }})
    sign_in(page, origin, browser_teacher)
    page.goto(origin + reverse("mfa_add_webauthn"))
    reauthenticate(page)
    page.locator('[name="name"]').fill("Browser test passkey")
    page.locator('[name="passwordless"]').check()
    page.locator("#mfa_webauthn_add").click()
    page.wait_for_url("**/recovery-codes/")
    codes = page.locator("#recovery_codes").input_value()
    assert len(codes.split()) == 10
    with page.expect_download() as download:
        page.get_by_role("button", name="Download codes").click()
    assert download.value.path().read_text() == codes
    page.reload()
    assert not page.locator("#recovery_codes").is_visible()
    page.goto(origin + reverse("mfa_list_webauthn"))
    assert page.get_by_text("Browser test passkey").is_visible()
    page.goto(origin + "/accounts/auth/logout/")
    page.locator('button[type="submit"]').first.click()
    page.goto(origin + "/accounts/login/?role=teacher")
    captured = []
    page.on("request", lambda req: captured.append(req) if (
        req.method == "POST" and "/webauthn/login/" in req.url
    ) else None)
    page.locator("#passkey_login").click()
    page.wait_for_url("**/dashboard/")
    assert captured
    assertion = captured[-1].post_data
    assert assertion
    assert context.browser
    second = context.browser.new_context()
    other = second.new_page()
    other.goto(origin + "/accounts/login/?role=teacher")
    csrf = other.locator('#mfa_login input[name="csrfmiddlewaretoken"]').input_value()
    credential = json.loads(parse_qs(assertion)["credential"][0])
    login_url = origin + reverse("mfa_login_webauthn")
    assert second.request.get(login_url, headers={"Accept": "application/json"}).ok
    response = second.request.post(login_url, form={
        "csrfmiddlewaretoken": csrf, "credential": json.dumps(credential),
    }, max_redirects=0)
    assert response.status == 302
    assert urlsplit(response.headers["location"]).path == reverse("account_login")
    assert second.request.get(origin + "/dashboard/", max_redirects=0).status == 302
    second.close()



def test_cancelled_passkey_shows_recoverable_error(browser_page):
    page, _, origin = browser_page
    page.goto(origin + "/accounts/login/?role=teacher")
    page.evaluate("""() => {
      navigator.credentials.get = async () => {
        throw new DOMException('Cancelled', 'NotAllowedError');
      };
    }""")
    page.locator("#passkey_login").click()
    page.get_by_role("alert").filter(has_text="cancelled").wait_for()
    assert "/accounts/login/" in page.url
