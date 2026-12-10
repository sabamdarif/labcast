# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Exercise account flows, classroom input, and submissions in Chromium and Firefox."""

import json
import os
import re

import pytest
from allauth.mfa.totp.internal.auth import (
    format_hotp_value,
    hotp_value,
    yield_hotp_counters_from_time,
)
from django.core import mail
from django.urls import reverse

from accounts.models import User

from .test_account_security import PASSWORD, verification_code

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(os.environ.get("RUN_BROWSER_TESTS") != "1", reason="Opt-in browser tests"),
]


# Browser tests use WhiteNoise so worker headers match deployments.
@pytest.fixture
def browser_server(transactional_db, settings):
    from django.core.handlers.wsgi import WSGIHandler
    from pytest_django.live_server_helper import LiveServer

    class MiddlewareHandler(WSGIHandler):
        def __init__(self, _media_handler):
            super().__init__()

    settings.SECURE_SSL_REDIRECT = False
    settings.WHITENOISE_USE_FINDERS = True
    server = LiveServer("localhost", start=False)
    server.thread.static_handler = MiddlewareHandler
    server.start()
    yield server
    server.stop()


@pytest.fixture
def browser_teacher():
    return User.objects.create_user("browser-key", password=PASSWORD, is_teacher=True)


@pytest.fixture
def browser_page(browser_server, request):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        engine = getattr(request, "param", "chromium")
        browser = getattr(playwright, engine).launch(
            executable_path=os.environ.get("BROWSER_EXECUTABLE") if engine == "chromium" else None,
            args=["--no-sandbox"] if engine == "chromium" else [],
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
        page.locator('main form button[type="submit"]').click()


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("status", ["PENDING", "ACTIVE", "ENDED"])
def test_class_disconnect_warning_stays_hidden_until_needed(
    browser_teacher, browser_page, monkeypatch, theme, status,
):
    from classes.models import Batch, LabClass

    monkeypatch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
    page, _, origin = browser_page
    batch = Batch.objects.create(teacher=browser_teacher, name="Disconnect warning")
    room = LabClass.objects.create(teacher=browser_teacher, batch=batch, status=status)
    sign_in(page, origin, browser_teacher)
    page.goto(origin + reverse("classes:detail", args=[room.code]))
    page.evaluate("theme => document.documentElement.dataset.theme = theme", theme)
    notice = page.locator("#media-action-notice")
    assert not notice.is_visible()
    assert notice.evaluate("element => element.getBoundingClientRect().height") == 0
    notice.evaluate("""element => {
      element.textContent = 'The room server did not confirm the disconnect.';
      element.hidden = false;
    }""")
    assert notice.is_visible()
    notice.evaluate("element => element.hidden = true")
    assert not notice.is_visible()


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


@pytest.mark.parametrize("activated", [False, True])
def test_student_setup_posts_to_setup_url_and_sets_or_resets_password(
    browser_teacher, browser_page, monkeypatch, activated,
):
    from django.contrib.auth.hashers import check_password, make_password

    from accounts.models import StudentAccount
    from classes.models import Batch

    monkeypatch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
    page, _, origin = browser_page
    batch = Batch.objects.create(
        teacher=browser_teacher, name="Browser setup", setup_token="browser-student-setup",
    )
    account = StudentAccount.objects.create(
        email="ada@example.test", password=make_password(PASSWORD),
    ) if activated else None
    batch.students.create(
        roll_number="R01", name="Ada", email="ada@example.test", account=account,
    )
    setup_url = origin + reverse("students:setup", args=[batch.setup_token])
    page.goto(setup_url)
    page.locator("#setup-email").fill("ada@example.test")
    with page.expect_response(lambda response: response.request.method == "POST") as sent:
        page.get_by_role("button", name="Send verification code", exact=True).click()
    assert sent.value.url == setup_url
    assert sent.value.status == 200
    page.locator("#setup-activation-section").wait_for(state="visible")
    assert mail.outbox[-1].to == ["ada@example.test"]
    code = re.search(r"code is ([0-9]{6})", str(mail.outbox[-1].body))
    assert code
    page.locator("#setup-code").fill(code[1])
    page.locator("#new-password").fill("qevu4829")
    page.locator("#confirm-password").fill("qevu4829")
    page.get_by_role("button", name="Set or reset password", exact=True).click()
    target = reverse("accounts:login", query={"role": "student"}) if activated else reverse(
        "students:dashboard",
    )
    page.wait_for_url(origin + target)
    account = StudentAccount.objects.get(email="ada@example.test")
    assert check_password("qevu4829", account.password)
    assert account.session_version == (2 if activated else 1)


def test_student_edits_stay_on_roster_without_reloading(browser_teacher, browser_page, monkeypatch):
    from django.contrib.auth.hashers import make_password

    from accounts.models import StudentAccount
    from classes.models import Batch

    monkeypatch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
    page, _, origin = browser_page
    batch = Batch.objects.create(teacher=browser_teacher, name="Student edits")
    account = StudentAccount.objects.create(
        email="ada@example.test", password=make_password(PASSWORD),
    )
    student = batch.students.create(
        roll_number="101", name="Ada", email=account.email, account=account,
    )
    batch.students.create(roll_number="102", name="Other", email="other@example.test")
    sign_in(page, origin, browser_teacher)
    url = origin + reverse("batch-detail", args=[batch.pk]) + "#roster"
    page.goto(url)
    assert not page.locator("#student-edit-status").is_visible()
    page.evaluate("window.studentEditMarker = 'no-reload'")
    row = page.locator(f'tr[data-student-id="{student.pk}"]')
    row.get_by_role("button", name="Edit", exact=True).click()
    assert not page.locator("#edit-student-error").is_visible()
    page.locator("#edit-student-name").fill("Ada Updated")
    page.locator("#edit-student-email").fill("other@example.test")
    with page.expect_response(lambda response: response.request.method == "POST") as rejected:
        page.get_by_role("button", name="Save changes", exact=True).click()
    assert rejected.value.status == 400
    page.locator("#edit-student-error").wait_for(state="visible")
    assert "already assigned" in page.locator("#edit-student-error").inner_text()
    assert page.locator("#edit-student-name").input_value() == "Ada Updated"
    assert page.evaluate("window.studentEditMarker") == "no-reload"
    assert page.url == url
    assert page.locator("#edit-student-modal").is_visible()

    page.locator("#edit-student-roll").fill("101-A")
    page.locator("#edit-student-email").fill("corrected@example.test")
    with page.expect_response(lambda response: response.request.method == "POST") as saved:
        page.get_by_role("button", name="Save changes", exact=True).click()
    assert saved.value.status == 200
    page.locator("#student-edit-status").wait_for(state="visible")
    assert page.evaluate("window.studentEditMarker") == "no-reload"
    assert page.url == url
    assert page.locator("#batch-tab-roster").is_visible()
    assert not page.locator("#batch-tab-classes").is_visible()
    assert not page.locator("#edit-student-modal").is_visible()
    assert "corrected@example.test" in row.inner_text()
    assert "Awaiting setup" in row.inner_text()
    row.get_by_role("button", name="Edit", exact=True).click()
    assert not page.locator("#edit-student-error").is_visible()
    assert page.locator("#edit-student-roll").input_value() == "101-A"
    assert page.locator("#edit-student-name").input_value() == "Ada Updated"
    assert page.locator("#edit-student-email").input_value() == "corrected@example.test"
    student.refresh_from_db()
    assert student.email == "corrected@example.test"
    assert student.account_id is None


@pytest.mark.parametrize("room_kind", ["class", "exam"])
@pytest.mark.parametrize("reduced_motion", ["no-preference", "reduce"])
def test_room_link_highlights_portal_and_returns_after_login(
    browser_teacher, browser_page, monkeypatch, room_kind, reduced_motion,
):
    from django.contrib.auth.hashers import make_password

    from accounts.models import StudentAccount
    from classes.models import Batch, LabClass
    from exams.models import Exam, ExamStatus

    monkeypatch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
    page, _, origin = browser_page
    page.emulate_media(reduced_motion=reduced_motion)
    page.set_viewport_size({"width": 390, "height": 844})
    batch = Batch.objects.create(teacher=browser_teacher, name="Browser room link")
    account = StudentAccount.objects.create(
        email="room-link@example.test", password=make_password(PASSWORD),
    )
    batch.students.create(roll_number="R01", name="Ada", email=account.email, account=account)
    if room_kind == "class":
        room = LabClass.objects.create(teacher=browser_teacher, batch=batch, name="Waiting class")
        path = reverse("classes:join", args=[room.code])
    else:
        exam = Exam.objects.create(teacher=browser_teacher, batch=batch, status=ExamStatus.ACTIVE)
        path = reverse("exams:workspace", args=[exam.code])

    page.goto(origin + path)
    assert page.url == origin + reverse("accounts:login", query={"role": "student", "next": path})
    assert page.get_by_role("tab", name="Student Access").get_attribute("aria-selected") == "true"
    assert page.locator("#student-signin-notice").is_visible()
    assert page.locator("#student-email").evaluate("input => input === document.activeElement")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    card = page.locator("#auth")
    assert card.evaluate("card => getComputedStyle(card).outlineStyle") == "solid"
    animation = card.evaluate("card => getComputedStyle(card).animationName")
    assert animation == ("none" if reduced_motion == "reduce" else "signin-highlight")
    assert card.evaluate("card => getComputedStyle(card).animationIterationCount") != "infinite"

    page.locator("#student-email").fill(account.email)
    page.locator("#student-password").fill("wrong-password")
    page.locator("#student-signin-btn").click()
    page.locator("#student-error-banner").wait_for(state="visible")
    assert "Incorrect password" in page.locator("#student-error-text").inner_text()
    page.locator("#student-password").fill(PASSWORD)
    page.locator("#student-signin-btn").click()
    page.wait_for_url(origin + path)


def test_authenticator_activation_and_recovery_login(browser_teacher, browser_page):
    page, _, origin = browser_page
    sign_in(page, origin, browser_teacher)
    page.goto(origin + reverse("mfa_activate_totp"))
    reauthenticate(page)
    secret = page.locator("#authenticator_secret").input_value()
    counter = next(yield_hotp_counters_from_time())
    page.locator('[name="code"]').fill(format_hotp_value(hotp_value(secret, counter)))
    page.get_by_role("button", name="Activate", exact=True).click()
    page.wait_for_url("**/recovery-codes/")
    codes = page.locator("#recovery_codes").input_value()
    assert len(codes.split()) == 10
    with page.expect_download() as download:
        page.get_by_role("button", name="Download codes").click()
    assert download.value.path().read_text() == codes
    page.reload()
    assert not page.locator("#recovery_codes").is_visible()
    page.goto(origin + reverse("account_logout"))
    page.locator('main form button[type="submit"]').click()
    page.goto(origin + "/accounts/login/?role=teacher")
    page.locator("#teacher-username").fill(browser_teacher.email)
    page.locator("#teacher-password").fill(PASSWORD)
    page.locator('#teacher-form button[type="submit"]').click()
    page.wait_for_url("**/2fa/authenticate/")
    page.locator('[name="code"]').fill(codes.split()[0])
    page.get_by_role("button", name="Sign In", exact=True).click()
    page.wait_for_url("**/dashboard/")


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_account_pages_share_controls_and_fit_mobile(
    browser_teacher,
    browser_page,
    theme,
    tmp_path,
):
    page, _, origin = browser_page
    page.emulate_media(color_scheme=theme)
    sign_in(page, origin, browser_teacher)
    for width in (390, 1280):
        page.set_viewport_size({"width": width, "height": 900})
        for route in (
            "accounts:settings",
            "account_email",
            "account_change_password",
            "mfa_index",
            "usersessions_list",
        ):
            page.goto(origin + reverse(route))
            reauthenticate(page)
            assert page.locator(".account-panel").is_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert page.locator(".account-shell a").evaluate_all("""links => links.every(link => {
              const style = getComputedStyle(link);
              return style.textDecorationLine === 'none'
                && style.color !== 'rgb(0, 0, 238)';
            })""")
            assert page.locator(".account-panel button").evaluate_all("""buttons => buttons.every(
              button => button.classList.contains('btn')
            )""")
            page.screenshot(path=str(tmp_path / f"{route.replace(':', '-')}-{theme}-{width}.png"))


def test_teacher_tables_fit_mobile_without_horizontal_overflow(
    browser_teacher, browser_page, monkeypatch
):
    from classes.models import Batch, ClassStatus, LabClass

    monkeypatch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
    batch = Batch.objects.create(teacher=browser_teacher, name="CS Mobile 2026")
    LabClass.objects.create(
        teacher=browser_teacher, batch=batch, name="Mobile Overflow Regression",
        status=ClassStatus.ENDED,
    )
    page, _, origin = browser_page
    sign_in(page, origin, browser_teacher)
    page.set_viewport_size({"width": 320, "height": 640})
    for route in (reverse("dashboard"), reverse("batch-detail", args=[batch.pk])):
        page.goto(origin + route)
        page.wait_for_timeout(600)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_practice_reuses_unchanged_checks_and_can_keep_editing(
    browser_teacher,
    browser_page,
    monkeypatch,
):
    from django.contrib.auth.hashers import make_password
    from django.utils import timezone

    from accounts.models import StudentAccount
    from classes.models import Batch, ClassQuestionSubmission, ClassTestCase, LabClass

    monkeypatch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
    page, context, origin = browser_page
    page.set_default_timeout(35_000)
    batch = Batch.objects.create(teacher=browser_teacher, name="Browser practice")
    email = "practice-student@example.test"
    account = StudentAccount.objects.create(email=email, password=make_password(PASSWORD))
    batch.students.create(roll_number="R01", name="Ada", email=email, account=account)
    room = LabClass.objects.create(teacher=browser_teacher, batch=batch, name="Output")
    room.start()
    question = room.questions.create(
        title="Print 1",
        function_name="main",
        published_at=timezone.now(),
    )
    ClassTestCase.objects.create(question=question, expected_output="1")
    room.end()

    page.add_init_script("""
      window.codeRuns = 0;
      const OriginalWorker = window.Worker;
      window.Worker = class extends OriginalWorker {
        postMessage(message) {
          if (message.code) window.codeRuns++;
          return super.postMessage(message);
        }
      };
    """)
    practice = reverse("students:practice-submit", args=[room.code, question.pk])
    page.goto(origin + practice)
    page.locator("#student-email").fill(email)
    page.locator("#student-password").fill(PASSWORD)
    page.get_by_role("button", name="Sign in", exact=True).click()
    page.locator(".monaco-editor").wait_for()
    page.evaluate("window.monacoInstance.setValue('print(1)')")
    page.locator("#btn-run-code").click()
    page.get_by_text(re.compile(r"^1/1 passed")).first.wait_for()
    assert page.evaluate("window.codeRuns") == 1

    page.locator("#btn-submit-solution").click()
    page.get_by_text("Submitted · Pending review", exact=True).wait_for()
    assert page.evaluate("window.codeRuns") == 1
    assert (
        ClassQuestionSubmission.objects.filter(browser_check="passed", verdict="pending").count()
        == 1
    )

    page.evaluate("window.monacoInstance.setValue('print(2)')")
    page.locator("#btn-submit-solution").click()
    page.get_by_role("button", name="Keep editing").click()
    assert ClassQuestionSubmission.objects.count() == 1
    assert page.evaluate("window.codeRuns") == 2
    page.locator("#btn-submit-solution").click()
    page.get_by_role("button", name="Submit anyway").click()
    page.get_by_text("Submitted · Pending review", exact=True).wait_for()
    assert page.evaluate("window.codeRuns") == 2
    assert (
        ClassQuestionSubmission.objects.filter(browser_check="failed", verdict="pending").count()
        == 1
    )

    page.evaluate("window.monacoInstance.setValue('def :')")
    page.locator("#btn-submit-solution").click()
    page.get_by_role("button", name="Submit anyway").click()
    page.get_by_text("Submitted · Pending review", exact=True).wait_for()
    assert (
        ClassQuestionSubmission.objects.filter(browser_check="error", verdict="pending").count()
        == 1
    )

    teacher_page = context.new_page()
    sign_in(teacher_page, origin, browser_teacher)
    teacher_page.goto(origin + reverse("after-class-submissions"))
    teacher_page.get_by_role("link", name="Ada").click()
    teacher_page.get_by_role("button", name="Correct", exact=True).click()
    teacher_page.get_by_text("Marks: 1 / 1").wait_for()
    assert (
        ClassQuestionSubmission.objects.filter(browser_check="error", verdict="correct").count()
        == 1
    )


@pytest.mark.parametrize("browser_page", ["chromium", "firefox"], indirect=True)
@pytest.mark.parametrize("tested", [False, True])
def test_class_practice_uses_exam_builder_and_runner(browser_teacher, browser_page, monkeypatch,
                                                    tested):
    from django.contrib.auth.hashers import make_password

    from accounts.models import StudentAccount
    from classes.models import Batch, ClassQuestionSubmission, LabClass

    monkeypatch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
    monkeypatch.setattr("classes.challenges.sync_challenge", lambda _room: None)
    page, _, origin = browser_page
    batch = Batch.objects.create(teacher=browser_teacher, name="Shared builder")
    account = StudentAccount.objects.create(
        email="practice@example.test", password=make_password(PASSWORD),
    )
    batch.students.create(roll_number="P01", name="Ada", email=account.email, account=account)
    room = LabClass.objects.create(teacher=browser_teacher, batch=batch)
    room.start()
    sign_in(page, origin, browser_teacher)
    class_url = origin + reverse("classes:detail", args=[room.code])
    page.goto(class_url)
    assert page.get_by_role("heading", name="Practice question builder", exact=True).is_visible()
    assert not page.locator("#challenge-question-controls").is_visible()
    add = page.get_by_role("button", name="Add question", exact=True)
    publish = page.locator("#publish-definition")
    assert add.evaluate("(button) => button.offsetTop === button.nextElementSibling.offsetTop")
    assert add.evaluate("(button) => button.offsetLeft < button.nextElementSibling.offsetLeft")
    add.click()
    page.get_by_label("Question name").fill("Practice prompt")
    page.get_by_label("Problem description (Markdown)").fill("Solve the practice question.")
    allowed = page.get_by_role("group", name="Allowed languages")
    for label in ("C", "C++", "Java"):
        allowed.get_by_role("checkbox", name=label, exact=True).uncheck()
    if tested:
        page.get_by_role("radio", name="Class/function with tests").check()
        page.get_by_role("radio", name="Function", exact=True).check()
        page.get_by_label("Function name").fill("solve")
        page.get_by_label("Type", exact=True).select_option("bool")
        page.get_by_label("Value", exact=True).fill("false")
    else:
        page.get_by_role("radio", name="Simple output").check()
    publish.click()
    page.get_by_text("Published to students.", exact=True).wait_for()
    assert page.locator("#challenge-question-controls").is_visible()
    assert page.url == class_url
    assert page.locator("#active-challenge-title").inner_text() == "Practice prompt"

    with page.context.browser.new_context() as student_context:
        student = student_context.new_page()
        student.set_default_timeout(35_000)
        student.goto(origin + reverse("classes:join", args=[room.code]))
        student.locator("#student-email").fill(account.email)
        student.locator("#student-password").fill(PASSWORD)
        student.get_by_role("button", name="Sign in", exact=True).click()
        student.locator(".monaco-editor").wait_for()
        student.locator("#code-language").select_option("cpp")
        student.locator("#btn-mode-challenge").click()
        assert student.locator("#code-language").input_value() == "python"
        if tested:
            student.get_by_text("Case 1", exact=True).wait_for()
            source = "def solve(): return False"
        else:
            student.get_by_label("Standard input (optional)").fill("practice")
            source = "print(input().upper())"
        student.evaluate("(source) => window.monacoInstance.setValue(source)", source)
        run = student.locator("#btn-run-code")
        if tested:
            from playwright.sync_api import Route

            transfers: list[Route] = []
            asset = "**/pyodide.asm.wasm"
            student.route(asset, lambda route: transfers.append(route))
            with student.expect_request(asset):
                run.click()
            student.get_by_role("progressbar", name="Downloading runtime files…").wait_for()
            run.click()
            student.get_by_text("Run stopped.", exact=True).first.wait_for()
            assert not student.locator("#runtime-progress").is_visible()
            transfers[0].abort()
            student.unroute(asset)
        run.click()
        if tested:
            student.locator("#result-case-detail", has_text="Case 1 · passed").wait_for()
        else:
            student.locator("#console-output .xterm-rows", has_text="PRACTICE").wait_for()
        assert not student.locator("#runtime-progress").is_visible()
        student.locator("#btn-submit-solution").click()
        student.get_by_text("Submitted · Pending review", exact=True).wait_for()
        student.locator("#btn-mode-scratchpad").click()
        assert student.locator("#code-language").input_value() == "cpp"
    submission = ClassQuestionSubmission.objects.get(question__lab_class=room)
    assert submission.browser_check == ("passed" if tested else "no_cases")
    page.set_default_timeout(35_000)
    page.goto(origin + reverse("live-class-submissions", args=[room.pk]))
    page.get_by_role("link", name="Ada").click()
    if not tested:
        page.get_by_label("Standard input (optional)").fill("practice")
    page.get_by_role("button", name="Run", exact=True).click()
    page.locator("#review-result", has_text="Case 1 · passed" if tested else "PRACTICE").wait_for()
    page.get_by_text("Marks: Pending").wait_for()
    assert not page.get_by_role("button", name="Publish results").count()


def test_python_terminal_input_and_cancellation(browser_teacher, browser_page, monkeypatch):
    from django.contrib.auth.hashers import make_password
    from playwright.sync_api import expect

    from accounts.models import StudentAccount
    from classes.models import Batch, LabClass

    monkeypatch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
    page, _, origin = browser_page
    page.set_default_timeout(35_000)
    page.add_init_script("localStorage.setItem('labcast_console_height', '320')")
    batch = Batch.objects.create(teacher=browser_teacher, name="Terminal input")
    account = StudentAccount.objects.create(
        email="terminal@example.test", password=make_password(PASSWORD),
    )
    batch.students.create(roll_number="R01", name="Ada", email=account.email, account=account)
    room = LabClass.objects.create(teacher=browser_teacher, batch=batch)
    room.start()
    page.goto(origin + reverse("classes:join", args=[room.code]))
    page.locator("#student-email").fill(account.email)
    page.locator("#student-password").fill(PASSWORD)
    page.get_by_role("button", name="Sign in", exact=True).click()
    page.locator(".monaco-editor").wait_for()
    assert page.evaluate("crossOriginIsolated")
    worker_response = page.request.get(origin + "/static/js/workers/code_runner.js")
    assert worker_response.headers.get("cross-origin-embedder-policy") == "require-corp", (
        worker_response.headers
    )
    terminal = page.locator("#console-output")
    rows = terminal.locator(".xterm-rows")
    shell_input = page.get_by_role("textbox", name="Linux terminal input", exact=True)
    program_input = page.get_by_role("textbox", name="Program input", exact=True)

    def run(source):
        shell_input.press("Control+l")
        page.evaluate("source => window.monacoInstance.setValue(source)", source)
        page.locator("#btn-run-code").click()

    expect(rows).to_contain_text("~ ⇒")
    shell_input.press_sequentially("cd /tmp; echo retained > labcast-test; uname -s")
    shell_input.press("Enter")
    expect(rows).to_contain_text("Linux")

    run('''s = input("Enter the string: ")
while "()" in s or "{}" in s or "[]" in s:
    s = s.replace("()", "").replace("{}", "").replace("[]", "")
print("Valid" if not s else "Invalid")''')
    page.locator("#run-status").filter(
        has_text=re.compile(r"Waiting for input|Completed|Error|Timed out"),
    ).wait_for()
    assert program_input.count(), terminal.inner_text()
    program_input.wait_for()
    expect(rows).to_contain_text("Enter the string:")
    assert program_input.evaluate("input => input === document.activeElement")
    program_input.fill("([]){}")
    program_input.press("Enter")
    page.get_by_text(re.compile(r"^Completed in \d+ms$")).wait_for()
    expect(rows).to_contain_text("Valid")
    shell_input.press_sequentially("cat labcast-test")
    shell_input.press("Enter")
    expect(rows).to_contain_text("retained")
    expect(rows).to_contain_text("Valid")
    expect(rows).not_to_contain_text(re.compile(r"with WebAssembly|Process completed"))

    run('''def read_values():
    return [input(label) for label in ("First: ", "Second: ")]
print(repr(read_values()))''')
    program_input.wait_for()
    page.clock.install()
    page.clock.fast_forward(26_000)
    assert page.locator("#run-status").inner_text() == "Waiting for input…"
    program_input.fill("héllo 🐍 <b>")
    program_input.press("Enter")
    expect(rows).to_contain_text("Second:")
    program_input.wait_for()
    program_input.press("Control+l")
    assert program_input.is_visible()
    program_input.press("Enter")
    page.get_by_text(re.compile(r"^Completed in \d+ms$")).wait_for()
    expect(rows).to_contain_text("['héllo 🐍 <b>', '']")
    assert terminal.locator("b").count() == 0

    run('''import sys
print("Read: ", end="", flush=True)
print(repr(sys.stdin.readline()))
print(repr(sys.stdin.read()))''')
    program_input.wait_for()
    program_input.fill("line")
    program_input.press("Enter")
    expect(rows).to_contain_text("'line\\n'")
    program_input.wait_for()
    program_input.press("Control+d")
    page.get_by_text(re.compile(r"^Completed in \d+ms$")).wait_for()
    expect(rows).to_contain_text("''")

    for stop in ("button", "keyboard"):
        run('input("Wait: ")')
        program_input.wait_for()
        if stop == "button":
            page.locator("#btn-run-code").click()
        else:
            program_input.press("Control+c")
        assert program_input.count() == 0
        assert page.locator("#run-status").inner_text() == "Stopped (SIGINT)"
    run('print("Restarted")')
    page.get_by_text(re.compile(r"^Completed in \d+ms$")).wait_for()
    expect(rows).to_contain_text("Restarted")

    results = page.evaluate("""async () => {
      const worker = new Worker(window.RUNTIME_ASSETS_URL + 'js/workers/code_runner.js');
      const runs = [
        {code: 'print(input(), input())', stdin: 'first\\nsecond\\n'},
        {code: 'input()', stdin: ''},
        {code: 'input()', interactive: true},
      ];
      const results = [];
      try {
        for (const [id, run] of runs.entries()) {
          results.push(await new Promise((resolve, reject) => {
            const messages = [];
            worker.onmessage = ({data}) => {
              messages.push(data);
              if (data.type === 'done') resolve(messages);
            };
            worker.onerror = reject;
            worker.postMessage({id, language: 'python', ...run});
          }));
        }
      } finally {
        worker.terminate();
      }
      return results;
    }""")
    assert "first second" in "".join(item.get("text", "") for item in results[0])
    assert results[0][-1].get("exitCode", 0) == 0
    assert "EOFError" in "".join(item.get("text", "") for item in results[1])
    assert results[1][-1]["exitCode"] == 1
    assert "trusted HTTPS" in "".join(item.get("text", "") for item in results[2])
    assert results[2][-1]["exitCode"] == 1

    run('input("Wait: ")\nwhile True:\n    pass')
    program_input.wait_for()
    program_input.press("Enter")
    page.clock.fast_forward(26_000)
    assert page.locator("#run-status").inner_text() == "Timed out"
    assert program_input.count() == 0


def test_class_end_discards_terminal_without_video(browser_teacher, browser_page, monkeypatch):
    from django.contrib.auth.hashers import make_password
    from playwright.sync_api import expect

    from accounts.models import StudentAccount
    from classes.models import Batch, LabClass

    monkeypatch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
    page, _, origin = browser_page
    batch = Batch.objects.create(teacher=browser_teacher, name="Terminal sessions")
    account = StudentAccount.objects.create(
        email="terminal-lifecycle@example.test", password=make_password(PASSWORD),
    )
    batch.students.create(name="Ada", roll_number="R01", account=account)
    room = LabClass.objects.create(teacher=browser_teacher, batch=batch)
    room.start()
    page.route("**/livekit/**", lambda route: route.abort())
    page.add_init_script("""
      window.EventSource = class extends EventTarget {
        constructor() { super(); window.classStateEvents = this; }
        close() {}
      };
    """)
    page.goto(origin + reverse("classes:join", args=[room.code]))
    page.locator("#student-email").fill(account.email)
    page.locator("#student-password").fill(PASSWORD)
    page.get_by_role("button", name="Sign in", exact=True).click()
    shell = page.get_by_role("textbox", name="Linux terminal input", exact=True)
    rows = page.locator("#console-output .xterm-rows")
    expect(rows).to_contain_text("~ ⇒")
    shell.press_sequentially("seq 1 15000")
    shell.press("Enter")
    expect(rows).to_contain_text("149981499915000")

    shell.press_sequentially("touch /tmp/labcast-session; ls /tmp/labcast-session")
    shell.press("Enter")
    path_line = rows.locator(":scope > div").filter(
        has_text=re.compile(r"^/tmp/labcast-session\s*$"),
    )
    expect(path_line).to_have_count(1)
    page.evaluate("""window.addEventListener('labcast:class-closed', () => {
      const terminal = document.querySelector('#console-output .xterm');
      sessionStorage.setItem('terminalDisposed', String(!terminal));
    })""")

    room.end()
    page.evaluate("window.classStateEvents.dispatchEvent(new Event('change'))")
    page.wait_for_url(origin + reverse("students:class-history", args=[room.code]))
    assert page.evaluate("sessionStorage.getItem('terminalDisposed')") == "true"

    next_room = LabClass.objects.create(teacher=browser_teacher, batch=batch)
    next_room.start()
    page.goto(origin + reverse("classes:join", args=[next_room.code]))
    expect(rows).to_contain_text("~ ⇒")
    shell.press_sequentially("ls /tmp/labcast-session")
    shell.press("Enter")
    expect(rows).to_contain_text("No such file or directory")


def test_exam_console_runs_wasm_and_returns_to_linux(browser_teacher, browser_page, monkeypatch):
    from django.contrib.auth.hashers import make_password
    from playwright.sync_api import expect

    from accounts.models import StudentAccount
    from classes.models import Batch
    from exams.contracts import VERSION, empty_definition
    from exams.models import Exam, ExamStatus

    monkeypatch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
    page, _, origin = browser_page
    page.set_default_timeout(35_000)
    batch = Batch.objects.create(teacher=browser_teacher, name="Terminal exam")
    account = StudentAccount.objects.create(
        email="exam-console@example.test", password=make_password(PASSWORD),
    )
    batch.students.create(roll_number="R01", name="Ada", email=account.email, account=account)
    exam = Exam.objects.create(
        teacher=browser_teacher, batch=batch, status=ExamStatus.ACTIVE,
        authoring_version=VERSION, allowed_languages=["python"],
    )
    exam.questions.create(
        title="Test the console", definition={**empty_definition(), "mode": "simple"},
    )
    page.goto(origin + reverse("exams:workspace", args=[exam.code]))
    page.locator("#student-email").fill(account.email)
    page.locator("#student-password").fill(PASSWORD)
    page.get_by_role("button", name="Sign in", exact=True).click()
    page.locator(".monaco-editor").wait_for()
    fullscreen = page.locator("#btn-enter-fullscreen")
    if fullscreen.is_visible():
        fullscreen.click()

    page.get_by_label("Standard input (optional)").fill("offline")
    rows = page.locator("#console-output .xterm-rows")
    assert rows.count() == 0
    page.get_by_role("tab", name="Console").click()
    assert page.locator("#browser-terminal").get_attribute("data-network-path") is None
    expect(rows).to_contain_text("~ ⇒")
    page.evaluate("window.monacoInstance.setValue('print(input().upper(), end=\"\")')")
    shell = page.get_by_role("textbox", name="Linux terminal input", exact=True)
    shell.press("Control+Enter")
    expect(rows).to_contain_text("OFFLINE", timeout=35_000)
    shell.press_sequentially("uname -s")
    shell.press("Enter")
    expect(rows).to_contain_text("Linux")
    output_line = rows.locator(":scope > div").filter(has_text=re.compile(r"^OFFLINE\s*$"))
    expect(output_line).to_have_count(1)
    expect(rows).not_to_contain_text(re.compile(r"with WebAssembly|Run complete"))


def test_exam_turn_in_checks_unsent_autosaved_answers(browser_teacher, browser_page, monkeypatch):
    from django.contrib.auth.hashers import make_password

    from accounts.models import StudentAccount
    from classes.models import Batch
    from exams.models import Exam, ExamStatus, ExamSubmission, ParticipantStatus, QuestionTestCase

    monkeypatch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
    page, context, origin = browser_page
    page.set_default_timeout(35_000)
    batch = Batch.objects.create(teacher=browser_teacher, name="Browser exams")
    email = "exam-student@example.test"
    account = StudentAccount.objects.create(email=email, password=make_password(PASSWORD))
    batch.students.create(roll_number="R01", name="Ada", email=email, account=account)
    exam = Exam.objects.create(teacher=browser_teacher, batch=batch, status=ExamStatus.ACTIVE)
    problem = exam.questions.create(title="Print 1", function_name="main")
    QuestionTestCase.objects.create(question=problem, expected_output="1")
    QuestionTestCase.objects.create(question=problem, expected_output="private", is_hidden=True)
    exam.questions.create(title="Print 2", order=2, function_name="main")
    page.goto(origin + reverse("exams:workspace", args=[exam.code]))
    page.locator("#student-email").fill(email)
    page.locator("#student-password").fill(PASSWORD)
    page.get_by_role("button", name="Sign in", exact=True).click()
    page.locator(".monaco-editor").wait_for()
    fullscreen = page.locator("#btn-enter-fullscreen")
    if fullscreen.is_visible():
        fullscreen.click()
    page.evaluate("window.monacoInstance.setValue('print(2)')")
    page.evaluate("window.openFinishExamModal()")
    page.locator("#btn-confirm-finish").click()
    page.get_by_text("These answers didn’t pass all test cases:", exact=False).wait_for()
    page.get_by_role("button", name="Keep editing").click()
    assert not ExamSubmission.objects.exists()
    page.locator("#finish-exam-modal").wait_for(state="hidden")
    page.evaluate("window.openFinishExamModal()")
    page.locator("#btn-confirm-finish").click()
    page.get_by_role("button", name="Turn in anyway").click()
    page.get_by_role("heading", name="Your Submitted Solutions").wait_for()
    answer = ExamSubmission.objects.get()
    assert answer.browser_check == "failed"
    assert answer.verdict == "pending"
    assert answer.participant.status == ParticipantStatus.SUBMITTED

    teacher_page = context.new_page()
    teacher_page.set_default_timeout(35_000)
    sign_in(teacher_page, origin, browser_teacher)
    teacher_page.add_init_script("""
      window.EventSource = class extends EventTarget {
        constructor() {
          super();
          window.monitorEvents = this;
        }
        close() {}
      };
    """)
    monitor = origin + reverse("exams:monitor", args=[exam.pk])
    teacher_page.goto(monitor)
    assert not teacher_page.get_by_role("link", name="See all submissions").count()
    second_monitor = context.new_page()
    second_monitor.goto(monitor)
    second_monitor.once("dialog", lambda dialog: dialog.accept())
    second_monitor.get_by_role("button", name="End exam").click()
    second_monitor.get_by_role("link", name="See all submissions").wait_for()
    teacher_page.evaluate("window.monitorEvents.dispatchEvent(new Event('change'))")
    teacher_page.get_by_role("link", name="See all submissions").click()
    teacher_page.get_by_role("link", name="Ada").click()
    teacher_page.get_by_text("Student browser tests: Some failed", exact=False).wait_for()
    teacher_page.locator(".monaco-editor").wait_for()
    teacher_page.get_by_role("tab", name="Case 1").wait_for()
    assert teacher_page.evaluate("""() => {
      const q = document.querySelector('.review-questions').getBoundingClientRect();
      const prompt = document.querySelector('.review-question-pane').getBoundingClientRect();
      const answer = document.querySelector('.review-answer').getBoundingClientRect();
      const editor = document.querySelector('.review-code-pane').getBoundingClientRect();
      const drawer = document.querySelector('#review-console-drawer').getBoundingClientRect();
      return q.right <= prompt.left && prompt.right <= answer.left && editor.bottom <= drawer.top;
    }""")
    teacher_page.get_by_role("button", name="Run", exact=True).click()
    teacher_page.get_by_text("0/1 passed", exact=True).wait_for()
    teacher_page.get_by_role("link", name=re.compile("Print 2")).press("Enter")
    teacher_page.get_by_text("No code was submitted for this question.").wait_for()
    teacher_page.get_by_role("link", name=re.compile("Print 1")).press("Enter")
    teacher_page.locator(".monaco-editor .view-line").first.hover()
    teacher_page.locator(".review-gutter-add").click()
    teacher_page.get_by_text("Add a comment on line 1", exact=True).wait_for()
    teacher_page.get_by_label("Comment", exact=True).fill("Initial note.")
    teacher_page.evaluate("window.__noReload = true")
    teacher_page.get_by_role("button", name="Save comment").click()
    teacher_page.get_by_text("Initial note.").wait_for()
    assert teacher_page.evaluate("window.__noReload === true")
    teacher_page.get_by_role("button", name="Edit comment on line 1").click()
    teacher_page.get_by_label("Comment", exact=True).fill("Check the expected output.")
    teacher_page.get_by_role("button", name="Save", exact=True).click()
    teacher_page.get_by_text("Check the expected output.").wait_for()
    teacher_page.locator(".monaco-editor .view-line").first.hover()
    teacher_page.locator(".review-gutter-add").click()
    teacher_page.get_by_label("Comment", exact=True).fill("Temporary note.")
    teacher_page.get_by_role("button", name="Save comment").click()
    teacher_page.get_by_text("Temporary note.").wait_for()
    teacher_page.get_by_role("button", name="Delete comment on line 1").nth(1).click()
    teacher_page.get_by_text("Temporary note.").wait_for(state="hidden")
    assert teacher_page.evaluate("window.__noReload === true")
    teacher_page.get_by_role("link", name=re.compile("Print 2")).press("Enter")
    teacher_page.get_by_role("button", name="Publish results").click()
    teacher_page.get_by_text("Mark Correct or Incorrect before publishing.").wait_for()
    assert teacher_page.locator(".review-actions.is-verdict-attention").count() == 1
    assert not teacher_page.get_by_text("Published", exact=True).count()
    teacher_page.get_by_role("button", name="Correct", exact=True).click()
    teacher_page.get_by_role("button", name="Publish results").click()
    teacher_page.get_by_text("Published", exact=True).wait_for()
    answer.refresh_from_db()
    assert answer.verdict == "correct"
    page.set_viewport_size({"width": 420, "height": 840})
    page.goto(origin + reverse("students:dashboard"))
    page.evaluate("window.__noDashboardReload = true")
    page.get_by_role("link", name="Missed", exact=True).click()
    page.get_by_text("No classes to show.").wait_for()
    page.get_by_role("link", name="Exams", exact=True).click()
    page.get_by_role("link", name=exam.title).wait_for()
    assert page.evaluate("window.__noDashboardReload === true")
    page.get_by_role("link", name=exam.title).click()
    page.get_by_text("Marks: 1 / 2").wait_for()
    page.get_by_role("tab", name="Case 1").wait_for()
    page.get_by_text("Check the expected output.").wait_for()
    page.locator(".monaco-editor").wait_for()
    line = page.get_by_role("button", name="Line 1")
    line.press("Enter")
    assert page.locator(".monaco-editor").evaluate(
        "editor => editor.contains(document.activeElement)"
    )
    assert page.get_by_role("navigation", name="Questions").evaluate(
        "nav => nav.getBoundingClientRect().bottom < "
        "document.querySelector('.review-answer').getBoundingClientRect().top"
    )


def test_live_challenge_updates_open_student_panel(browser_teacher, browser_page, monkeypatch):
    from django.contrib.auth.hashers import make_password

    from accounts.models import StudentAccount
    from classes.models import Batch, LabClass

    monkeypatch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
    events = []
    monkeypatch.setattr("classes.challenges.sync_challenge", lambda _: None)
    page, context, origin = browser_page
    batch = Batch.objects.create(teacher=browser_teacher, name="Live Challenge browser")
    email = "live-challenge@student.example.test"
    account = StudentAccount.objects.create(email=email, password=make_password(PASSWORD))
    batch.students.create(roll_number="A1", name="Ada", account=account)
    room = LabClass.objects.create(teacher=browser_teacher, batch=batch, name="Live")
    room.start()
    question = room.questions.create(title="Live prompt", starter_code={"python": "print(1)"})
    question.test_cases.create(expected_output="1")

    page.route("**/livekit-client.umd.min.js", lambda route: route.fulfill(
        content_type="application/javascript",
        body="""
          window.LivekitClient = { Room: class {
            on(event, handler) { (this.handlers ??= {})[event] = handler; }
            async connect() {
              window.receiveRoomState = this.handlers.roomMetadata;
              window.reconnectClass = this.handlers.reconnected;
            }
          }, Track: {}, RoomEvent: {
            TrackSubscribed: "trackSubscribed", TrackUnsubscribed: "trackUnsubscribed",
            Disconnected: "disconnected", Reconnecting: "reconnecting",
            Reconnected: "reconnected", RoomMetadataChanged: "roomMetadata",
          }};
        """,
    ))
    page.on("request", lambda request: events.append(request.url))
    teacher = context.browser.new_context().new_page()
    teacher.route("**/livekit/**", lambda route: route.abort())
    sign_in(teacher, origin, browser_teacher)
    teacher.goto(origin + reverse("classes:detail", args=[room.code]))
    page.goto(origin + reverse("classes:join", args=[room.code]))
    page.locator("#student-email").fill(email)
    page.locator("#student-password").fill(PASSWORD)
    page.get_by_role("button", name="Sign in", exact=True).click()
    page.locator(".monaco-editor").wait_for()
    page.wait_for_function("() => typeof window.receiveRoomState === 'function'")
    page.wait_for_function("""() => performance.getEntriesByType('resource').some(
      entry => new URL(entry.name).search === '?member=1'
    )""")
    events.clear()
    page.evaluate("window.samePageMarker = true")

    csrf = teacher.evaluate("window.CSRF")
    published = teacher.request.post(
        origin + reverse("classes:question-publish-api", args=[room.code, question.pk]),
        headers={"X-CSRFToken": csrf},
    )
    assert published.ok
    payload = json.dumps({
        "revision": 1, "question_id": question.pk, "question": published.json()["question"],
    })
    page.evaluate("(state) => window.receiveRoomState(state)", payload)
    page.wait_for_function(
        "() => document.querySelector('#challenge-tab-title').textContent === 'Live prompt'",
    )
    page.evaluate("window.monacoInstance.setValue('print(42)')")
    page.evaluate("(state) => window.receiveRoomState(state)", payload)
    assert page.evaluate("window.monacoInstance.getValue()") == "print(42)"

    withdrawn = teacher.request.post(
        origin + reverse("classes:question-withdraw-api", args=[room.code, question.pk]),
        headers={"X-CSRFToken": csrf},
    )
    assert withdrawn.ok
    page.evaluate(
        "() => window.receiveRoomState(JSON.stringify({revision: 2, question_id: null}))",
    )
    page.locator("#tab-btn-challenge").wait_for(state="hidden")
    assert page.evaluate("window.samePageMarker")
    assert not any("/questions/active/" in url or "/status/" in url for url in events)


    republished = teacher.request.post(
        origin + reverse("classes:question-publish-api", args=[room.code, question.pk]),
        headers={"X-CSRFToken": csrf},
    )
    assert republished.ok
    page.evaluate("window.reconnectClass()")
    page.locator("#tab-btn-challenge").wait_for(state="visible")
    assert page.evaluate("window.monacoInstance.getValue()") == "print(42)"
    assert sum("/questions/active/" in url for url in events) == 1
