.PHONY: help setup test lint build up down seed clean

help:
	@echo "Available commands:"
	@echo "  setup    - Install all dependencies"
	@echo "  test     - Run all tests"
	@echo "  lint     - Run linter checks"
	@echo "  build    - Build all Docker images"
	@echo "  up       - Start all services with Docker Compose"
	@echo "  down     - Stop all services"
	@echo "  seed     - Generate synthetic test data"
	@echo "  clean    - Clean up artifacts"

setup:
	pip install -r shared/requirements.txt
	pip install pytest pytest-asyncio httpx coverage

test:
	python -m pytest services/ -v --cov=shared --cov=services --cov-report=term

lint:
	python -m flake8 shared/ services/

build:
	docker-compose build

up:
	docker-compose up -d

down:
	docker-compose down

seed:
	python scripts/seed_data.py --num-records 100 --break-rate 0.05 --output test_data.json

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	rm -rf .pytest_cache/ htmlcov/ coverage/
