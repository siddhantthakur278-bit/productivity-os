.PHONY: install init api worker web test
install: ; python -m pip install -e '.[dev]' && cd web && npm ci
init:    ; set -a; . ./.env; set +a; alembic upgrade head && python -m app init
api:     ; set -a; . ./.env; set +a; python -m app api
worker:  ; set -a; . ./.env; set +a; python -m app worker
web:     ; cd web && npm run dev
test:    ; pytest -q
