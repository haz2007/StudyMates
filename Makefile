.PHONY: help dev down install lint format typecheck test api-types migrate migration worker

help: ## Show available commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

dev: ## Start the whole stack in Docker (frontend :5173, API :8000, mail :8025)
	docker compose up --build

down: ## Stop the stack
	docker compose down

install: ## Install backend and frontend dependencies locally
	cd backend && uv sync
	cd frontend && npm ci

lint: ## Run all linters
	cd backend && uv run ruff check . && uv run ruff format --check .
	cd frontend && npm run lint && npm run format:check

format: ## Auto-format all code
	cd backend && uv run ruff check --fix . && uv run ruff format .
	cd frontend && npm run format

typecheck: ## Run mypy and tsc
	cd backend && uv run mypy app tests alembic
	cd frontend && npm run typecheck

test: ## Run all tests (backend needs Postgres: `docker compose up -d db`)
	cd backend && uv run pytest --cov=app.domain --cov-report=term-missing:skip-covered --cov-fail-under=90
	cd frontend && npm test

api-types: ## Regenerate openapi.json and the frontend API types after changing the API
	cd backend && uv run python -m scripts.export_openapi
	cd frontend && npm run api:types

migrate: ## Apply database migrations
	cd backend && uv run alembic upgrade head

migration: ## Create a migration from model changes: make migration m="add users"
	cd backend && uv run alembic revision --autogenerate -m "$(m)"

worker: ## Run background jobs locally with the scheduler (needs Redis: `docker compose up -d redis`)
	cd backend && uv run celery -A app.workers.celery_app worker --beat --loglevel=INFO
