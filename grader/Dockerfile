# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# Toolchains for the isolated grader.
FROM debian:13.2-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ openjdk-21-jdk-headless python3 && rm -rf /var/lib/apt/lists/*
COPY entrypoint.sh /usr/local/bin/grade
RUN chmod 0555 /usr/local/bin/grade
ENV PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["/usr/local/bin/grade"]
