.PHONY: help dev build up down logs test eval eval-injection eval-injection-dry clean

help:
	@echo ""
	@echo "  AutoAgent — Dev Commands"
	@echo "  ─────────────────────────────────"
	@echo "  make dev      Start backend + frontend locally (no Docker)"
	@echo "  make up       Start full stack with Docker Compose"
	@echo "  make down     Stop all containers"
	@echo "  make logs     Tail container logs"
	@echo "  make test     Run unit tests"
	@echo "  make eval     Run agent evaluation harness"
	@echo "  make eval-injection      Prompt-injection eval against the live model"
	@echo "  make eval-injection-dry  Same eval with scripted models (no API key)"
	@echo "  make clean    Remove containers, volumes, pycache"
	@echo ""

dev:
	@echo "Starting backend..."
	cd backend && uvicorn main:app --reload --port 8000 &
	@echo "Starting frontend..."
	cd frontend && npm run dev

up:
	docker-compose up --build -d
	@echo "✅ Running at http://localhost:3000"

down:
	docker-compose down

logs:
	docker-compose logs -f

test:
	cd backend && python -m pytest tests/ -v

eval:
	cd backend && python -m evals.eval_harness

eval-json:
	cd backend && python -m evals.eval_harness --output eval_report.json && cat eval_report.json

eval-injection:
	cd backend && python -m evals.injection_eval --output injection_report.json --markdown injection_report.md

eval-injection-dry:
	cd backend && python -m evals.injection_eval --dry-run

install-backend:
	cd backend && pip install -r requirements.txt && playwright install chromium

install-frontend:
	cd frontend && npm install

install: install-backend install-frontend

clean:
	docker-compose down -v --remove-orphans
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	rm -rf backend/data frontend/dist
