.PHONY: help up down restart build logs ps \
        etl etl-local \
        db-connect db-reset db-init \
        test test-extraction test-validation test-api \
        venv install \
        api-local health \
        clean

# ── Config ────────────────────────────────────────────────────────────────────

COMPOSE  = docker-compose
PSQL     = psql -h localhost -p 5433 -U pipeline -d warehouse
PYTHON   = python
PYTEST   = pytest

# ── Help ──────────────────────────────────────────────────────────────────────

help:
	@echo ""
	@echo "  Corporate Credit Rating Pipeline"
	@echo ""
	@echo "  Docker"
	@echo "    make up           Start all services (detached)"
	@echo "    make down         Stop all services"
	@echo "    make reset        Full reset — stop, remove volumes, restart"
	@echo "    make restart      Restart all services"
	@echo "    make build        Rebuild images"
	@echo "    make ps           Show running containers"
	@echo "    make logs         Stream logs from all services"
	@echo "    make logs-api     Stream api logs"
	@echo "    make logs-etl     Stream etl logs"
	@echo "    make logs-db      Stream postgres logs"
	@echo ""
	@echo "  ETL"
	@echo "    make etl          Run ETL inside Docker"
	@echo "    make etl-local    Run ETL locally (needs local Postgres)"
	@echo ""
	@echo "  Database"
	@echo "    make db-connect   Open psql shell"
	@echo "    make db-reset     Truncate all tables (keep schema)"
	@echo "    make db-init      Re-apply schema (init_warehouse.sql)"
	@echo ""
	@echo "  Testing"
	@echo "    make test         Run all tests"
	@echo "    make test-x       Run extraction tests"
	@echo "    make test-v       Run validation tests"
	@echo "    make test-api     Run API tests"
	@echo ""
	@echo "  Local Dev"
	@echo "    make venv         Create virtual environment"
	@echo "    make install      Install Python dependencies"
	@echo "    make api-local    Run API server locally (hot-reload)"
	@echo "    make health       Check API health"
	@echo ""
	@echo "    make clean        Remove venv, __pycache__, .pyc files"
	@echo ""

# ── Docker ────────────────────────────────────────────────────────────────────

up:
	$(COMPOSE) up -d

down:
	$(COMPOSE) down

reset:
	$(COMPOSE) down -v
	$(COMPOSE) up -d

restart:
	$(COMPOSE) restart

build:
	$(COMPOSE) build

ps:
	$(COMPOSE) ps

logs:
	$(COMPOSE) logs -f

logs-api:
	$(COMPOSE) logs -f api

logs-etl:
	$(COMPOSE) logs -f etl

logs-db:
	$(COMPOSE) logs -f postgres

# ── ETL ───────────────────────────────────────────────────────────────────────

etl:
	$(COMPOSE) run --rm etl python src/credit_rating_etl.py

etl-local:
	$(PYTHON) src/credit_rating_etl.py

# ── Database ──────────────────────────────────────────────────────────────────

db-connect:
	$(PSQL)

db-reset:
	$(PSQL) -f scripts/clean_warehouse.sql

db-init:
	$(PSQL) -f scripts/init_warehouse.sql

# ── Testing ───────────────────────────────────────────────────────────────────

test:
	$(PYTEST) tests/ -v

test-x:
	$(PYTEST) tests/test_extraction.py -v

test-v:
	$(PYTEST) tests/test_validation.py -v

test-api:
	$(PYTEST) tests/test_api.py -v

# ── Local Dev ─────────────────────────────────────────────────────────────────

venv:
	$(PYTHON) -m venv venv
	@echo "Run: source venv/bin/activate"

install:
	pip install -r requirements.txt

api-local:
	uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

health:
	curl -s http://localhost/health | python -m json.tool

# ── Clean ─────────────────────────────────────────────────────────────────────

clean:
	find . -type d -name "__pycache__" -not -path "./venv/*" -exec rm -rf {} +
	find . -name "*.pyc" -not -path "./venv/*" -delete
	find . -name ".pytest_cache" -exec rm -rf {} +
