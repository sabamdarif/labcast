# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# Build the application and static files into an immutable image.
FROM python:3.14-slim AS app

COPY --from=ghcr.io/astral-sh/uv:0.12.2 /uv /uvx /usr/local/bin/
WORKDIR /app
ENV UV_PROJECT_ENVIRONMENT=/opt/labcast
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY . .
RUN DJANGO_SETTINGS_MODULE=config.settings_build /opt/labcast/bin/python manage.py collectstatic --noinput \
    && mkdir -p /data && chown -R 10001:10001 /app /data
USER 10001:10001
EXPOSE 8000
CMD ["/opt/labcast/bin/gunicorn", "--bind", "0.0.0.0:8000", "--workers", "2", "--worker-class", "uvicorn_worker.UvicornWorker", "--keep-alive", "125", "--timeout", "30", "config.asgi:application"]

FROM caddy:2.11.9-alpine AS public-caddy
COPY --from=app /app/staticfiles /srv/static

FROM app AS runtime
