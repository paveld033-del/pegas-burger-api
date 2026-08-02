# Developer entry points. Every target is also runnable as a plain command.
.PHONY: install dev lint format typecheck test test-unit coverage schema \
        manifest migrate migration docker-dev docker-test clean

install:            ## Install all dependencies (locked)
	uv sync --locked --all-extras

dev:                ## Run the API locally with reload
	uv run uvicorn app.main:create_app --factory --reload

lint:               ## Ruff lint + format check
	uv run ruff check .
	uv run ruff format --check .

format:             ## Auto-fix lint and formatting
	uv run ruff check . --fix
	uv run ruff format .

typecheck:          ## mypy strict
	uv run mypy

test:               ## Full test suite (needs PostgreSQL, see tests/conftest.py)
	uv run pytest

test-unit:          ## Fast tests only (no database)
	uv run pytest tests/unit tests/graphql

coverage:           ## Tests with coverage gate (85%)
	uv run pytest --cov --cov-report=term

schema:             ## Regenerate committed SDL + validate manifest
	uv run python -m app.graphql.export_schema schema/schema.graphql
	uv run python -m app.graphql.validate_schema

manifest:           ## Rebuild persisted operations manifest
	uv run python scripts/build_operations_manifest.py
	uv run python -m app.graphql.validate_schema

migrate:            ## Apply migrations to DATABASE_URL
	uv run alembic upgrade head

migration:          ## Autogenerate a migration: make migration m="add users"
	uv run alembic revision --autogenerate -m "$(m)"

docker-dev:         ## Full dev stack (API + PostgreSQL) with reload
	docker compose -f compose.yml -f compose.dev.yml up --build

docker-test:        ## Start only PostgreSQL for local test runs
	docker run -d --name pegas-test-pg -e POSTGRES_USER=pegas \
	  -e POSTGRES_PASSWORD=pegas -e POSTGRES_DB=pegas -p 5433:5432 postgres:17-alpine

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage coverage.xml junit.xml
