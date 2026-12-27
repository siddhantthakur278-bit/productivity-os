# Phase 1: plan and results

Status: **built.** 15 agents. Code is in the Phase 1 zip.

Status: **built.** 15 agents. Code is in the Phase 1 zip.

## Plan, in build order
1. Schema, migration, registry. 2. Queue, worker, scheduler. 3. Event bus, approvals.
4. One vertical workflow: exam -> event -> revision tasks -> schedule. 5. Pods 6, 2, 8.
6. API, dashboard. 7. Tests, backup, deployment files.

## Acceptance

| Criterion | Evidence |
|---|---|
| 15 logical agents registered | `python -m app init`: 3 leads + 12 helpers |
| Deterministic jobs run correctly | unit and workflow tests; live run |
| A failing agent does not crash the orchestrator | retry and dead-letter test |
| Jobs survive restarts | lease recovery test; live `kill -9` of the worker, all jobs finished |
| Resource usage monitored | memory and disk in `/overview` and the dashboard |

## Tests run
`pytest` with `TEST_POSTGRES_URL`: 37 passed (SQLite and PostgreSQL 16 where a database is involved).
Also: `alembic upgrade`, `downgrade`, `check`; `next build`; browser run of approve, pause/resume,
add task; backup and restore with matching row counts; `docker compose config`.

## Not verified
- Nothing has run on macOS or ARM64. Tests ran on Linux.
- The Docker image and Compose stack were never built or started (no Docker daemon available).
- The CI workflow has never run.
- No load, soak or security testing. Concurrency defaults are not benchmarked.

## Known limitations
- Planner availability is fixed in `pod02_tasks.py` (09-12, 16-19, 20-22).
- No edit endpoints for courses, exams or attendance; marking an assignment submitted is API only.
- Events, audit logs and dead jobs are never purged.
- Lead agents are configuration only; they do not yet write briefings.
- The dashboard's due-date input assumes IST (`TZ_OFFSET`).

## Needed from you before Phase 2
1. The original 20-Pod specification.
2. Which email provider and which cloud host.
3. A monthly spending limit.

## Next
See PHASE2.md.

## Pods

### Pod 2: Task, Schedule and Progress (tier 2, Phase 1, built)
Lead `pod2.lead`, voice `voice-pod2`, briefing: daily.  
Integrations: internal; calendar in Phase 2. Tables: user_tasks, schedule_blocks.  
Emits: DEADLINE_APPROACHING. Consumes: EXAM_CRUNCH_MODE, ATTENDANCE_LOW. Approval: delete data.

| Helper | Compute | Trigger | Does |
|---|---|---|---|
| `pod2.deadlines` | code | 30 min | deadlines within 48 h |
| `pod2.planner` | code | hourly, event | fit work into free time |
| `pod2.progress` | code | 6 h | open, overdue, done |
| `pod2.conflicts` | code | 2 h | work that cannot fit |

### Pod 6: Supervisor, Ideation and Analytics (tier 1, Phase 1, built)
Lead `pod6.lead`, voice `voice-pod6`, briefing: daily.  
Integrations: internal. Tables: jobs, execution_logs, user_tasks.  
Emits: -. Consumes: DEADLINE_APPROACHING. Approval: -.

| Helper | Compute | Trigger | Does |
|---|---|---|---|
| `pod6.health` | code | 15 min | queue health |
| `pod6.analytics` | code | 6 h | success rate, failing agents |
| `pod6.triage` | code | hourly, event | dead jobs for review |
| `pod6.ideas` | code | daily | rank project ideas |

### Pod 8: Academic Assistant (tier 2, Phase 1, built)
Lead `pod8.lead`, voice `voice-pod8`, briefing: daily.  
Integrations: manual entry. Tables: courses, attendance, assignments, exams.  
Emits: ATTENDANCE_LOW, EXAM_CRUNCH_MODE. Consumes: EXAM_CRUNCH_MODE. Approval: -.

| Helper | Compute | Trigger | Does |
|---|---|---|---|
| `pod8.attendance` | code | 6 h | percentage, classes needed or spare |
| `pod8.assignments` | code | 30 min | mirror into tasks |
| `pod8.exam_crunch` | code | hourly | exams within 7 days |
| `pod8.study_plan` | code | event | spaced revision sessions |
