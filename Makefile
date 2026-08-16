# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# LabCast Makefile — system check, cert generation, start, URLs, logs
# Set NO_DOCKER=1 to run Django directly on the host (no Docker).

DOMAIN       ?= labcast.bcrec.com
CERT_DIR     ?= ./certs
CERT_CRT     := $(CERT_DIR)/labcast.crt
CERT_KEY     := $(CERT_DIR)/labcast.key
COMPOSE      ?= docker compose
BOLD          = $(shell printf '\033[1m')
DIM           = $(shell printf '\033[2m')
GREEN         = $(shell printf '\033[32m')
YELLOW        = $(shell printf '\033[33m')
RED           = $(shell printf '\033[31m')
CYAN          = $(shell printf '\033[36m')
RESET         = $(shell printf '\033[0m')

.PHONY: up check cert cert-force hosts down clean logs restart urls

# ─── Main ────────────────────────────────────────────────────────────────────

ifdef NO_DOCKER
up:
	@echo "$(BOLD)Starting LabCast directly (NO_DOCKER)...$(RESET)"
	cd backend && uv sync --frozen 2>/dev/null || uv sync
	cd backend && uv run manage.py migrate
	cd backend && uv run manage.py collectstatic --noinput
	@echo ""
	@echo "$(BOLD)$(GREEN)╔══════════════════════════════════════════════════════╗$(RESET)"
	@echo "$(BOLD)$(GREEN)║  LabCast running at http://localhost:8000           ║$(RESET)"
	@echo "$(BOLD)$(GREEN)║  Ctrl+C to stop                                    ║$(RESET)"
	@echo "$(BOLD)$(GREEN)╚══════════════════════════════════════════════════════╝$(RESET)"
	@echo ""
	cd backend && uv run manage.py runserver 0.0.0.0:8000
else
up: check cert hosts compose-up wait-healthy urls
	@echo ""
	@echo "$(BOLD)$(GREEN)✓ LabCast is running. Showing live logs (Ctrl+C to stop viewing — services keep running).$(RESET)"
	@$(MAKE) logs
endif

restart: down up

down:
	@echo "$(BOLD)Stopping LabCast...$(RESET)"
	$(COMPOSE) down -v --rmi local --remove-orphans 2>/dev/null; \
	rm -f certs/labcast.crt certs/labcast.key
	@echo "$(GREEN)✓ Stopped — containers, volumes, images, and certs cleaned.$(RESET)"

# Remove everything including cached build layers (slower, but guaranteed fresh).
clean:
	@echo "$(BOLD)Full cleanup...$(RESET)"
	$(COMPOSE) down -v --rmi all --remove-orphans 2>/dev/null; \
	rm -f certs/labcast.crt certs/labcast.key
	@echo "$(GREEN)✓ All cleaned. Next 'make up' will be a fresh build.$(RESET)"

# ─── System Checks ───────────────────────────────────────────────────────────

check:
	@echo "$(BOLD)══════════ LabCast Pre-flight Checks ══════════$(RESET)"
	@errors=0; \
	\
	# Docker \
	if command -v docker >/dev/null 2>&1; then \
		echo "  $(GREEN)✓$(RESET) Docker found"; \
		if docker info >/dev/null 2>&1; then \
			echo "  $(GREEN)✓$(RESET) Docker daemon running"; \
		else \
			echo "  $(RED)✗$(RESET) Docker daemon NOT running — start it with: systemctl start docker"; \
			errors=$$((errors + 1)); \
		fi; \
	else \
		echo "  $(RED)✗$(RESET) Docker NOT installed"; \
		errors=$$((errors + 1)); \
	fi; \
	\
	# Docker Compose \
	if $(COMPOSE) version >/dev/null 2>&1; then \
		echo "  $(GREEN)✓$(RESET) Docker Compose available"; \
	else \
		echo "  $(RED)✗$(RESET) Docker Compose NOT found"; \
		errors=$$((errors + 1)); \
	fi; \
	\
	# OpenSSL \
	if command -v openssl >/dev/null 2>&1; then \
		echo "  $(GREEN)✓$(RESET) OpenSSL available"; \
	else \
		echo "  $(YELLOW)⚠$(RESET) OpenSSL missing — cert generation skipped"; \
	fi; \
	\
	# .env \
	if [ -f .env ]; then \
		echo "  $(GREEN)✓$(RESET) .env file exists"; \
		if grep -q "CHANGEME" .env 2>/dev/null; then \
			echo "  $(RED)✗$(RESET) SECRET_KEY still has default value — generate one with: openssl rand -base64 48"; \
			errors=$$((errors + 1)); \
		else \
			echo "  $(GREEN)✓$(RESET) SECRET_KEY looks set"; \
		fi; \
	else \
		echo "  $(RED)✗$(RESET) .env file missing — copy .env.example to .env and configure it"; \
		errors=$$((errors + 1)); \
	fi; \
	\
	# LiveKit JS bundle \
	if [ -f backend/static/js/livekit-client.umd.min.js ]; then \
		echo "  $(GREEN)✓$(RESET) livekit-client JS bundle present"; \
	else \
		echo "  $(YELLOW)⚠$(RESET) livekit-client JS bundle missing — run: cd backend && uv run python ../scripts/download_livekit_client.py"; \
	fi; \
	\
	# Ports \
	for port in 80 443 8443 7880 7881 7882 7883; do \
		if ss -tlnp 2>/dev/null | grep -q ":$port "; then \
			echo "  $(YELLOW)⚠$(RESET) Port $$port already in use (may be previous LabCast instance)"; \
		fi; \
	done; \
	\
	# Config files \
	for f in docker-compose.yml caddy/Caddyfile livekit/config/livekit.yaml; do \
		if [ -f "$$f" ]; then \
			echo "  $(GREEN)✓$(RESET) $$f exists"; \
		else \
			echo "  $(RED)✗$(RESET) $$f missing"; \
			errors=$$((errors + 1)); \
		fi; \
	done; \
	\
	if [ $$errors -gt 0 ]; then \
		echo ""; \
		echo "$(BOLD)$(RED)✗ $$errors issue(s) found. Fix them before running 'make up'.$(RESET)"; \
		exit 1; \
	else \
		echo ""; \
		echo "$(BOLD)$(GREEN)✓ All checks passed.$(RESET)"; \
	fi

