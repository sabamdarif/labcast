<!--
SPDX-License-Identifier: MIT
SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
Account, classroom, exam, and browser terminal instructions.
-->

# Using LabCast

Start with the [README steps](../README.md#using-the-site). This guide covers
account changes, question setup, and results.

## Accounts and rosters

- Teacher verification codes have six digits and expire after 15 minutes.
  Three wrong attempts end verification. Sign in again to request a new code.
- Student passwords need at least 8 characters. Common passwords and passwords
  made only of numbers are rejected. Capitals and symbols are not required.
- Students use their batch setup link to activate or reset an account with an
  email code. Codes expire after 15 minutes. A reset changes the password
  across their batches and signs out older sessions.
- **Replace setup link** disables the old link.
- Re-uploading a CSV updates matching rolls without losing history. Add email
  addresses to older two-column rosters so students can activate accounts.
- To fix a roster email, use **Edit** in **Student List** or re-upload the CSV.
  The student must verify the new email through the setup link to access that
  batch again. History, other batches, and the old account stay unchanged.

Teachers can use **Account settings** to change email or password, manage
Google sign-in, review sessions, and enable an authenticator app. Save the
recovery codes: they appear once and each works once. New codes cancel the old
ones. Password resets keep MFA enabled and sign out other sessions.
Sensitive changes ask you to sign in again.

## Classes and practice

Start a class, select **Share Screen**, and share the room link or code.
Students who open a link while signed out return to it after signing in.

Use **Practice question builder** to publish a Live Challenge and choose its
languages. Screen sharing can be on or off. Challenges appear on student pages
automatically. Published questions stay in class history after withdrawal,
and students can submit more practice attempts after class.

Open **Live submissions** from the class or **After-class submissions** from
the teacher dashboard. Each row groups a student's answers for one class.
The latest answer per question counts separately for live and after-class
work. A published correct answer adds one solve to the student's learning
graph on the submission day, in the campus time zone. Each challenge counts
once.

## Exam questions

Give each question a name and Markdown prompt, then choose a type:

- **Simple output**: students run a program with optional standard input.
- **Class/function with tests**: set the entry point, typed inputs, and visible
  cases for each allowed language. Set output types and expected values in
  the first case, then add values for later cases. Name fields for object
  checks or native results with several fields. You can edit the starter code.

Select **Publish & Start**. If a field needs fixing, the builder opens it.
Students use **Run** to compile and test code. **Testcase** and **Test Result**
show one case at a time; use the case tabs or arrow keys to switch.
Java uses Java 21 and `java.base`, and needs browser WebAssembly GC support.

## Grade and publish

1. Open a submission and select the student's name.
2. Review each answer, run visible tests, and add comments to code lines.
3. Mark submitted answers **Correct** or **Incorrect**. Marks stay **Pending**
   until every submitted answer is marked. Each correct answer earns one
   point out of all questions; missing answers earn zero.
4. After the class or exam ends, select **Publish results** for that student.
   Publish again after new feedback or an after-class retry.

Students open published results from **Classes** or **Exams** on their
dashboard. After an exam ends, **See all submissions** under **Student
Attendance & Submissions** offers a CSV. **Answered** and **Marked correct**
are separate counts.

## Browser terminal

Alpine Linux starts when the scratchpad terminal or a simple-output question's
**Console** tab opens. It supports shell commands, pipes, history, completion,
and editors such as `vi`. Files and terminal history stay in browser memory.
Reloading, closing the page, or ending the class or exam discards them.

- **Run** uses the browser's WebAssembly runner. Output and errors stay in the
  terminal after the Linux shell returns.
- For simple-output questions, enter standard input in **Input** before
  running. Questions with tests use the configured inputs.
- In the Python scratchpad, type input when asked and press **Enter**. Empty
  lines are valid. **Ctrl+D** in an empty input field sends end-of-file.
- **Stop** or **Ctrl+C** cancels a run. **Ctrl+L** clears the terminal screen.
  Waiting for input does not count toward the 25-second run limit.

Classroom and after-class terminals can reach public HTTP and HTTPS sites
when the server has internet. Graded exam terminals run offline.

Linux needs browser WebAssembly JSPI support. The code runner also works in
supported browsers without JSPI. Interactive Python input needs trusted HTTPS
and browser shared memory support.

Linux gets 128 MiB of RAM and runs on the student's device. It uses two virtual
CPUs when the browser supports shared memory and the needed workers and the
device has at least four logical processors; otherwise it uses one. Check
`nproc` for the CPU count and `free -h` for usable RAM.
