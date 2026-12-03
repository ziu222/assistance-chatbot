.PHONY: dev-infra lint test test-backend test-frontend test-widget docker-build prod-up prod-down

dev-infra:
	docker compose up -d postgres redis

lint:
	cd backend && uv run ruff check . && uv run ruff format --check .
	cd frontend && npm run typecheck
	cd widget && npm run build

test-backend:
	cd backend && uv run pytest -q

test-frontend:
	cd frontend && npm test

test-widget:
	cd widget && npm test

test: test-backend test-frontend test-widget

docker-build:
	docker build -f backend/Dockerfile -t atlas-backend:local .
	docker build -f frontend/Dockerfile -t atlas-frontend:local frontend

prod-up:
	docker compose -f deploy/local/compose.prod.yaml up --build -d

prod-down:
	docker compose -f deploy/local/compose.prod.yaml down
