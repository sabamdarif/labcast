# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Cover versioned exam publication, draft conflicts, and classroom browser runs."""

import os
import uuid
from typing import Any

import pytest
from django.urls import reverse

from classes.models import Batch
from exams.contracts import VERSION
from exams.models import Exam, ExamQuestion, ExamStatus

from .test_browser_auth import (
    browser_page as browser_page,
)
from .test_browser_auth import (
    browser_server as browser_server,
)
from .test_browser_auth import (
    browser_teacher as browser_teacher,
)
from .test_browser_auth import (
    sign_in,
)
from .test_exams import batch as batch
from .test_exams import teacher as teacher

PYTHON_CASE = {
    "style": "function", "class_name": "", "call_name": "solve", "constructor": [],
    "arguments": [],
    "outputs": [{"id": "value", "name": "answer", "type": "bool"}],
    "cases": [{"value": "false"}],
    "starter": None,
}


@pytest.mark.django_db
def test_versioned_publish_and_conflict(client, teacher, batch):
    client.force_login(teacher)
    exam = Exam.objects.create(
        teacher=teacher, batch=batch, authoring_version=VERSION, allowed_languages=["python"],
    )
    path = reverse("exams:definition", args=[exam.pk])
    publish = reverse("exams:publish-definition", args=[exam.pk])
    assert client.get(reverse("exams:builder", args=[exam.pk])).status_code == 200
    key = str(uuid.uuid4())

    def save(revision, **patch):
        return client.post(path, {"key": key, "revision": revision, "patch": patch},
                           content_type="application/json")

    first = save(0, title="Typed", description_markdown="A prompt", mode="tested").json()
    snapshot: dict[str, Any] = {
        "questions": [[first["id"], first["revision"]]], "languages": ["python"],
    }
    invalid = client.post(publish, snapshot, content_type="application/json")
    assert invalid.status_code == 422
    assert invalid.json()["errors"][0]["field"] == "style"
    anonymous_return = {**PYTHON_CASE, "outputs": [{"id": "value", "name": "", "type": "bool"}]}
    assert save(1, language=["python", anonymous_return]).status_code == 200
    assert save(1, title="Stale title").status_code == 409
    assert client.post(publish, snapshot, content_type="application/json").status_code == 409
    snapshot["questions"][0][1] = 2
    assert client.post(publish, snapshot, content_type="application/json").status_code == 200
    assert client.post(publish, snapshot, content_type="application/json").status_code == 409
    exam.refresh_from_db()
    assert exam.status == ExamStatus.ACTIVE


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(os.environ.get("RUN_BROWSER_TESTS") != "1", reason="Opt-in Chromium tests")
def test_browser_publish_simple_and_diagnose_locally(browser_teacher, browser_page, monkeypatch):
    monkeypatch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
    page, _, origin = browser_page
    cohort = Batch.objects.create(name="Cohort", teacher=browser_teacher)
    exam = Exam.objects.create(
        teacher=browser_teacher, batch=cohort, authoring_version=VERSION,
        allowed_languages=["python"],
    )
    sign_in(page, origin, browser_teacher)
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin)
               else route.abort())
    page.goto(origin + reverse("exams:builder", args=[exam.pk]))
    assert page.get_by_label("Question name").input_value() == ""
    assert page.locator("#definition-list button").count() == 1
    page.get_by_label("Question name").fill("Remove this question")
    page.get_by_text("Saved", exact=True).wait_for()
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Delete question").click()
    page.locator("#definition-list button", has_text="Question 1").wait_for()
    assert page.get_by_label("Question name").input_value() == ""
    assert not exam.questions.exists()
    page.reload()
    assert page.get_by_label("Question name").input_value() == ""
    assert page.locator("#definition-list button").count() == 1
    page.get_by_role("button", name="Publish & Start").click()
    page.locator('[data-field="title"][data-pulse]').wait_for()
    assert page.get_by_label("Question name").evaluate("(node) => node === document.activeElement")
    page.get_by_label("Question name").fill("Print a value")
    page.get_by_label("Problem description (Markdown)").fill("Print **hello**.")
    box = page.locator(".exam-markdown-box")
    box.get_by_role("tab", name="Preview").click()
    box.get_by_role("tabpanel").locator("strong", has_text="hello").wait_for()
    assert not box.locator("textarea").is_visible()
    box.get_by_role("tab", name="Preview").press("ArrowLeft")
    assert box.locator("textarea").input_value() == "Print **hello**."
    assert box.get_by_role("tab", name="Write").get_attribute("aria-selected") == "true"
    page.get_by_role("radio", name="Simple output").check()
    assert page.get_by_text("Starter code").count() == 0

    invalid = page.evaluate("""() => ExamRunner.run(document.querySelector('#exam-author')
        .dataset.runtime, {language: 'python', source: 'print(\\n'}).promise""")
    assert invalid["status"] == "compile"
    assert invalid["diagnostics"][0]["line"] == 1

    page.get_by_role("button", name="Publish & Start").click()
    page.wait_for_url(origin + reverse("exams:monitor", args=[exam.pk]))
    exam.refresh_from_db()
    assert exam.status == ExamStatus.ACTIVE


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(os.environ.get("RUN_BROWSER_TESTS") != "1", reason="Opt-in Chromium tests")
@pytest.mark.parametrize(("language", "source"), [
    ("python", "def solve(): return False"),
    ("c", "#include <stdbool.h>\nbool solve(void) { return false; }"),
    ("cpp", "bool solve() { return false; }"),
    ("java", "public class Solution { public boolean solve() { return false; } }"),
])
def test_browser_tested_submission(language, source, browser_teacher, browser_page, monkeypatch):
    from django.contrib.auth.hashers import make_password

    from accounts.models import StudentAccount
    from exams.models import ExamSubmission

    from .test_account_security import PASSWORD

    monkeypatch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
    page, _, origin = browser_page
    page.set_default_timeout(35_000)
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin)
               else route.abort())
    cohort = Batch.objects.create(teacher=browser_teacher, name="Versioned exams")
    email = "versioned@example.test"
    account = StudentAccount.objects.create(email=email, password=make_password(PASSWORD))
    cohort.students.create(roll_number="R01", name="Ada", email=email, account=account)
    exam = Exam.objects.create(
        teacher=browser_teacher, batch=cohort, status=ExamStatus.ACTIVE,
        authoring_version=VERSION, allowed_languages=[language],
    )
    config = {**PYTHON_CASE, "cases": [{"value": "false"}, {"value": "false"}]}
    if language == "java":
        config.update(style="method", class_name="Solution")
    exam.questions.create(title="Return false", description_markdown="Return false.", definition={
        "version": VERSION, "mode": "tested", "languages": {language: config},
    })
    page.goto(origin + reverse("exams:workspace", args=[exam.code]))
    page.locator("#student-email").fill(email)
    page.locator("#student-password").fill(PASSWORD)
    page.get_by_role("button", name="Sign in", exact=True).click()
    page.locator(".monaco-editor").wait_for()
    fullscreen = page.locator("#btn-enter-fullscreen")
    if fullscreen.is_visible():
        fullscreen.click()
    testcase_tabs = page.locator("#testcase-tabs-container")
    assert testcase_tabs.get_by_role("tab").count() == 2
    testcase_tabs.get_by_role("tab", name="Case 1", exact=True).press("ArrowRight")
    assert testcase_tabs.get_by_role("tab", name="Case 2").get_attribute("aria-selected") == "true"
    assert page.locator("#testcase-params-display .leetcode-box").inner_text() == "false"
    page.evaluate("(source) => window.monacoInstance.setValue(source)", source)
    run = page.get_by_role("button", name="Run tests")
    if language == "python":
        from playwright.sync_api import Route

        transfers: list[Route] = []
        asset = "**/pyodide.asm.wasm"
        page.route(asset, lambda route: transfers.append(route))
        with page.expect_request(asset):
            run.click()
        page.get_by_role("progressbar", name="Downloading runtime files…").wait_for()
        page.locator("#runtime-progress-bytes", has_text="loaded").wait_for()
        transfers[0].continue_()
        page.unroute(asset)
    else:
        run.click()
    page.get_by_text("Case 1 · passed").wait_for()
    assert not page.locator("#runtime-progress").is_visible()
    result_tabs = page.locator("#result-case-tabs-container")
    result_tabs.get_by_role("tab", name="Case 2 · passed").click()
    page.get_by_text("Case 2 · passed", exact=True).wait_for()
    assert page.locator("#result-case-detail .leetcode-box").all_text_contents() == [
        "false", "false",
    ]
    page.locator("#tab-btn-test-results").press("ArrowLeft")
    assert page.locator("#drawer-tab-testcase").is_visible()
    assert testcase_tabs.get_by_role("tab", name="Case 2").get_attribute("aria-selected") == "true"
    page.locator("#btn-submit-code").click()
    page.locator("#run-status", has_text="Submitted").wait_for()
    assert ExamSubmission.objects.get().browser_check == "passed"


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(os.environ.get("RUN_BROWSER_TESTS") != "1", reason="Opt-in Chromium tests")
def test_browser_publish_focuses_language_and_checks_custom_starter(
    browser_teacher, browser_page, monkeypatch,
):
    monkeypatch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
    page, _, origin = browser_page
    page.emulate_media(reduced_motion="reduce")
    cohort = Batch.objects.create(name="Cohort", teacher=browser_teacher)
    exam = Exam.objects.create(
        teacher=browser_teacher, batch=cohort, authoring_version=VERSION,
        allowed_languages=["python", "c"],
    )
    ExamQuestion.objects.create(
        exam=exam, title="Typed", description_markdown="Return false.", client_key=uuid.uuid4(),
        definition={"version": VERSION, "mode": "tested", "languages": {"python": PYTHON_CASE}},
    )
    sign_in(page, origin, browser_teacher)
    page.goto(origin + reverse("exams:builder", args=[exam.pk]))
    publish = page.get_by_role("button", name="Publish & Start")
    page.get_by_role("radio", name="C", exact=True).check()
    publish.click()
    page.locator('[data-field="call_name"][data-pulse]').wait_for()
    assert page.get_by_role("radio", name="C", exact=True).is_checked()
    assert page.locator('[data-field="call_name"]').evaluate(
        "(node) => getComputedStyle(node).animationName === 'none'",
    )
    assert page.get_by_role("group", name="Test entry point").count() == 0
    page.get_by_label("Function name").fill("returned")
    cases = page.get_by_role("group", name="Test cases")
    first_case = cases.get_by_role("group", name="Case 1")
    assert page.locator('[data-field="outputs"]').count() == 1
    assert first_case.get_by_label("Name", exact=True).count() == 0
    assert first_case.get_by_label("Field name", exact=True).count() == 0
    first_case.get_by_label("Type", exact=True).select_option("bool")
    first_case.get_by_label("Value", exact=True).fill("false")
    cases.get_by_role("button", name="Add test case").click()
    cases.get_by_role("group", name="Case 2").get_by_label("Return value", exact=True).fill("true")
    page.get_by_label("Starter code").fill("not C")
    publish.click()
    page.locator('[data-field="starter"][data-pulse]').wait_for()
    page.get_by_role("radio", name="Python").check()
    assert "def solve" in page.get_by_label("Starter code").input_value()
    page.get_by_role("radio", name="Class", exact=True).check()
    assert first_case.get_by_label("Field name", exact=True).is_visible()
    page.get_by_role("radio", name="Class + method", exact=True).check()
    assert first_case.get_by_label("Field name", exact=True).count() == 0
    cases.get_by_role("button", name="Add expected output").click()
    assert first_case.get_by_label("Field name", exact=True).count() == 0
    assert first_case.get_by_label("Return value 2", exact=True).is_visible()
    first_case.get_by_role("button", name="Remove expected output 2").click()
    page.get_by_role("radio", name="Function", exact=True).check()
    page.get_by_role("radio", name="C", exact=True).check()
    assert page.get_by_label("Starter code").input_value() == "not C"
    page.get_by_role("button", name="Regenerate starter").click()
    publish.click()
    page.wait_for_url(origin + reverse("exams:monitor", args=[exam.pk]))


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(os.environ.get("RUN_BROWSER_TESTS") != "1", reason="Opt-in Chromium tests")
def test_browser_typed_case_panels(client, settings, browser_teacher, browser_page, monkeypatch):
    from .conftest import student_join

    monkeypatch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
    page, context, origin = browser_page
    cohort = Batch.objects.create(name="Case tabs", teacher=browser_teacher)
    cohort.students.create(roll_number="R01", name="Ada", email="cases@example.test")
    exam = Exam.objects.create(
        teacher=browser_teacher, batch=cohort, status=ExamStatus.ACTIVE,
        authoring_version=VERSION, allowed_languages=["python"],
    )
    config = {
        **PYTHON_CASE,
        "arguments": [
            {"id": "nums", "name": "nums", "type": "int[]"},
            {"id": "target", "name": "target", "type": "int"},
        ],
        "outputs": [{"id": "value", "name": "result", "type": "int"}],
        "cases": [
            {"nums": "[2,7,11,15]", "target": "9", "value": "9"},
            {"nums": "[3]", "target": "4", "value": "4"},
        ],
    }
    exam.questions.create(title="Sum", description_markdown="Add two numbers.", definition={
        "version": VERSION, "mode": "tested", "languages": {"python": config},
    })
    student_join(client, exam, "R01")
    context.add_cookies([{
        "name": settings.SESSION_COOKIE_NAME,
        "value": client.cookies[settings.SESSION_COOKIE_NAME].value,
        "url": origin,
    }])
    page.goto(origin + reverse("exams:workspace", args=[exam.code]))
    page.locator(".monaco-editor").wait_for()
    fullscreen = page.locator("#btn-enter-fullscreen")
    if fullscreen.is_visible():
        fullscreen.click()
    inputs = page.locator("#testcase-params-display .leetcode-box")
    assert inputs.all_text_contents() == ["[2,7,11,15]", "9", "9"]
    page.locator("#testcase-tabs-container").get_by_role("tab", name="Case 1").press("End")
    assert inputs.all_text_contents() == ["[3]", "4", "4"]
    page.evaluate("source => window.monacoInstance.setValue(source)",
                  "def solve(nums, target): return sum(nums[:2])")
    page.get_by_role("button", name="Run tests").click()
    page.get_by_text("Case 2 · failed", exact=True).wait_for()
    result_tabs = page.locator("#result-case-tabs-container")
    failed = result_tabs.get_by_role("tab", name="Case 2 · failed")
    assert failed.get_attribute("aria-selected") == "true"
    output = page.locator("#result-case-detail .leetcode-box")
    assert output.all_text_contents() == ["[3]", "4", "3", "4"]
    result_tabs.get_by_role("tab", name="Case 2 · failed").press("Home")
    assert output.all_text_contents() == ["[2,7,11,15]", "9", "9", "9"]
    toggle = page.get_by_role("button", name="Toggle console height")
    toggle.click()
    assert toggle.evaluate("""el => el.getBoundingClientRect().bottom
        <= el.closest('#console-drawer').getBoundingClientRect().bottom""")
    toggle.click()
    page.locator("#tab-btn-test-results").press("ArrowLeft")
    second = page.locator("#testcase-tabs-container").get_by_role("tab", name="Case 2")
    assert second.get_attribute("aria-selected") == "true"

    page.evaluate("source => window.monacoInstance.setValue(source)",
                  "def solve(nums, target):\n    raise 1")
    page.get_by_role("button", name="Run tests").click()
    page.get_by_text("Case 1 · runtime", exact=True).wait_for()
    traceback_text = page.locator("#result-case-detail pre.leetcode-box").first.inner_text()
    assert 'File "student.py", line 2, in solve' in traceback_text
    assert "raise 1" in traceback_text
    assert "TypeError: exceptions must derive from BaseException" in traceback_text
    assert "_pyodide" not in traceback_text
    assert "labcast_run" not in traceback_text
    assert "\n" in traceback_text


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(os.environ.get("RUN_BROWSER_TESTS") != "1", reason="Opt-in Chromium tests")
@pytest.mark.parametrize(("language", "source"), [
    ("c", "typedef struct { double value; int count; } LabCastResult;\n"
          "LabCastResult solve(void) { return (LabCastResult){1, 2}; }"),
    ("cpp", "struct LabCastResult { double value; int count; };\n"
            "LabCastResult solve() { return {1, 2}; }"),
    ("java", "class LabCastResult { double value = 1; int count = 2; }\n"
             "public class Solution { public LabCastResult solve() {"
             " return new LabCastResult(); } }"),
])
def test_native_result_fields_use_the_configured_types(
    language, source, browser_teacher, browser_page, monkeypatch,
):
    monkeypatch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
    page, _, origin = browser_page
    cohort = Batch.objects.create(name="Native results", teacher=browser_teacher)
    exam = Exam.objects.create(
        teacher=browser_teacher, batch=cohort, authoring_version=VERSION,
        allowed_languages=[language],
    )
    sign_in(page, origin, browser_teacher)
    page.goto(origin + reverse("exams:builder", args=[exam.pk]))
    page.get_by_role("radio", name="Class/function with tests").check()
    style = "Class + method" if language == "java" else "Function"
    if language != "c":
        page.get_by_role("radio", name=style, exact=True).check()
    first_case = page.get_by_role("group", name="Case 1")
    names = first_case.get_by_label("Field name", exact=True)
    assert names.count() == 0
    first_case.get_by_role("button", name="Add expected output").click()
    assert names.count() == 2
    first_case.get_by_role("button", name="Remove expected output 2").click()
    assert names.count() == 0

    outputs = [
        {"id": "value", "name": "value", "type": "float"},
        {"id": "count", "name": "count", "type": "int"},
    ]
    config = {
        **PYTHON_CASE,
        "outputs": outputs,
        "cases": [{"value": 1, "count": 2}],
    }
    if language == "java":
        config.update(style="method", class_name="Solution")

    def run(code, definition):
        return page.evaluate("""job => ExamRunner.run(
            document.querySelector('#exam-author').dataset.runtime, job
        ).promise""", {"language": language, "source": code, "config": definition})

    assert run(source, config)["status"] == "passed"
    wrong_field = run(source.replace("double value", "int value"), config)
    assert wrong_field["status"] == "compile"
    assert any(note["severity"] == "error" for note in wrong_field["diagnostics"])
    if language == "java":
        single = {**config, "outputs": outputs[:1], "cases": [{"value": 1}]}
        method = "public class Solution { public double solve() { return 1; } }"
        assert run(method, single)["status"] == "passed"
        assert run(method.replace("double solve", "int solve"), single)["status"] == "compile"