# ─── Self-Signed Certificate ─────────────────────────────────────────────────

# `make cert` is idempotent: nothing to do once certs/labcast.crt exists.
cert: $(CERT_CRT)

# Regenerate the cert unconditionally (e.g. after changing DOMAIN).
cert-force:
	@rm -f $(CERT_CRT) $(CERT_KEY)
	@$(MAKE) cert

$(CERT_CRT):
	@echo "$(BOLD)Generating self-signed TLS certificate for $(DOMAIN)...$(RESET)"
	@mkdir -p $(CERT_DIR)
	openssl req -x509 -nodes -days 3650 -newkey rsa:2048 \
		-keyout $(CERT_KEY) \
		-out $(CERT_CRT) \
		-subj "/CN=$(DOMAIN)/O=LabCast" \
		-addext "subjectAltName=DNS:$(DOMAIN),DNS:localhost,IP:127.0.0.1" \
		2>/dev/null
	@echo "$(GREEN)✓ Certificate generated:$(RESET)"
	@echo "    Cert: $(CERT_CRT)"
	@echo "    Key:  $(CERT_KEY)"

# ─── /etc/hosts Entry ────────────────────────────────────────────────────────

hosts:
	@echo "$(BOLD)Checking /etc/hosts for $(DOMAIN)...$(RESET)"
	@if grep -q "127.0.0.1.*$(DOMAIN)" /etc/hosts 2>/dev/null; then \
		echo "$(GREEN)✓ $(DOMAIN) already in /etc/hosts$(RESET)"; \
	else \
		if command -v sudo >/dev/null 2>&1; then \
			echo "$(YELLOW)Adding $(DOMAIN) → 127.0.0.1 to /etc/hosts...$(RESET)"; \
			if sudo sh -c 'echo "127.0.0.1 $(DOMAIN)" >> /etc/hosts' 2>/dev/null; then \
				echo "$(GREEN)✓ Added.$(RESET)"; \
			else \
				echo "$(YELLOW)⚠ Could not modify /etc/hosts (sudo may have failed).$(RESET)"; \
				echo "  Add this line manually:    127.0.0.1 $(DOMAIN)"; \
				echo "  Or run: echo '127.0.0.1 $(DOMAIN)' | sudo tee -a /etc/hosts"; \
			fi; \
		else \
			echo "$(YELLOW)⚠ sudo not available — add this line manually:$(RESET)"; \
			echo "    127.0.0.1 $(DOMAIN)"; \
		fi; \
	fi

# ─── Docker Compose ──────────────────────────────────────────────────────────

compose-up:
	$(COMPOSE) up -d --build

wait-healthy:
	@echo "$(BOLD)Waiting for services to become healthy...$(RESET)"
	@for svc in django livekit; do \
		printf "  $(DIM)$$svc$(RESET) "; \
		for i in $$(seq 1 60); do \
			status=$$($(COMPOSE) ps --format '{{.Status}}' $$svc 2>/dev/null); \
			case "$$status" in \
				*healthy*) printf "$(GREEN)✓$(RESET)\n"; break;; \
				*unhealthy*) printf "$(RED)✗$(RESET)\n"; break;; \
				*"Up"*) printf ".";; \
				"") printf ".";; \
				*) printf ".";; \
			esac; \
			sleep 2; \
		done; \
		[ "$$status" = "$${status#*healthy}" ] && echo "  $(YELLOW)⚠ $$svc not healthy (status: $$status)$(RESET)" || true; \
	done

# ─── URLs ────────────────────────────────────────────────────────────────────

