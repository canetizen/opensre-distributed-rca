# opensre-distributed-rca Makefile - convenience targets for build, run, scenarios.
#
# Created by: Mustafa Can Caliskan
# Date: 2026-04-25

.DEFAULT_GOAL := help
SHELL := /bin/bash

CMS_SERVICES := radar-sensor esm-sensor eo-sensor track-fusion threat-evaluator command-center effector-manager tactical-display

# Local LLM pulled by `make ollama-pull`.
OLLAMA_MODEL ?= qwen2.5:7b

# Upstream OpenSRE source — cloned by `make opensre-image` directly inside
# the Docker build so no host-side staging is needed. Override repo/ref to
# build from a fork or a different branch.
OPENSRE_REPO ?= https://github.com/Tracer-Cloud/opensre.git
OPENSRE_REF  ?= v2026.4.25

.PHONY: help
help:
	@echo "opensre-distributed-rca — common targets"
	@echo ""
	@echo "First-time host setup (sudo will prompt):"
	@echo "  make ollama-install     - install Ollama on the host (curl|sh)"
	@echo "  make ollama-config      - bind Ollama to 0.0.0.0:11434 + restart"
	@echo "  make ollama-pull        - pull the local LLM ($(OLLAMA_MODEL))"
	@echo "  make opensre-image      - clone upstream source + build CLI image"
	@echo "  make bootstrap          - all four steps above, in order"
	@echo ""
	@echo "Lifecycle:"
	@echo "  make build              - build the 8 CMS service images"
	@echo "  make up                 - CMS + observability"
	@echo "  make up-sre             - CMS + observability + OpenSRE"
	@echo "  make ps                 - container status"
	@echo "  make logs S=<name>      - tail logs for service <name>"
	@echo "  make down               - stop everything"
	@echo "  make clean              - stop + remove volumes (data wiped)"
	@echo ""
	@echo "Chaos scenarios:"
	@echo "  make scenarios                       - list available scenarios"
	@echo "  make scenario NAME=<scenario>        - inject failure (no investigation)"
	@echo "  make scenario-clear NAME=<scenario>  - revert failure"
	@echo "  make run NAME=<scenario>             - inject + investigate + cleanup, isolated"
	@echo "  make run-all                         - run every scenario through OpenSRE, isolated"
	@echo ""
	@echo "Code quality:"
	@echo "  make lint | format | typecheck | test | check"

# --- one-time host setup -------------------------------------------------

.PHONY: bootstrap
bootstrap: ollama-install ollama-config ollama-pull opensre-image

.PHONY: ollama-install
ollama-install:
	@if command -v ollama >/dev/null 2>&1; then \
		echo "ollama already installed: $$(ollama --version 2>&1 | head -1)"; \
	else \
		echo ">>> installing ollama on the host (sudo may prompt)"; \
		curl -fsSL https://ollama.com/install.sh | sh; \
	fi

.PHONY: ollama-config
ollama-config:
	@echo ">>> configuring Ollama to listen on 0.0.0.0:11434 (sudo will prompt)"
	sudo mkdir -p /etc/systemd/system/ollama.service.d
	sudo tee /etc/systemd/system/ollama.service.d/override.conf > /dev/null <<-'EOF'
		[Service]
		Environment="OLLAMA_HOST=0.0.0.0:11434"
	EOF
	sudo systemctl daemon-reload
	sudo systemctl restart ollama
	@sleep 2
	@curl -sf http://localhost:11434/api/version >/dev/null && echo "ok: ollama listening" || echo "WARN: ollama not responding on :11434 yet"

.PHONY: ollama-pull
ollama-pull:
	@echo ">>> pulling $(OLLAMA_MODEL) (~5 GB)"
	ollama pull $(OLLAMA_MODEL)

.PHONY: opensre-image
opensre-image:
	@echo ">>> building opensre-distributed-rca/opensre-cli:local from $(OPENSRE_REPO)@$(OPENSRE_REF)"
	docker build -f Dockerfile.opensre \
		--build-arg OPENSRE_REPO=$(OPENSRE_REPO) \
		--build-arg OPENSRE_REF=$(OPENSRE_REF) \
		-t opensre-distributed-rca/opensre-cli:local .

# --- lifecycle -------------------------------------------------------

.PHONY: build
build:
	docker compose build

.PHONY: up
up:
	docker compose up -d
	@echo ""
	@echo "Stack is up. URLs:"
	@echo "  Grafana:           http://localhost:13000  (anonymous Admin)"
	@echo "  Prometheus:        http://localhost:19090"
	@echo "  Tactical Display:  http://localhost:18080/api/picture"

.PHONY: up-sre
up-sre:
	docker compose --profile sre up -d
	@echo ""
	@echo "SRE profile up. Ollama runs on the host; verify the model with:"
	@echo "  ollama list   (should include $(OLLAMA_MODEL))"

.PHONY: down
down:
	docker compose --profile sre down

.PHONY: clean
clean:
	docker compose --profile sre down -v

.PHONY: ps
ps:
	docker compose ps

.PHONY: logs
logs:
	@if [ -z "$(S)" ]; then echo "usage: make logs S=<service-name>"; exit 1; fi
	docker compose logs -f --tail=100 $(S)

# --- chaos scenarios -----------------------------------------------------

.PHONY: scenarios
scenarios:
	@echo "Available scenarios:"
	@for s in scenarios/*/; do echo "  - $$(basename $$s)"; done

.PHONY: scenario
scenario:
	@if [ -z "$(NAME)" ]; then echo "usage: make scenario NAME=<scenario>"; exit 1; fi
	@if [ ! -d "scenarios/$(NAME)" ]; then echo "unknown scenario: $(NAME)"; exit 1; fi
	@echo ">>> injecting scenario: $(NAME)"
	bash scenarios/$(NAME)/inject.sh

.PHONY: scenario-clear
scenario-clear:
	@if [ -z "$(NAME)" ]; then echo "usage: make scenario-clear NAME=<scenario>"; exit 1; fi
	@echo ">>> reverting scenario: $(NAME)"
	bash scenarios/$(NAME)/cleanup.sh

.PHONY: run-all
run-all:
	@echo ">>> running every chaos scenario through OpenSRE with strict isolation"
	bash scripts/run-all-investigations.sh

.PHONY: run
run:
	@if [ -z "$(NAME)" ]; then echo "usage: make run NAME=<scenario>"; exit 1; fi
	@if [ ! -d "scenarios/$(NAME)" ]; then echo "unknown scenario: $(NAME)"; exit 1; fi
	bash scripts/run-all-investigations.sh $(NAME)

# --- code quality --------------------------------------------------------

.PHONY: lint
lint:
	ruff check shared_lib services

.PHONY: format
format:
	black shared_lib services
	ruff check --fix shared_lib services

.PHONY: typecheck
typecheck:
	mypy shared_lib services

.PHONY: test
test:
	pytest

.PHONY: check
check: lint typecheck test
