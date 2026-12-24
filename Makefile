.PHONY: up down seed demo test benchmark

PY := .venv/bin/python

up:
	docker compose up --build -d

down:
	docker compose down

seed:
	PYTHONPATH=. $(PY) -m ml.train

benchmark:
	PYTHONPATH=. $(PY) -m sim.benchmark

demo:
	PYTHONPATH=. $(PY) -m ml.train
	PYTHONPATH=. $(PY) -m sim.benchmark
	@echo "Start backend: PYTHONPATH=.:backend .venv/bin/uvicorn app.main:app --port 8000"
	@echo "Start frontend: cd frontend && npm run dev"

test:
	PYTHONPATH=. $(PY) -m pytest backend/tests -v
