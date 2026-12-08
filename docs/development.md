<!--
SPDX-License-Identifier: MIT
SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
Automated checks and service and browser test setup.
-->

# Development checks

Run `./check-before-commit.py` from the repository root. It runs Ruff, Pyright,
mypy, and pytest in order and stops at the first failure.

To run tests separately, use `backend/`:

```sh
uv sync --locked
uv run pytest
```

Tests use isolated settings and in-memory email, not deployment credentials.

## Service tests

Set `TEST_REDIS_URL` to a dedicated Redis cache database and
`TEST_RQ_REDIS_URL` to a different queue database, then run:

```sh
uv run pytest tests/test_service_integration.py
```

**Use disposable test databases, never deployment databases.**
For PostgreSQL, also set `TEST_POSTGRES_HOST`, `TEST_POSTGRES_PORT`,
`TEST_POSTGRES_DB`, `TEST_POSTGRES_USER`, and `TEST_POSTGRES_PASSWORD`, then run
the full suite. The database user must be allowed to create the test database.
CI tests both SQLite and PostgreSQL.

## Browser tests

From `backend/`:

```sh
uv run playwright install chromium
RUN_BROWSER_TESTS=1 uv run pytest tests/test_browser_auth.py
```

Or set `BROWSER_EXECUTABLE` to an existing Chromium executable. These tests
check signup, authenticator recovery, CSP, and account layout on an isolated
test server.
