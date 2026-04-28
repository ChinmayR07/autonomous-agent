.PHONY: help dev build up down logs test clean

PYTHON ?= $(shell command -v python3.12 || command -v python3.11 || command -v python3)
NPM_PATH := $(if $(NVM_BIN),$(NVM_BIN):$(PATH),$(PATH))
NPM := env PATH="$(NPM_PATH)" npm

help:
	@echo ""
	@echo "  AutoAgent — Dev Commands"
	@echo "  ─────────────────────────────────"
	@echo "  make dev      Start backend + frontend locally (no Docker)"
	@echo "  make up       Start full stack with Docker Compose"
	@echo "  make down     Stop all containers"
	@echo "  make logs     Tail container logs"
	@echo "  make test     Run backend tests"
	@echo "  make clean    Remove containers, volumes, pycache"
	@echo ""

dev:
	@echo "Starting backend..."
	cd backend && $(PYTHON) -m uvicorn main:app --reload --port 8000 &
	@echo "Starting frontend..."
	cd frontend && $(NPM) run dev

up:
	docker-compose up --build -d
	@echo "✅ Running at http://localhost:3000"

down:
	docker-compose down

logs:
	docker-compose logs -f

test:
	cd backend && $(PYTHON) -m pytest tests/ -v

install-backend:
	cd backend && $(PYTHON) -m pip install -r requirements.txt && $(PYTHON) -m playwright install chromium

install-frontend:
	cd frontend && $(NPM) install

install: install-backend install-frontend

clean:
	docker-compose down -v --remove-orphans
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	rm -rf backend/data frontend/dist
