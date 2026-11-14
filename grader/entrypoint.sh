#!/bin/sh
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# Prepare and execute one sandboxed test with bounded output.
set -eu
cd /work
ulimit -f 16384
IFS= read -r source
cat > stdin
case "$1" in
    python)
        printf '%s' "$source" | base64 -d > main.py
        set -- python3 -I main.py
        ;;
    c)
        printf '%s' "$source" | base64 -d > main.c
        gcc -std=c17 -O2 main.c -o main > compile.log 2>&1 || { head -c 4096 compile.log >&2; exit 1; }
        set -- ./main
        ;;
    cpp)
        printf '%s' "$source" | base64 -d > main.cpp
        g++ -std=c++17 -O2 main.cpp -o main > compile.log 2>&1 || { head -c 4096 compile.log >&2; exit 1; }
        set -- ./main
        ;;
    java)
        printf '%s' "$source" | base64 -d > Main.java
        javac -J-Xmx96m -J-XX:ActiveProcessorCount=1 Main.java > compile.log 2>&1 || {
            head -c 4096 compile.log >&2
            exit 1
        }
        set -- java -Xmx96m -XX:ActiveProcessorCount=1 Main
        ;;
    *) exit 1 ;;
esac
status=0
"$@" < stdin > stdout 2> stderr || status=$?
if [ "$(wc -c < stdout)" -gt 16384 ]; then
    echo "Output limit exceeded" >&2
    exit 1
fi
head -c 16384 stdout
head -c 4096 stderr >&2
exit "$status"
