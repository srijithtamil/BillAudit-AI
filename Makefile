.PHONY: dev backend frontend test

dev:
	@echo "Starting BillAudit AI Backend (port 8000) and Frontend (port 5173)..."
	powershell -NoProfile -Command "Start-Process python -ArgumentList '-m uvicorn app.main:app --app-dir backend --port 8000'; cd frontend; npm run dev -- --port 5173"

backend:
	python -m uvicorn app.main:app --app-dir backend --reload --port 8000

frontend:
	cd frontend && npm run dev -- --port 5173

test:
	python -m pytest backend/tests/test_audit_engine.py -v
