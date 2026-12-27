# Productivity OS (Phase 1)

A small orchestrator running 15 logical agents (Pods 6, 2, 8): tasks, schedule, attendance,
assignments, exams, approvals. No AI calls and no paid APIs. See `docs/`.

## Apple Silicon Mac, native (lightest)
Not yet tested on a Mac.

```bash
brew install python@3.13 node@22
export PATH="$(brew --prefix node@22)/bin:$PATH"
python3.13 -m venv .venv && source .venv/bin/activate
make install
cp .env.example .env            # set API_TOKEN: openssl rand -hex 32
make init
make api                        # terminal 1
make worker                     # terminal 2
cp web/.env.local.example web/.env.local   # same API_TOKEN
make web                        # terminal 3, http://127.0.0.1:3000
```
This uses SQLite. For PostgreSQL set `DATABASE_URL=postgresql+psycopg://user:pass@host/db`.

## Always-on server
On a Linux VPS with Docker:

```bash
cp .env.example .env    # set API_TOKEN and POSTGRES_PASSWORD (hex only), chmod 600 .env
docker compose up -d --build
docker compose ps
```
Nothing is exposed publicly. From the Mac: `ssh -N -L 8000:127.0.0.1:8000 you@server`, then run only
`make web` with the server's token. Keep SSH key-only and the firewall closed except port 22.

Update: `git pull && docker compose up -d --build`. Roll back: check out the previous commit and repeat.

Nightly backup (install `postgresql-client-16`, create the key once with `openssl rand -hex 32`,
and keep a copy of the key somewhere else):

```cron
15 2 * * * cd /srv/productivity-os && PGURL=postgresql://pos:PASSWORD@127.0.0.1:5433/pos BACKUP_KEY_FILE=/root/backup.key BACKUP_DIR=/srv/backups scripts/backup.sh
```
Restore: stop `api` and `worker`, create an empty database, run `scripts/restore.sh FILE`.

## API
Interactive docs at `/docs` while the API runs; static copy in `docs/openapi.json`. Every route except
`/health` needs `Authorization: Bearer $API_TOKEN`.

```bash
curl -X POST localhost:8000/courses -H "Authorization: Bearer $API_TOKEN" \
  -H 'content-type: application/json' -d '{"code":"CS301","name":"Operating Systems"}'
```

| Do | Route |
|---|---|
| Add data | `POST /tasks`, `/courses`, `/attendance`, `/assignments`, `/exams` |
| See state | `GET /overview`, `/agents` |
| Run, cancel, replay | `POST /helpers/{id}/run`, `/jobs/{id}/cancel`, `/jobs/{id}/replay` |
| Events | `POST /events`, `/events/{id}/replay` |
| Approvals | `DELETE /tasks/{id}` requests one; `POST /approvals/{id}/decision` |
| Pause | `PUT /automation` |

## Adding a pod
Copy a file in `app/pods/`, define one `LeadConfig` and four `Helper`s, add it to
`app/pods/__init__.py`.

## Tests
`pytest`. Set `TEST_POSTGRES_URL` to a **disposable** database to also test PostgreSQL; its tables are dropped.
