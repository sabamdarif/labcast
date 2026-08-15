# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# LabCast Makefile — system check, cert generation, start, URLs, logs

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

.PHONY: up check cert cert-force hosts down logs restart urls

# ─── Main ────────────────────────────────────────────────────────────────────

up: check cert hosts compose-up wait-healthy urls
	@echo ""
	@echo "$(BOLD)$(GREEN)✓ LabCast is running. Showing live logs (Ctrl+C to stop viewing — services keep running).$(RESET)"
	@$(MAKE) logs

restart: down up

down:
	@echo "$(BOLD)Stopping LabCast...$(RESET)"
	$(COMPOSE) down
	@echo "$(GREEN)✓ Stopped.$(RESET)"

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
	@echo "$(BOLD)$(GREEN)═══════════════════════════════════════$(RESET)"
	@echo "$(BOLD)$(GREEN)  LabCast — Accessible URLs$(RESET)"
	@echo "$(BOLD)$(GREEN)═══════════════════════════════════════$(RESET)"
	@echo ""
	@IP=$$(ip route get 1 2>/dev/null | awk '{print $$7; exit}'); \
	[ -z "$$IP" ] && IP="<your-ip>"; \
	\
	echo "$(BOLD)Main Application$(RESET)"; \
	echo "  $(CYAN)http://localhost$(RESET)           — localhost"; \
	echo "  $(CYAN)http://$$IP$(RESET)        — LAN (IP-based)"; \
	echo "  $(CYAN)http://$(DOMAIN)$(RESET)   — via /etc/hosts"; \
	echo ""; \
	echo "$(BOLD)HTTPS (self-signed cert)$(RESET)"; \
	echo "  $(CYAN)https://localhost$(RESET)          — localhost"; \
	echo "  $(CYAN)https://$(DOMAIN)$(RESET)  — via /etc/hosts"; \
	echo ""; \
	echo "$(BOLD)Admin Panel (host only)$(RESET)"; \
	echo "  $(CYAN)https://localhost:8443/admin/$(RESET)        — Django admin"; \
	echo "  $(CYAN)https://localhost:8443/admin-panel/$(RESET)  — Custom admin"; \
	echo ""; \
	echo "$(BOLD)LiveKit Dashboard$(RESET)"; \
	echo "  $(CYAN)http://localhost:7880$(RESET)"; \
	echo ""; \
	echo "$(BOLD)Attendance & Student Pages$(RESET)"; \
	echo "  $(CYAN)http://localhost/classes/join/<code>/$(RESET)"; \
	echo "  $(CYAN)http://localhost/attendance/class/<pk>/$(RESET)";

# ─── Logs ────────────────────────────────────────────────────────────────────

logs:
	@$(COMPOSE) logs -f

# ─── Help ────────────────────────────────────────────────────────────────────

help:
	@echo "$(BOLD)LabCast Makefile$(RESET)"
	@echo ""
	@echo "  $(GREEN)make up$(RESET)       — check → cert → hosts → start → URLs → live logs"
	@echo "  $(GREEN)make down$(RESET)     — stop all services"
	@echo "  $(GREEN)make restart$(RESET)  — down then up"
	@echo "  $(GREEN)make logs$(RESET)     — follow live logs"
	@echo "  $(GREEN)make check$(RESET)    — run system checks only"
	@echo "  $(GREEN)make cert$(RESET)     — generate self-signed cert (idempotent — skip if exists)"
	@echo "  $(GREEN)make cert-force$(RESET)— regenerate cert even if it exists"
	@echo "  $(GREEN)make urls$(RESET)     — print accessible URLs"
	@echo ""
	@echo "$(DIM)Override domain:  make DOMAIN=myclass.local up$(RESET)"
	@echo "$(DIM)Override compose: make COMPOSE='docker-compose' up$(RESET)"
