# Productivity OS

A single-user autonomous personal productivity system designed around **100 logical agents** (20 domain pods, each with 1 lead + 4 helpers) running on **one shared orchestrator** — not 100 processes or AI models.

Optimized for an **Apple Silicon Mac** (16 GB RAM, 512 GB SSD, `Asia/Kolkata`) for local development, voice control, and macOS automation, with a **cloud deployment** (Render + Neon PostgreSQL + Vercel) for always-on background syncing.

> **Status:** All **20 pods / 100 logical agents** are registered, with live GitHub, Codeforces, Gmail (read-only), Gemini LLM gateway (`gemini-3.5-flash-lite`), Discord/Telegram alerts, login-gated Next.js HUD, live macOS wallpaper mode, and hands-free Hinglish/English voice & desktop commands.  
> **Not yet verified:** Docker image & Compose stack on this Mac (Docker is not installed locally), 14-day soak test, full disaster-recovery drill, and the original external 20-Pod specification document (helper designs remain provisional).

## Contents
[What it does](#what-it-does) · [Architecture](#architecture) · [Quick start](#quick-start-apple-silicon-mac) ·
[Voice & macOS control](#voice--macos-control) · [Interfaces](#interfaces) · [Configuration](#configuration) ·
[API](#api) · [How jobs run](#how-jobs-run) · [Deployment](#always-on-deployment) ·
[Backups](#backups-and-restore) · [Testing](#testing) · [Repository map](#repository-map) ·
[Security](#security) · [Troubleshooting](#troubleshooting) · [Limitations](#limitations) · [Roadmap](#roadmap)

---

## What it does

### 20 Domain Pods (20 Leads + 80 Helpers = 100 Logical Agents)

| Tier | Pod | Name | Core Role |
|---|---|---|---|
| 1 | 6 | Supervisor, Ideation and Analytics | Queue health, success rate, dead-job triage, ranked ideas |
| 1 | 7 | Google Meet Host & Voice Orchestrator | Agenda, cached voice briefings, session orchestration, transcripts |
| 1 | 20 | Weekly Strategist and OKR Alignment | Weekly rollups, OKR progress, alignment, priorities |
| 2 | 1 | Email Intelligence | Read-only Gmail sync, dedupe, classification, reply drafts |
| 2 | 2 | Task, Schedule and Progress | Deadlines, hourly planner, progress, conflict warnings |
| 2 | 8 | Academic Assistant | Attendance math, assignments, `EXAM_CRUNCH_MODE`, study plans |
| 2 | 9 | Knowledge and Spaced Repetition | Note ingestion, flashcards, SM-2 review scheduling, search |
| 2 | 18 | Reading and Deep-Learning Curator | Feed collection, ranking, untrusted-text summaries, reading queue |
| 3 | 3 | GitHub and Tech Discovery | Commits/PRs/issues, stale detection, discovery, digests |
| 3 | 4 | Competitive Programming Coach | Codeforces sync (<=1 req / 2 s), weakness analysis, contests |
| 3 | 14 | Code Quality, DevOps and Repo Guardian | CI failures, secret scanning, dependencies, quality reports |
| 3 | 15 | Research, AI and Tech News Radar | News/research collection, dedupe, relevance, synthesis |
| 3 | 16 | Hackathon and Sprint Coordinator | Discovery, registrations, sprint planning, submission checklists |
| 4 | 5 | Opportunities and Applications | Listings, skill matching, tracking, draft applications |
| 4 | 12 | Networking and Personal Brand | Contacts, post ideas, drafts, approval-gated publishing |
| 4 | 13 | Resume, Portfolio and Interview Prep | Tailored resumes, portfolio gaps, prep plans, mock evaluation |
| 5 | 10 | Personal Finance and Expense Tracker | CSV import, categorization, budgets, subscriptions (no payment access) |
| 5 | 11 | Focus, Health and Burnout Guard | Check-ins, focus timer, workload, recovery blocks |
| 5 | 17 | Security, Privacy and Digital Hygiene | Security alerts, token inventory, retention, incident response |
| 5 | 19 | Cloud, Quota and Environment Monitor | API quotas, spend tracking, host metrics, backup checks |

> Helper line-ups are provisional until the original 20-Pod specification document is supplied.

---

## Architecture

```mermaid
flowchart LR
  UI["Dashboard & HUD<br/>(Next.js + Voice)"] -->|Bearer token / cookie gate| API[FastAPI Backend]
  API --> DB[(SQLite or Neon PostgreSQL)]
  S[Scheduler] --> DB
  W[Bounded Worker Pool] <--> DB
  W --> H[100 Logical Agents<br/>20 Leads + 80 Helpers]
  H -->|Events| DB
  API -->|Optional| MAC[macOS Desktop Actions<br/>shell=False]
  API -->|Read-only / Gateway| EXT["GitHub · Codeforces · Gmail · Gemini · Web"]
```

- **Two Python processes:** FastAPI API server, and a bounded worker + scheduler.
- **One database** holds domain data, the durable job queue, events, approvals, LLM usage, sync cursors, and persistent user memory. No Redis or separate message broker required.
- **Hybrid compute:** Lead agents are configuration (`LeadConfig`); helpers are lightweight functions executed lazily from a shared worker pool.
- **Stack:** Python 3.12+ (tested on 3.13.7), FastAPI, Pydantic 2, SQLAlchemy 2, Alembic, Next.js 16, React 19, TypeScript.
- **Full design:** [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)

---

## Quick start (Apple Silicon Mac)

```bash
brew install python@3.13 node@22
export PATH="$(brew --prefix node@22)/bin:$PATH"

python3.13 -m venv .venv && source .venv/bin/activate
make install                                  # Python and web dependencies

cp .env.example .env
openssl rand -hex 32                          # paste into API_TOKEN= in .env
cp web/.env.local.example web/.env.local      # same API_TOKEN= + API_URL=http://127.0.0.1:8000

make init                                     # migrate DB & register all 100 agents
```

Run in three terminals (activate `.venv` in the first two):

```bash
make api       # http://127.0.0.1:8000
make worker    # runs queued jobs & schedules
make web       # http://127.0.0.1:3000 and /hud
```

Default database is local SQLite (`productivity.db`). For PostgreSQL, set `DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/DB` before `make init`.

### Live macOS wallpaper mode (glance-only)

Uses a lightweight PyObjC `WKWebView` launcher (no Swift compilation required):

```bash
./scripts/run_wallpaper.sh 'http://127.0.0.1:3000/hud?mode=wallpaper'
```

> Because macOS Finder's desktop icon layer sits above `kCGDesktopWindowLevelKey`, the wallpaper view is glance-only. Use `http://127.0.0.1:3000/hud` in Chrome/Safari for clicks and voice.

---

## Voice & macOS control

The local FastAPI backend provides safe, strictly allowlisted macOS desktop actions (`app/mac_actions.py`, `shell=False` everywhere, automatically disabled on Linux/cloud hosts).

- **Apps & Websites:** `open chrome`, `open brave`, `open github`, `open reddit.com`, `youtube kholo`, `chatgpt open karo`
- **Split View & VS Code:** `make split view with brave browser and vscode`, `brave aur vscode split view me kholo`, `open folder AI_AGENTS in vs code`, `vscode me productivity-os folder kholo`
- **Browser Tabs:** `close other tabs in chrome`, `close all other tabs in brave`, `close other tabs in safari`, `chrome me baaki tabs band karo`, `new tab` / `naya tab`, `next tab`, `prev tab`, `refresh page`
- **Universal App UI Control:** Resolves real `System Events` process names from each `.app`'s `Contents/Info.plist` (`CFBundleExecutable`) and searches `entire contents` of open windows (plus menu bars) via `on run argv`:
  - `open loggy3 app and start the recording in it` / `open logi 3 and in app click start`
  - `open notes app and click New Note button` / `click New Tab in brave`
- **Media & Music:** `play believer on youtube` (direct autoplay URL), `koi accha gaana suna do`, `pause song` / `gana roko`, `resume video`, `mute`, `volume up` / `volume down`
- **Accessibility & Navigation:** `zoom in` / `text bada`, `zoom out` / `text chhota`, `reset zoom`, `toggle voiceover`, `toggle dark mode`, `brightness up` / `down`, `lock screen`, `open accessibility settings`, `open zoom settings`, `snap left` / `right`, `center window`, `maximize`, `full screen`, `minimize`, `show desktop`, `scroll up` / `down` / `top` / `bottom`
- **Hands-Free Editing & Utilities:** `copy`, `paste`, `cut`, `select all`, `undo`, `redo`, `save`, `find`, `press enter`, `escape`, `read clipboard` / `clipboard padho`, `take screenshot` / `screenshot lo`
- **Persistent Memory & AI:** `my favourite song is <name>`, `mera favourite song kaun sa hai`, `play my favourite song`, `today's target: <goal>`, `remember that <fact>`, web search + page reading summary (`app/integrations/web_research.py`).

> **Permissions note:** Window tiling, keystrokes, and in-app button clicking require macOS **Accessibility** permission (say `open accessibility settings`). Closing browser tabs requires **Automation** permission.

---

## Interfaces

| Where | What |
|---|---|
| `http://127.0.0.1:3000` | Plain dashboard: approvals, schedule, tasks, attendance, events, failed jobs |
| `http://127.0.0.1:3000/hud` | Interactive command-centre HUD (green/blue themes, voice, wake listener, history drawer) |
| `http://127.0.0.1:3000/hud?mode=wallpaper` | Low-overhead wallpaper mode (no blur filters / canvas rain) |
| `http://127.0.0.1:3000/login` | Login gate (`HUD_SESSION_SECRET`) |
| `design/preview.html` | Static HUD demo with sample data; needs no server |

Design rules: [`design/UI_DESIGN.md`](design/UI_DESIGN.md). After editing `web/app/hud/engine/`, run `python3 design/build_preview.py`.

---

## Configuration

Backend (`.env`, gitignored):

| Variable | Default | Meaning |
|---|---|---|
| `API_TOKEN` | required | Bearer token (min 16 chars) |
| `DATABASE_URL` | `sqlite:///./productivity.db` | SQLAlchemy URL (SQLite or Neon PostgreSQL) |
| `TIMEZONE` | `Asia/Kolkata` | Planning & sleep window timezone |
| `SLEEP_START` / `SLEEP_END` | `23:00` / `07:00` | Only priority-0 critical jobs run during sleep |
| `WORKER_CONCURRENCY` | `4` | Max concurrent worker jobs |
| `MEMORY_HIGH_PERCENT` | `85` | Throttles worker to 1 job above this threshold |
| `LEASE_SECONDS` | `30` | Recovery timeout for expired worker leases |
| `POLL_SECONDS` | `1` | Queue check interval |
| `LOG_RETENTION_DAYS` | `30` | Retention window for finished jobs |
| `GITHUB_USERNAME` / `GITHUB_TOKEN` | optional | Read-only GitHub sync (Pod 3) |
| `CODEFORCES_HANDLE` | optional | Codeforces sync (Pod 4, <=1 req / 2 s) |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` / `GOOGLE_REFRESH_TOKEN` | optional | Read-only Gmail OAuth (`gmail.readonly`, Pod 1) |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | optional / `gemini-3.5-flash-lite` | Cloud LLM gateway (budgeted: 80% warn / 90% throttle) |
| `DISCORD_WEBHOOK_URL` / `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` | optional | Outbound alerts |

Frontend (`web/.env.local`, gitignored): `API_URL` (`http://127.0.0.1:8000` for local Mac actions, or your Render URL in production), `API_TOKEN`, `HUD_SESSION_SECRET`.

---

## API

`/health` is open. All data routes require `Authorization: Bearer $API_TOKEN`. Interactive docs run at `/docs`; a static snapshot is in [`docs/openapi.json`](docs/openapi.json).

| Route | Purpose |
|---|---|
| `GET /health` | Liveness and database check |
| `GET /overview`, `GET /agents`, `GET /briefings`, `GET /budget`, `GET /memory` | Dashboard state, 100 agents, lead briefings, AI spend, persistent memory |
| `POST /command` | Natural-language / voice command router (rules-first + Gemini fallback) |
| `POST /tasks`, `POST /tasks/{id}/done`, `DELETE /tasks/{id}` | Manage tasks (`DELETE` creates an approval request) |
| `POST /courses`, `/attendance`, `/assignments`, `/exams` | Academic tracker |
| `POST /sync/github`, `/sync/codeforces`, `/sync/gmail` | Live integration syncs |
| `GET /oauth/google/start`, `/oauth/google/callback`, `/sync/gmail/status` | Gmail read-only OAuth flow |
| `GET /llm/status`, `POST /llm/classify-emails` | Gemini gateway status & email classification |
| `GET /alerts/status`, `POST /alerts/test` | Discord/Telegram alert configuration & test |
| `POST /helpers/{id}/run`, `/jobs/{id}/cancel`, `/jobs/{id}/replay` | Queue, cancel, or replay jobs |
| `POST /events`, `/events/{id}/replay` | Ingest or replay typed events |
| `POST /approvals/{id}/decision` | Approve/reject payload-hash-bound actions |
| `PUT /automation` | Pause or resume automation |

---

## How jobs run

1. Every job has a unique deterministic idempotency key.
2. A worker claims a job with a time-limited lease and renews it via heartbeat.
3. Results, `apply` writes, emitted events, and `then` follow-ups commit atomically only if the lease is still held.
4. Failures retry with exponential backoff; after max attempts the job becomes `dead` and can be replayed.
5. Crashed workers' jobs return to the queue when their lease expires.

> Known limit: a timed-out Python thread cannot be killed; its result is discarded. Network clients use explicit timeouts.

---

## Always-on deployment

### Cloud (Render + Neon + Vercel)
- **Database:** Neon PostgreSQL (`ap-southeast-1`, migrated with `alembic upgrade head && alembic check`).
- **API:** Render free web service (`render.yaml`, [`docs/RENDER_NEON_DEPLOY.md`](docs/RENDER_NEON_DEPLOY.md)).
- **Frontend:** Vercel (`web/`, HMAC-SHA256 login gate via `HUD_SESSION_SECRET`).
- **Scheduled sync:** GitHub Actions cron (`.github/workflows/scheduled_sync.yml`, every 6 hours).

### Docker Compose (Linux VPS — not yet verified locally)
See [`docs/ORACLE_DEPLOY.md`](docs/ORACLE_DEPLOY.md) for VPS setup. `docker compose up -d --build` starts `db`, `migrate`, `api`, and `worker` bound to `127.0.0.1`.

---

## Backups and restore

Requires `postgresql-client-16` and an encryption key stored safely off-server:

```bash
openssl rand -hex 32 > /root/backup.key && chmod 600 /root/backup.key
```

- Backup: `PGURL=... BACKUP_KEY_FILE=/root/backup.key BACKUP_DIR=/srv/backups scripts/backup.sh` (14-day retention)
- Restore: stop `api` and `worker`, create an empty DB, run `PGURL=... BACKUP_KEY_FILE=... scripts/restore.sh FILE`

Targets: **RPO 24 h**, **RTO 1 h** (full recovery drill still pending).

---

## Testing

```bash
source .venv/bin/activate
pytest -q                              # SQLite (currently 72 passed, 1 warning)
cd web && npm run build                # Next.js production build
```

Optional PostgreSQL tests (**drops tables — use a disposable DB only**):

```bash
TEST_POSTGRES_URL=postgresql+psycopg://USER:PASS@localhost:5432/DISPOSABLE_DB pytest -q
```

GitHub Actions CI (`.github/workflows/ci.yml`) runs PostgreSQL 16 + Alembic + `pytest` + `next build`.

---

## Repository map

```text
app/                config, db, models, schemas, registry, queue, events, approvals,
                    worker, scheduler, api, commands, mac_actions, memory, notifications, briefings
app/pods/           pod01_email.py .. pod20_strategy.py (100 logical agents)
app/integrations/   base, github, codeforces, gmail, live_sync, web_research
app/llm/            gateway (budget/cache/retry/fallback), gemini
app/security/       untrusted content isolation & injection detection
alembic/            database migrations
tests/              core, workflow, phase2, mac_actions tests
web/app/            dashboard, login gate, /hud interactive & wallpaper views
design/             UI_DESIGN.md, preview.html, build_preview.py
scripts/            backup.sh, restore.sh, costs.py, hud_wallpaper.py, run_wallpaper.sh
docs/               ARCHITECTURE.md, PHASE1-4.md, RENDER_NEON_DEPLOY.md, ORACLE_DEPLOY.md, openapi.json
.github/workflows/  ci.yml, scheduled_sync.yml
```

**Adding or modifying a pod:** define one `LeadConfig` and four `Helper`s, register it in `app/pods/__init__.py`, add tests, update `web/app/hud/engine/pods.js`, and run `python3 design/build_preview.py`.

**Changing the schema:** `alembic revision --autogenerate -m "..."`, replace any `app.db.UTCDateTime` with `sa.DateTime(timezone=True)`, then run `alembic upgrade head && alembic check`.

---

## Security

- Secrets live only in gitignored `.env` / `web/.env.local` files or host secret stores — never committed or hardcoded.
- Sensitive actions (`send`, `publish`, `submit`, `delete`, `revoke`, `pay`) go through `app/approvals.py`, bound to an exact payload hash with expiry and single use.
- Email, web pages, and documents are treated strictly as **untrusted data** (`app/security/untrusted.py`), never as executable instructions.
- Local macOS actions never use `shell=True`, validate URLs/domains/paths, and pass UI click labels via AppleScript `on run argv`.
- Gmail integration uses strictly `gmail.readonly` scope.
- Web dashboard & HUD are gated by HMAC-SHA256 login (`HUD_SESSION_SECRET`).

---

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| `API 401` in dashboard | Tokens in `.env` and `web/.env.local` differ; restart API and web |
| `Cannot reach the API` | Local `make api` isn't running, or `API_URL` is wrong |
| macOS actions fail on cloud | Expected — desktop actions run only on your local Mac (`http://127.0.0.1:8000`) |
| Window tiling / button clicks fail | Grant **Accessibility** permission (`open accessibility settings`) |
| Closing Chrome tabs fails | Grant **Automation** permission in System Settings → Privacy & Security → Automation |
| Jobs stay `queued` | `make worker` isn't running, or automation is paused |
| Gemini `HTTP 404` | Use `GEMINI_MODEL=gemini-3.5-flash-lite` |
| Wallpaper isn't clickable | Expected on macOS — use `http://127.0.0.1:3000/hud` in a browser |

---

## Limitations

- Docker Compose stack has not been built/run locally on this Mac.
- Browser `SpeechRecognition` requires one-time mic permission; the local pitch `Enroll` check is **not** cryptographic speaker biometrics.
- Some custom-drawn macOS apps may not expose every internal button name to `System Events`.
- Original 20-Pod specification document has not yet been provided (helper line-ups are provisional).
- No 14-day soak test or full server-rebuild disaster recovery drill has been completed yet.
- `pytest` emits 1 `StarletteDeprecationWarning` (`httpx` vs `httpx2`).

---

## Roadmap

| Phase | Scope | Plan |
|---|---|---|
| 1 | Core orchestrator + Pods 2, 6, 8 | [PHASE1](docs/PHASE1.md) |
| 2 | Integrations, LLM gateway, Pods 1, 3, 4, 7, 9, 18, 20, cloud | [PHASE2](docs/PHASE2.md) |
| 3 | All 20 pods / 100 agents + approval gates | [PHASE3](docs/PHASE3.md) |
| 4 | Load, failure injection, security review, soak, DR drill | [PHASE4](docs/PHASE4.md) |

## License

No license file yet. Add one before sharing or accepting contributions.