urls:
	@echo ""
	@echo "$(BOLD)$(GREEN)═══════════════════════════════════════════════════════════════$(RESET)"
	@echo "$(BOLD)$(GREEN)  LabCast — Accessible URLs$(RESET)"
	@echo "$(BOLD)$(GREEN)═══════════════════════════════════════════════════════════════$(RESET)"
	@echo ""
	@IP=$$(ip route get 1 2>/dev/null | awk '{print $$7; exit}'); \
	[ -z "$$IP" ] && IP="<your-ip>"; \
	\
	echo "$(BOLD)┌─ Teachers & Students (over LAN) ─────────────────────────┐$(RESET)"; \
	echo ""; \
	echo "  $(BOLD)Main app — HTTP$(RESET)"; \
	echo "  $(CYAN)http://localhost$(RESET)"; \
	echo "  $(CYAN)http://$$IP$(RESET)"; \
	echo "  $(CYAN)http://$(DOMAIN)$(RESET)"; \
	echo "  $(DIM)  Teacher dashboard, classes, student join pages$(RESET)"; \
	echo ""; \
	echo "  $(BOLD)Main app — HTTPS (self-signed cert)$(RESET)"; \
	echo "  $(CYAN)https://localhost$(RESET)"; \
	echo "  $(CYAN)https://$(DOMAIN)$(RESET)"; \
	echo ""; \
	echo "  $(BOLD)Teacher pages$(RESET)"; \
	echo "  $(CYAN)/dashboard/$(RESET)              — Teacher dashboard (stats, classes, enrollments)"; \
	echo "  $(CYAN)/classes/$(RESET)                — Class list & management"; \
	echo "  $(CYAN)/classes/<id>/$(RESET)           — Class detail (roster, broadcast, attendance)"; \
	echo "  $(CYAN)/broadcast/<id>/teach/$(RESET)   — Share screen (LiveKit)"; \
	echo "  $(CYAN)/pending-requests/$(RESET)       — Approve/reject student device requests"; \
	echo "  $(CYAN)/blocked-devices/$(RESET)        — View & unblock devices"; \
	echo "  $(CYAN)/security-events/$(RESET)        — Security event log"; \
	echo ""; \
	echo "  $(BOLD)Student pages$(RESET)"; \
	echo "  $(CYAN)/classes/join/<code>/$(RESET)   — Join a class (identity form → watch broadcast)"; \
	echo "  $(CYAN)/devices/enroll/$(RESET)         — Enroll device (request teacher approval)"; \
	echo "  $(CYAN)/devices/status/$(RESET)         — Check enrollment status"; \
	echo ""; \
	echo "$(BOLD)┌─ Host System Admin (local machine only) ─────────────────┐$(RESET)"; \
	echo ""; \
	echo "  $(BOLD)Custom admin panel$(RESET)"; \
	echo "  $(CYAN)https://localhost:8443/admin-panel/$(RESET)"; \
	echo "  $(DIM)  Register teacher devices, manage lab IPs$(RESET)"; \
	echo ""; \
	echo "  $(BOLD)Edirect Django admin (break-glass)$(RESET)"; \
	echo "  $(CYAN)https://localhost:8443/admin/$(RESET)"; \
	echo "  $(DIM)  Raw DB access — users, devices, tokens$(RESET)"; \
	echo ""; \
	echo "$(BOLD)┌─ Infrastructure ──────────────────────────────────────────┐$(RESET)"; \
	echo ""; \
	echo "  $(CYAN)http://localhost:7880$(RESET)    — LiveKit dashboard (media server)"; \
	echo ""

# ─── Logs ────────────────────────────────────────────────────────────────────

logs:
	@$(COMPOSE) logs -f

# ─── Help ────────────────────────────────────────────────────────────────────

help:
	@echo "$(BOLD)LabCast Makefile$(RESET)"
	@echo ""
	@echo "  $(GREEN)make up$(RESET)       — check → cert → hosts → start → URLs → live logs"
	@echo "  $(GREEN)make NO_DOCKER=1 up$(RESET) — run Django directly on host (no Docker)"
	@echo "  $(GREEN)make down$(RESET)     — stop all services, clean volumes/images/certs"
	@echo "  $(GREEN)make clean$(RESET)    — full cleanup (all images, cached layers)"
	@echo "  $(GREEN)make restart$(RESET)  — down then up"
	@echo "  $(GREEN)make logs$(RESET)     — follow live logs"
	@echo "  $(GREEN)make check$(RESET)    — run system checks only"
	@echo "  $(GREEN)make cert$(RESET)     — generate self-signed cert (idempotent — skip if exists)"
	@echo "  $(GREEN)make cert-force$(RESET)— regenerate cert even if it exists"
	@echo "  $(GREEN)make urls$(RESET)     — print accessible URLs"
	@echo ""
	@echo "$(DIM)Override domain:  make DOMAIN=myclass.local up$(RESET)"
	@echo "$(DIM)Override compose: make COMPOSE='docker-compose' up$(RESET)"
	@echo "$(DIM)No Docker:        make NO_DOCKER=1 up$(RESET)"