# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# Interactive configuration, dependency installation, and service registration.
# shellcheck shell=bash

_dialog() {
    dialog --title 'LabCast setup' --output-fd 3 "$@" 3>&1 1>&2
}

_clear_screen() {
    if [ -w /dev/tty ]; then
        clear >/dev/tty 2>/dev/null || printf '\033[2J\033[H' >/dev/tty
    elif [ -t 1 ]; then
        clear 2>/dev/null || printf '\033[2J\033[H'
    elif [ -t 2 ]; then
        clear >&2 2>/dev/null || printf '\033[2J\033[H' >&2
    fi
}

# Width that fits the prompt text, capped to the terminal; autosize (0) wraps
# prompts at ~25 columns even on wide terminals.
_dialog_width() {
    local line longest=0 cols=80 size width
    while IFS= read -r line; do
        (( ${#line} > longest )) && longest="${#line}"
    done <<<"$1"
    size="$(stty size </dev/tty 2>/dev/null)" && cols="${size##* }"
    case "$cols" in ''|*[!0-9]*|0) cols=80 ;; esac
    (( width = longest + 8 ))
    (( width > cols - 2 )) && width=$((cols - 2))
    (( width < 20 )) && width=20
    printf '%s' "$width"
}

_setup_packages() {
    local packages=() manager=() package
    local -A seen=()
    if command -v pacman >/dev/null 2>&1; then
        manager=(pacman -S --needed)
    elif command -v apt-get >/dev/null 2>&1; then
        manager=(apt-get install)
    fi
    for package in "$@"; do
        if [ "${manager[0]:-}" = pacman ]; then
            package="${package#*:}"
        else
            package="${package%%:*}"
        fi
        if [ -z "${seen[$package]:-}" ]; then
            packages+=("$package")
            seen[$package]=1
        fi
    done
    if [ "${#manager[@]}" = 0 ] || { [ "$EUID" != 0 ] && ! command -v sudo >/dev/null; }; then
        _err "Install these dependencies using your system package manager: ${packages[*]}."
        return 1
    fi
    if command -v dialog >/dev/null; then
        _dialog --yesno "Install these system packages?\n\n${packages[*]}" 0 \
            "$(_dialog_width "Install these system packages?\n\n${packages[*]}")" || {
            _clear_screen
            return 1
        }
        _clear_screen
    else
        _confirm "Install these system packages: ${packages[*]}?" || return 1
    fi
    _as_root "${manager[@]}" "${packages[@]}" ||
        { _err "Install these dependencies and rerun setup: ${packages[*]}."; return 1; }
}

_setup_docker() {
    local mode="$1" packages=() docker_package=docker.io compose_package=docker-compose-v2
    local buildx_package=docker-buildx
    if command -v apt-cache >/dev/null; then
        if apt-cache show docker-compose-plugin >/dev/null 2>&1; then
            docker_package=docker-ce
            compose_package=docker-compose-plugin
            buildx_package=docker-buildx-plugin
        elif ! apt-cache show docker-compose-v2 >/dev/null 2>&1; then
            compose_package=docker-compose
        fi
    fi
    command -v docker >/dev/null || packages+=("$docker_package:docker")
    if ! "${COMPOSE_COMMAND[@]}" version >/dev/null 2>&1; then
        packages+=("$compose_package:docker-compose")
    fi
    local docker_command=(docker)
    if [ "$mode" = production ]; then
        docker_command=(_as_root docker)
    fi
    if ! "${docker_command[@]}" buildx version >/dev/null 2>&1; then
        packages+=("$buildx_package:docker-buildx")
    fi
    if [ "${#packages[@]}" -gt 0 ]; then
        _setup_packages "${packages[@]}" || return 1
        _resolve_compose
    fi
    local compose_help
    compose_help="$("${COMPOSE_COMMAND[@]}" up --help 2>/dev/null)" || compose_help=''
    if [[ "$compose_help" != *--wait-timeout* ]]; then
        _err 'Install Docker Compose v2 with --wait support, then rerun setup.'
        return 1
    fi
    if [ "$mode" = production ]; then
        if ! _as_root systemctl is-active --quiet docker.service; then
            _dialog --yesno 'Start the Docker service now?' 0 \
                "$(_dialog_width 'Start the Docker service now?')" || {
                _clear_screen
                return 1
            }
            _clear_screen
            _as_root systemctl start docker.service || return 1
        fi
        if ! _as_root docker info >/dev/null || ! _as_root docker buildx version >/dev/null; then
            _err 'Docker Engine and Buildx must be available to the production service.'
            return 1
        fi
    elif ! docker info >/dev/null; then
        _err 'Start Docker and give your user access to the Docker daemon, then rerun setup.'
        return 1
    elif ! docker buildx version >/dev/null; then
        _err 'Install Docker Buildx and rerun setup.'
        return 1
    fi
}

_setup_native() {
    if ! command -v redis-server >/dev/null || ! command -v redis-cli >/dev/null; then
        _setup_packages redis-server:redis || return 1
    fi
    if ! command -v node >/dev/null || ! command -v npm >/dev/null; then
        _setup_packages nodejs npm || return 1
    fi
    local tool downloads=()
    export PATH="$NATIVE_BIN_DIR:$PATH"
    for tool in uv caddy livekit-server; do
        command -v "$tool" >/dev/null || downloads+=("$tool")
    done
    if [ "${#downloads[@]}" -gt 0 ]; then
        if [ -z "$(_release_arch)" ]; then
            _err "Install these programs for your architecture: ${downloads[*]}."
            return 1
        fi
        _dialog --yesno "Download these programs into $NATIVE_BIN_DIR?\n\n${downloads[*]}" 0 \
            "$(_dialog_width "Download these programs into $NATIVE_BIN_DIR?\n\n${downloads[*]}")" || {
            _clear_screen
            return 1
        }
        _clear_screen
        _native_deps || return 1
    fi
    _native_check_deps && _native_relay_deps && _native_python_env
}

_setup_input() {
    local key="$1" prompt="$2" pattern="$3" value="${4:-}" widget="${5:---inputbox}" width status
    width="$(_dialog_width "$prompt")"
    while true; do
        value="$(_dialog "$widget" "$prompt" 0 "$width" "$value")"
        status=$?
        if [ "$status" -ne 0 ]; then
            return "$status"
        fi
        if [[ "$value" != *[[:cntrl:]]* && "$value" =~ $pattern ]]; then
            printf -v "$key" '%s' "$value"
            return 0
        fi
        _dialog --msgbox 'That value has an invalid format. Try again.' 0 \
            "$(_dialog_width 'That value has an invalid format. Try again.')" || return 1
        if [ "$widget" = --passwordbox ]; then
            value=
        fi
    done
}

_setup_optional_input() {
    local key="$1" prompt="$2" pattern="$3" value="${4:-}" widget="${5:---inputbox}" status
    _setup_input "$key" "$prompt" "$pattern" "$value" "$widget"
    status=$?
    if [ "$status" -eq 255 ]; then
        return 255
    elif [ "$status" -ne 0 ]; then
        printf -v "$key" ''
        return 0
    fi
}

_setup_secret() {
    local key="$1" bytes="$2" value
    value="$(_env_get "$key" "$setup_env")" || return 1
    if [[ -z "$value" || "$value" == '""' || "$value" == "''" ||
        "$value" == CHANGEME* || "$value" == devkey ||
        "$value" == devsecret_labcast_jwt_secret_key_32b ||
        ( "$key" == LIVEKIT_API_SECRET && "${#value}" -lt 32 ) ]]; then
        value="$(openssl rand -hex "$bytes")" || return 1
        _env_put "$key" "$value" "$setup_env"
    fi
}

_setup_save_input() {
    local key="$1" value="$2"
    if [ -n "$value" ]; then
        value="${value//\\/\\\\}"
        value="${value//\'/\\\'}"
        _env_put "$key" "'$value'" "$setup_env"
    fi
}

_setup_google_oauth() {
    local google_id google_secret
    _setup_optional_input google_id 'Google OAuth client ID (leave blank to keep the current value or skip Google sign-in)' \
        '^[[:alnum:]._-]*$' || return 1
    if [ -n "$google_id" ]; then
        _setup_optional_input google_secret 'Google OAuth client secret (leave blank to keep the current value)' \
            '^.*$' '' --passwordbox || return 1
        if [ -z "$google_secret" ] && [ -z "$(_env_get GOOGLE_CLIENT_SECRET "$setup_env")" ]; then
            return 0
        fi
        _env_put GOOGLE_CLIENT_ID "$google_id" "$setup_env" || return 1
        _setup_save_input GOOGLE_CLIENT_SECRET "$google_secret" || return 1
    fi
}

_setup_smtp_input() {
    local target_name="$1" env_key="$2" label="$3" widget_type="${4:---inputbox}" existing
    existing="$(_env_get "$env_key" "$setup_env")" || return 1
    if [[ "$existing" =~ ^[[:space:]]*$ || "$existing" == "''" || "$existing" == '""' ]]; then
        _setup_input "$target_name" "$label (required)" '^.*[^[:space:]].*$' '' "$widget_type"
    else
        _setup_input "$target_name" "$label (blank keeps the current value)" '^.*$' '' "$widget_type"
    fi
}

_setup_smtp() {
    local provider smtp port smtp_user smtp_password sender transport
    provider="$(_dialog --menu 'Email delivery (required for teacher signup and password recovery)' 0 0 2 \
        gmail 'Gmail with a Google app password' custom 'Other SMTP provider')" || return 1
    if [ "$provider" = gmail ]; then
        smtp=smtp.gmail.com
        port=587
        transport=starttls
        smtp_user="$(_env_get EMAIL_HOST_USER "$setup_env")"
        smtp_user="${smtp_user#[\"\']}"
        smtp_user="${smtp_user%[\"\']}"
        _setup_input smtp_user 'Gmail address to send account emails from' \
            '^[^[:space:]@]+@[^[:space:]@]+\.[^[:space:]@]+$' "$smtp_user" || return 1
        _setup_smtp_input smtp_password EMAIL_HOST_PASSWORD \
            'Google app password: enable 2-Step Verification, then create LabCast at https://myaccount.google.com/apppasswords (not the OAuth client secret)' \
            --passwordbox || return 1
        smtp_password="${smtp_password// /}"
        if [[ -n "$smtp_password" && ! "$smtp_password" =~ ^[[:alnum:]]{16}$ ]]; then
            _err 'A Google app password must contain 16 letters or numbers, excluding spaces.'
            return 1
        fi
        sender="LabCast <$smtp_user>"
    else
        _setup_input smtp 'SMTP server hostname (required in every mode)' \
            '^[[:alnum:].-]+$' "$(_env_get EMAIL_HOST "$setup_env")" || return 1
        _setup_input port 'SMTP port' '^[0-9]{1,5}$' "$(_env_get EMAIL_PORT "$setup_env")" || return 1
        if (( 10#$port < 1 || 10#$port > 65535 )); then
            _err 'SMTP port must be from 1 to 65535.'
            return 1
        fi
        transport="$(_dialog --menu 'SMTP transport encryption' 0 0 2 \
            starttls 'STARTTLS (usually port 587)' ssl 'Implicit TLS (usually port 465)')" || return 1
        _setup_smtp_input smtp_user EMAIL_HOST_USER 'SMTP username' || return 1
        _setup_smtp_input smtp_password EMAIL_HOST_PASSWORD 'SMTP password' --passwordbox || return 1
        _setup_smtp_input sender DEFAULT_FROM_EMAIL 'Sender email address' || return 1
    fi
    _env_put EMAIL_HOST "$smtp" "$setup_env" &&
        _env_put EMAIL_PORT "$((10#$port))" "$setup_env" &&
        _setup_save_input EMAIL_HOST_USER "$smtp_user" &&
        _setup_save_input EMAIL_HOST_PASSWORD "$smtp_password" &&
        _setup_save_input DEFAULT_FROM_EMAIL "$sender" || return 1
    if [ "$transport" = starttls ]; then
        _env_put EMAIL_USE_TLS true "$setup_env" && _env_put EMAIL_USE_SSL false "$setup_env" || return 1
    else
        _env_put EMAIL_USE_TLS false "$setup_env" && _env_put EMAIL_USE_SSL true "$setup_env" || return 1
    fi
}

_setup_fill_from_example() {
    local key value
    for key in "$@"; do
        [ -z "$(_env_get "$key" "$setup_env")" ] || continue
        value="$(_env_get "$key" .env.example)"
        [ -n "$value" ] && _env_put "$key" "$value" "$setup_env" || return 1
    done
}

_setup_production_env() {
    local host address detected turn_secret
    local hostname_pattern='^[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$'
    _setup_input host 'Public DNS hostname for LabCast (without https:// or a port)' "$hostname_pattern" \
        "$(_env_get LABCAST_PUBLIC_HOST "$setup_env")" || return 1
    detected="$(ip route get 1 2>/dev/null | awk '{print $7; exit}' || true)"
    address="${NODE_IP:-$(_env_get LIVEKIT_NODE_IP "$setup_env")}"
    address="${address:-$detected}"
    while true; do
        _setup_input address 'IPv4 address that browsers use for LiveKit media' '^[0-9.]+$' "$address" || return 1
        _is_ipv4 "$address" && break
        _dialog --msgbox 'Enter a valid IPv4 address.' 0 \
            "$(_dialog_width 'Enter a valid IPv4 address.')" || { _clear_screen; return 1; }
    done
    _setup_fill_from_example POSTGRES_DB POSTGRES_USER POSTGRES_PORT EMAIL_PORT || return 1
    _setup_smtp || return 1
    _setup_google_oauth || return 1
    _setup_optional_input turn_secret 'Shared secret from the coturn relay (leave blank to keep the current value or skip TURN)' \
        '^.*$' '' --passwordbox || return 1
    _env_put LOCAL_TESTING 0 "$setup_env" &&
        _env_put LABCAST_PUBLIC_HOST "$host" "$setup_env" &&
        _env_put LIVEKIT_NODE_IP "$address" "$setup_env" &&
        _env_put LIVEKIT_URL "ws://livekit:7880" "$setup_env" &&
        _setup_save_input TURN_SECRET "$turn_secret" &&
        _setup_secret POSTGRES_PASSWORD 32
}

_setup_local_env() {
    local hosts turn_id turn_token
    _setup_optional_input hosts 'Allowed hostnames for testing, separated by commas' \
        '^([[:alnum:].-]+(,[[:alnum:].-]+)*)?$' "$(_env_get ALLOWED_HOSTS "$setup_env")" || return 1
    _env_put LOCAL_TESTING 1 "$setup_env" || return 1
    _setup_fill_from_example EMAIL_PORT || return 1
    _setup_smtp || return 1
    _setup_google_oauth || return 1
    _setup_optional_input turn_id 'Cloudflare TURN key ID (optional, for tunnel testing)' '^[[:alnum:]_-]*$' \
        "$(_env_get CLOUDFLARE_TURN_KEY_ID "$setup_env")" || return 1
    if [ -n "$turn_id" ]; then
        _setup_optional_input turn_token 'Cloudflare TURN API token (leave blank to keep the current token)' \
            '^[[:alnum:]_-]*$' '' --passwordbox || return 1
        turn_token="${turn_token:-$(_env_get CLOUDFLARE_TURN_API_TOKEN "$setup_env")}"
        if [ -n "$turn_token" ]; then
            _env_put CLOUDFLARE_TURN_API_TOKEN "$turn_token" "$setup_env" || return 1
        else
            turn_id=
        fi
    fi
    if [ "$mode" = local ]; then
        local detected
        detected="$(ip route get 1 2>/dev/null | awk '{print $7; exit}' || true)"
        local node_ip="${LIVEKIT_NODE_IP:-$(_env_get LIVEKIT_NODE_IP "$setup_env")}"
        node_ip="${node_ip:-$detected}"
        if [ -z "$node_ip" ]; then
            _err 'Set LIVEKIT_NODE_IP to the media address before running setup.'
            return 1
        fi
        _env_put LIVEKIT_NODE_IP "$node_ip" "$setup_env" || return 1
        _setup_fill_from_example DJANGO_BIND LIVEKIT_BIND REDIS_BIND REDIS_PORT || return 1
        local livekit_bind redis_bind redis_port
        livekit_bind="$(_env_get LIVEKIT_BIND "$setup_env")"
        redis_bind="$(_env_get REDIS_BIND "$setup_env")"
        redis_port="$(_env_get REDIS_PORT "$setup_env")"
        if [ -z "$livekit_bind" ] || [ -z "$redis_bind" ] || [ -z "$redis_port" ]; then
            _err 'LIVEKIT_BIND, REDIS_BIND, and REDIS_PORT are required.'
            return 1
        fi
        _env_put LIVEKIT_URL "ws://${livekit_bind}:${HOST_LIVEKIT_PORT}" "$setup_env" || return 1
        _env_put REDIS_URL "redis://${redis_bind}:${redis_port}/0" "$setup_env" || return 1
        _env_put RQ_REDIS_URL "redis://${redis_bind}:${redis_port}/1" "$setup_env" || return 1
        if [ -z "$(_env_get DB_PATH "$setup_env")" ]; then
            _env_put DB_PATH "$SCRIPT_DIR/backend/data/labcast.db" "$setup_env" || return 1
        fi
    fi
    hosts="$(printf '%s\n' "localhost,127.0.0.1${hosts:+,$hosts}" | tr ',' '\n' | awk '!seen[$0]++' | paste -sd, -)"
    _env_put CLOUDFLARE_TURN_KEY_ID "$turn_id" "$setup_env" &&
        _env_put ALLOWED_HOSTS "$hosts" "$setup_env" || return 1
    local origin_host origins="" https_port=443 port_suffix=""
    [ "$mode" != local ] || https_port="$HOST_HTTPS_PORT"
    [ "$https_port" = 443 ] || port_suffix=":${https_port}"
    while IFS= read -r origin_host; do
        origins+="${origins:+,}https://${origin_host}${port_suffix}"
    done < <(printf '%s' "$hosts" | tr ',' '\n')
    _env_put CSRF_TRUSTED_ORIGINS "$origins" "$setup_env"
}

_unit_quote() {
    local value="${1//%/%%}"
    value="${value//\\/\\\\}"
    value="${value//\"/\\\"}"
    printf '"%s"' "$value"
}

_write_service() {
    local env_file="$1" unit_file="$2" workdir arg compose_command
    if [[ "$SCRIPT_DIR$env_file$COMPOSE" == *[[:cntrl:]]* ]]; then
        _err 'Service paths and the Compose command must fit on one line.'
        return 1
    fi
    compose_command="$(type -P "${COMPOSE_COMMAND[0]}")" || return 1
    workdir="${SCRIPT_DIR//%/%%}"
    compose_command="$(_unit_quote "$compose_command")"
    for arg in "${COMPOSE_COMMAND[@]:1}" --env-file "$env_file" -f "$SCRIPT_DIR/compose.production.yml"; do
        compose_command+=" $(_unit_quote "$arg")"
    done
    cat >"$unit_file" <<EOF
[Unit]
Description=LabCast production
Requires=docker.service
After=docker.service network-online.target
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=$workdir
ExecCondition=:/usr/bin/grep -qxF "# LabCast setup: production" $(_unit_quote "$env_file")
ExecStart=:$compose_command up -d --build --wait --wait-timeout 180
ExecStop=:$compose_command stop
TimeoutStartSec=0

[Install]
WantedBy=multi-user.target
EOF
}

_setup_service() (
    local target="$1" directory load_state current_dir
    load_state="$(_as_root systemctl show labcast.service --property=LoadState --value)" || return 1
    if [ "$load_state" != not-found ]; then
        current_dir="$(_as_root systemctl show labcast.service --property=WorkingDirectory --value)" || return 1
        if [ "$current_dir" != "$SCRIPT_DIR" ]; then
            _err 'labcast.service already belongs to another installation.'
            return 1
        fi
    fi
    directory="$(mktemp -d)" || return 1
    trap 'rm -rf -- "$directory"' EXIT
    _write_service "$target" "$directory/labcast.service" &&
        _as_root install -m 0644 "$directory/labcast.service" /etc/systemd/system/labcast.service &&
        _as_root systemctl daemon-reload &&
        _as_root systemctl enable labcast.service
)

cmd_setup() (
    local mode=production target source_env setup_env packages=()
    case "$LOCAL_TESTING:${1:-}:$#" in
        1::0) mode=local ;;
        0::0) ;;
        0:--lan:1) mode=lan ;;
        *) _err 'Use ./labcast setup [--lan] or LOCAL_TESTING=1 ./labcast setup.'; return 1 ;;
    esac
    if [ ! -t 0 ] || [ ! -t 2 ]; then
        _err 'Run setup from an interactive terminal so dialog can open.'
        return 1
    fi
    if [ "$mode" = production ] && [ "$EUID" != 0 ] && ! command -v sudo >/dev/null; then
        _err 'Install sudo or run production setup with administrator privileges.'
        return 1
    fi
    if [ "$mode" = production ] &&
        { ! command -v systemctl >/dev/null || [ ! -d /run/systemd/system ]; }; then
        _err 'Production setup requires a running systemd system manager.'
        return 1
    fi
    if ! command -v dialog >/dev/null; then
        _setup_packages dialog || { _err 'Install dialog and rerun setup.'; return 1; }
    fi
    command -v openssl >/dev/null || packages+=(openssl)
    command -v ip >/dev/null || packages+=(iproute2)
    if [ "$mode" = local ]; then
        command -v curl >/dev/null || packages+=(curl)
        command -v tar >/dev/null || packages+=(tar)
        command -v timeout >/dev/null || packages+=(coreutils)
        command -v setsid >/dev/null || packages+=(util-linux)
    fi
    if [ "${#packages[@]}" -gt 0 ]; then
        _setup_packages "${packages[@]}" || return 1
    fi
    if [ ! -s backend/static/js/livekit-client.umd.min.js ]; then
        _err 'Restore the LiveKit browser bundle from the checkout or see scripts/README.md.'
        return 1
    fi
    target="$ENV_FILE"
    if [ "$mode" = production ]; then
        target="$PRODUCTION_ENV_FILE"
    elif [ "$mode" = lan ] && [[ -n "${LABCAST_ENV_FILE:-}" || "$(_setup_mode .env)" == production ]]; then
        _err 'Use another checkout for Docker LAN testing or run LOCAL_TESTING=1 ./labcast setup.'
        return 1
    fi
    target="$(realpath -m -- "$target")" || return 1
    if { [ "$mode" = production ] && [ "$target" = "$(realpath -m -- .env.local)" ]; } ||
        { [ "$mode" = local ] && [ "$target" = "$(realpath -m -- "$PRODUCTION_ENV_FILE")" ]; }; then
        _err 'Production and local testing need different env files.'
        return 1
    fi
    source_env="$target"
    if [ ! -f "$source_env" ]; then
        source_env=.env.example
    fi
    umask 077
    setup_env="$(mktemp -- "${target}.tmp.XXXXXXXX")" || return 1
    trap 'rm -f -- "$setup_env"' EXIT
    cp -- "$source_env" "$setup_env" || return 1
    if [ "$mode" = production ]; then
        _setup_production_env || return 1
    else
        _setup_local_env || return 1
    fi
    local campus_zone
    _setup_input campus_zone 'Campus IANA time zone (for example Asia/Kolkata)' \
        '^[A-Za-z0-9_+/-]+$' "$(_env_get LABCAST_TIME_ZONE "$setup_env")" || return 1
    _env_put LABCAST_TIME_ZONE "$campus_zone" "$setup_env" || return 1
    _clear_screen
    _info "Configuration entered. Checking setup requirements..."
    _setup_secret SECRET_KEY 48 && _setup_secret LIVEKIT_API_KEY 16 &&
        _setup_secret LIVEKIT_API_SECRET 32 || return 1
    if [ -z "$(_env_get MFA_ENCRYPTION_KEY "$setup_env")" ]; then
        local mfa_key
        mfa_key="$(openssl rand -base64 32 | tr '+/' '-_')" || return 1
        _env_put MFA_ENCRYPTION_KEY "$mfa_key" "$setup_env" || return 1
    fi
    if [ "$mode" = local ]; then
        _setup_native || return 1
    else
        _setup_docker "$mode" || return 1
        if [ "$mode" = production ]; then
            if ! _as_root "${COMPOSE_COMMAND[@]}" --env-file "$setup_env" -f compose.production.yml config --quiet; then
                _err 'Docker Compose or the deployment settings failed validation. Fix the reported issue and rerun setup.'
                return 1
            fi
            _setup_service "$target" || return 1
        else
            "${COMPOSE_COMMAND[@]}" --env-file "$setup_env" -f docker-compose.yml config --quiet || return 1
        fi
    fi
    sed -i '/^# LabCast setup: /d' "$setup_env" || return 1
    printf '# LabCast setup: %s\n' "$mode" >>"$setup_env" || return 1
    mv -fT -- "$setup_env" "$target" || return 1

    local start='./labcast up'
    if [ "$mode" = local ]; then
        start="LOCAL_TESTING=1 $start"
    fi
    _ok "Saved $target. Start with $start."
)
