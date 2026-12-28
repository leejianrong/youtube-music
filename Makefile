.DEFAULT_GOAL := help
SHELL := /bin/bash
PY := uv run

# `.venv` and friends are real file targets rather than .PHONY, so a repeat `make sync`
# does no install work at all — Make compares timestamps and skips straight to the
# command. That is what keeps the everyday loop instant.

## -- everyday ---------------------------------------------------------------

up: .venv web/build         ## Start everything: the table on http://127.0.0.1:8080
	$(PY) ymdl serve $(ARGS)

serve: .venv                ## API only, without rebuilding the table
	$(PY) ymdl serve $(ARGS)

web-dev: .venv web/node_modules  ## Frontend work: vite on :5173 with hot reload
	@echo "run 'make api-dev' in another terminal, then open http://localhost:5173"
	cd web && npm run dev

api-dev: .venv              ## Same, with auto-reload and the Vite origin allowed
	$(PY) ymdl serve --dev --reload

sync: .venv                 ## Download every song not yet on disk (ARGS="--limit 5")
	$(PY) ymdl sync $(ARGS)

add: .venv                  ## Add songs: make add ARGS="<url> <url> ..."
	@[ -n "$(ARGS)" ] || { echo 'usage: make add ARGS="<url> [url...]"'; exit 2; }
	$(PY) ymdl add $(ARGS)

find: .venv                 ## Search YouTube Music: make find ARGS="artist song"
	@[ -n "$(ARGS)" ] || { echo 'usage: make find ARGS="artist song"'; exit 2; }
	$(PY) ymdl search $(ARGS)

list: .venv                 ## Show the library
	$(PY) ymdl list $(ARGS)

doctor: .venv               ## Check ffmpeg, libopus, yt-dlp, disk and permissions
	$(PY) ymdl doctor

## -- the running service ----------------------------------------------------

LIVE := $(HOME)/.local/share/ymdl

deploy:                     ## Put origin/main into service on this machine
	deploy/deploy.sh

live-doctor:                ## Check the running service and its library
	cd $(LIVE)/app && YMDL_ROOT=$(LIVE) uv run --no-sync ymdl doctor

## -- quality gate -----------------------------------------------------------

check: lint types test web-check web-test  ## The fast gate: what pre-push and CI both run

lint: .venv                 ## Lint and format check
	$(PY) ruff check .
	$(PY) ruff format --check .

types: .venv                ## Type-check
	$(PY) mypy

test: .venv                 ## The no-infra test layer (~1s)
	$(PY) pytest -q

web-check: web/node_modules ## Type-check the frontend
	cd web && npm run check

web-test: web/node_modules  ## Frontend unit tests (pure logic, no browser)
	cd web && npm run test

test-all: .venv             ## Everything, including tests that hit YouTube
	YMDL_NETWORK_TESTS=1 $(PY) pytest -q -m ""

cov: .venv                  ## Fast layer with a coverage report
	$(PY) pytest -q --cov --cov-report=term-missing

fmt: .venv                  ## Apply formatting and safe lint fixes
	$(PY) ruff format .
	$(PY) ruff check --fix .

## -- housekeeping -----------------------------------------------------------

hooks:                      ## Install the pre-push gate
	git config core.hooksPath .githooks
	@echo "pre-push hook active — bypass a single push with --no-verify"

upgrade-ytdlp: .venv        ## Bump yt-dlp, the one dependency that goes stale fast
	uv lock --upgrade-package yt-dlp
	uv sync
	$(PY) ymdl doctor

clean:                      ## Remove caches and build artefacts (keeps music/ and data/)
	rm -rf .pytest_cache .ruff_cache .mypy_cache htmlcov .coverage dist *.egg-info
	rm -rf web/build web/.svelte-kit
	find . -name __pycache__ -type d -prune -exec rm -rf {} +

## -- internals --------------------------------------------------------------
##
## Real file targets, not .PHONY. `make up` a second time compares timestamps, finds
## nothing changed, and goes straight to starting the server.

.venv: pyproject.toml uv.lock
	uv sync --frozen
	@touch .venv

uv.lock: pyproject.toml
	uv lock
	@# uv leaves the file untouched when nothing resolved differently, which would make
	@# this rule re-run on every single make invocation.
	@touch uv.lock

web/node_modules: web/package-lock.json
	cd web && npm ci
	@touch web/node_modules

# Rebuilds when any source file is newer than the build. `shell find` runs at parse time,
# which is fine here: a file added since make started is picked up on the next run.
web/build: web/node_modules $(shell find web/src web/static -type f 2>/dev/null) web/vite.config.ts
	cd web && npm run build
	@touch web/build

help:
	@echo "ymdl — local YouTube -> Opus music library"
	@echo
	@grep -hE '^[a-z][a-z-]*:.*##' $(MAKEFILE_LIST) \
		| awk -F':.*##' '{printf "  \033[36m%-14s\033[0m%s\n", $$1, $$2}'
	@echo
	@echo "  make up is the one command: it installs, builds and serves."

.PHONY: deploy live-doctor up serve web-dev api-dev sync add find list doctor check lint types test \
        web-check web-test test-all cov fmt hooks upgrade-ytdlp clean help
