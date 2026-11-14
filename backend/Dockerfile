# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# Build the application and static files into an immutable image.
FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.2 /uv /uvx /usr/local/bin/
WORKDIR /app
ENV UV_PROJECT_ENVIRONMENT=/opt/labcast
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY . .
RUN SECRET_KEY=build-only-placeholder LIVEKIT_API_KEY=build-only \
    LIVEKIT_API_SECRET=build-only-placeholder-at-least-32-bytes \
    LABCAST_IMMUTABLE=1 /opt/labcast/bin/python manage.py collectstatic --noinput \
    && chown -R 10001:10001 /app
ENV LABCAST_IMMUTABLE=1
USER 10001:10001
EXPOSE 8000
CMD ["/opt/labcast/bin/gunicorn", "--bind", "0.0.0.0:8000", "--workers", "4", "--threads", "4", "--timeout", "30", "config.wsgi:application"]
