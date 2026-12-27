# Productivity OS: architecture

Status: full target design. Only Phase 1 (pods 2, 6, 8) is built; everything else is a plan.

## 1. Shape

```mermaid
flowchart TD
  UI[Next.js dashboard] -->|bearer token, server side| API[FastAPI]
  API --> DB[(PostgreSQL / SQLite:\njobs, events, approvals, domain data)]
  S[Scheduler] -->|idempotent jobs| DB
  W[Bounded worker pool] <-->|claim, lease, commit| DB
  W --> H[Helpers: load, run, apply, emit]
  H -->|events| DB
  H -.planned.-> G[LLM gateway / local model]
  API -.planned.-> V[Voice gateway]
```

Two long-running processes (API, worker + scheduler) and one database. An agent is a row of
configuration plus, for helpers, a function. No agent has its own process, and there is no Redis,
LangGraph or vector database: the database already gives durable queueing, and the only workflow
edges so far fit in one field (`Helper.then`).

## 2. Agents

- **Lead** (`LeadConfig`): identity, pod, responsibilities, prompt, tools, permissions, voice id,
  cadence, model routing, token budget, timeout, retries. Prompt, tools, permissions, routing and
  budget are stored but **not enforced yet**, because no model is called.
- **Helper** (`Helper`): typed Pydantic input and output, `load` (read), `run` (pure), optional
  `apply` (write) and `emit` (events), schedule, event subscriptions, follow-ups, priority, timeout.

## 3. Execution guarantees

1. A job has a unique idempotency key.
2. A worker claims it with a lease (`FOR UPDATE SKIP LOCKED` on PostgreSQL) and heartbeats.
3. Result, writes, events and follow-up jobs commit in **one transaction**, only if the worker still
   holds the lease. A late, cancelled or timed-out result is discarded.
4. Failures retry after 2^attempt seconds (max 300), then the job is `dead` and can be replayed.
5. A dead worker's lease expires and the job is requeued.

Limit: Python threads cannot be killed. A timed-out helper's result is ignored, but a truly hung one
occupies a pool slot until the worker restarts. Helpers that do network I/O in Phase 2 need their own
client timeouts.

## 4. Events

```json
{"event_id": "uuid", "event_type": "EXAM_CRUNCH_MODE", "source_pod": 8, "target_pods": [2, 8],
 "timestamp": "2026-12-23T12:00:00Z", "idempotency_key": "<sha256>", "payload": {}, "priority": "high"}
```

All ten original event types are defined. Persisting an event and queuing its subscribers is one
transaction. Invalid external envelopes are kept in `dead_events`; events can be replayed.

| Event raised in Phase 1 | By | Consumed by |
|---|---|---|
| EXAM_CRUNCH_MODE | pod8.exam_crunch | pod8.study_plan (then planner), pod2.planner |
| ATTENDANCE_LOW | pod8.attendance | pod2.planner |
| DEADLINE_APPROACHING | pod2.deadlines | pod6.triage |

## 5. Data

Schema: `app/models.py`, migration `alembic/versions/0001_initial_schema.py`.
In use: pods, agents, jobs, execution_logs, events, dead_events, preferences, user_tasks,
schedule_blocks, courses, attendance, assignments, exams, approvals, audit_logs.
Defined for later: email_items, opportunities, applications, cp_submissions, repo_health,
knowledge_items, flashcards, ledger_entries, security_alerts, weekly_okrs, voice_briefings.
These are first drafts and will change when their pods are designed. pgvector: *planned*.

## 6. The 20 pods

| Tier | Pods | State |
|---|---|---|
| 1 | **6 Supervisor**, 7 Meet host, 20 Weekly strategist | 6 built |
| 2 | 1 Email, **2 Tasks**, **8 Academic**, 9 Knowledge, 18 Reading | 2, 8 built |
| 3 | 3 GitHub, 4 Competitive programming, 14 Repo guardian, 15 News radar, 16 Hackathon | planned |
| 4 | 5 Opportunities, 12 Networking, 13 Resume and interview | planned |
| 5 | 10 Finance, 11 Health, 17 Security, 19 Quota monitor | planned |

**The original 20-Pod specification was not supplied.** The 12 helpers built are proposals.

## 7. Compute routing

Phase 1 is 100% deterministic. *Planned:* one LLM gateway with per-provider adapters, structured
output, request hashing for deduplication, a usage table, daily and monthly limits (80%: defer
low-priority work; 90%: critical only), and an optional single small local model that is unloaded
when idle or under memory pressure. Critical security and recovery jobs are never throttled.

## 8. Scheduling

One tick every 15 s turns due schedules into jobs keyed by time slot. During the sleep window only
priority-0 jobs are scheduled. Pause stops scheduling and all non-critical claiming. Crash recovery
keeps running while paused. Event-driven jobs are not held back by the sleep window.
*Planned:* availability settings, briefing tiers (daily, 3x weekly, weekly, event-only).

## 9. Voice (planned)

Google is retiring the Meet Media API on **15 January 2027**
([release notes](https://developers.google.com/workspace/meet/release-notes)), and it was a
receive-only developer preview. So:

1. First: browser voice briefing in the dashboard (one speaker, cached audio per text hash, barge-in
   by stopping playback).
2. Optional, later: a meeting-bot provider such as Recall.ai. Verify its audio *output* support,
   terms and participant consent before building.

## 10. Security

Built: bearer token (constant-time check), loopback-only ports, token never sent to the browser,
typed input validation, approval gate bound to a payload hash, single decision, expiry, audit log,
encrypted backup script. Only `delete_data` (tasks) has an executor; approving any other sensitive
action records "no integration configured" and does nothing.

Not built: TLS or public exposure (use an SSH tunnel), dashboard login (anyone who can reach port
3000 can act), OAuth and token encryption, per-agent permission enforcement, and prompt-injection
isolation. The last two are prerequisites for email or web ingestion. Plan: untrusted text goes only
to a model call with no tools, its output is schema-validated, and any action goes through approval.

## 11. Reliability and recovery

| Target | Value | Status |
|---|---|---|
| RPO | 24 h (nightly backup) | script tested; schedule it yourself; copy off the server |
| RTO | 1 h (new server, restore) | restore tested on a tiny database only; full drill *not done* |

## 12. Memory

Measured on a Linux test machine with a few rows, not on a Mac: API plus worker about 160 MB,
PostgreSQL about 165 MB, `next start` about 95 MB. Under `next dev` expect considerably more.
This says nothing about later local models. Above `MEMORY_HIGH_PERCENT` the worker drops to one job.

## 13. Monitoring

Built: JSON logs, execution log, `/health`, `/overview` (memory, disk, job counts, dead jobs),
Pod 6 health and analytics. *Planned:* OpenTelemetry, LLM tracing, outbound alerts. Today nothing
notifies you; you have to look.

## 14. Cost estimate

Phase 1 calls no paid API, so its only cost is a server. Later phases, from `scripts/costs.py`:

| Scenario | LLM | Embeddings | TTS | STT | Hosting | Meeting bot | Total USD/month |
|---|---|---|---|---|---|---|---|
| A development | 1.36 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | **1.37** |
| B personal | 13.65 | 0.02 | 2.02 | 0.90 | 7.66 | 0.00 | **24.25** |
| C expanded | 68.25 | 0.10 | 4.05 | 2.70 | 15.32 | 0.00 | **90.42** |
| B + meeting bot | 13.65 | 0.02 | 2.02 | 0.90 | 7.66 | 9.75 | **34.00** |

Assumptions (edit them in the script): Haiku calls 3k tokens in / 500 out; Sonnet calls 10k / 2k;
30 days; no caching or batch discounts. Database is self-hosted on the server. Monitoring, off-site
backup storage, managed database, failover and VAT are **not priced**. Expanded production's database
redundancy would add materially to C. The cheapest Hetzner sizes were often out of stock in late
2026, so check availability.

Sources: [Claude pricing](https://platform.claude.com/docs/en/about-claude/pricing),
[embeddings](https://developers.openai.com/api/docs/models/text-embedding-3-small),
[OpenAI pricing](https://developers.openai.com/api/docs/pricing),
[Hetzner prices (third-party tracker)](https://trackvps.com/hetzner-cloud-pricing),
[Recall.ai pricing](https://www.recall.ai/pricing).

## 15. Layout

```
app/            config, db, models, schemas, registry, queue, events, worker, scheduler,
                approvals, api, __main__
app/pods/       one file per pod
alembic/        migrations
web/            dashboard
tests/          unit and workflow tests
scripts/        backup, restore, costs
docs/           this file, PHASE1.md, openapi.json
```

## 16. Full agent catalogue

20 leads + 80 helpers = 100 logical agents. 66 of 80 helpers (82%) need no model.
"Code" helpers may still call an external API.

**Provisional:** the original 20-Pod specification was not supplied. Pod names and tiers come from the
master prompt. Helpers, cadences, integrations and event wiring are proposals to check against it.

### Pod 1: Email Intelligence (tier 2, Phase 2, planned)
Lead `pod1.lead`, voice `voice-pod1`, briefing: daily.  
Integrations: Gmail API (read-only first). Tables: email_items, sync_cursors.  
Emits: INTERVIEW_DETECTED, DEADLINE_APPROACHING. Consumes: -. Approval: send email.

| Helper | Compute | Trigger | Does |
|---|---|---|---|
| `pod1.sync` | code | 15 min | incremental fetch by history cursor |
| `pod1.dedupe` | code | after sync | content hash and thread grouping |
| `pod1.classify` | model | after dedupe | rules first, model only when ambiguous |
| `pod1.draft` | model | on request | reply draft, never sends |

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

### Pod 3: GitHub and Tech Discovery (tier 3, Phase 2, planned)
Lead `pod3.lead`, voice `voice-pod3`, briefing: 3x weekly.  
Integrations: GitHub REST API (read-only token). Tables: repositories, repo_activity.  
Emits: -. Consumes: SPRINT_LOCK. Approval: -.

| Helper | Compute | Trigger | Does |
|---|---|---|---|
| `pod3.activity` | code | 6 h | commits, PRs, issues since cursor |
| `pod3.stale` | code | daily | stale PRs and issues |
| `pod3.discover` | code | daily | repositories by chosen topics |
| `pod3.digest` | model | 3x weekly | short summary of changes |

### Pod 4: Competitive Programming Coach (tier 3, Phase 2, planned)
Lead `pod4.lead`, voice `voice-pod4`, briefing: 3x weekly.  
Integrations: Codeforces API. Tables: cp_submissions, cp_ratings.  
Emits: -. Consumes: EXAM_CRUNCH_MODE, SPRINT_LOCK. Approval: -.

| Helper | Compute | Trigger | Does |
|---|---|---|---|
| `pod4.sync` | code | 6 h | submissions and rating |
| `pod4.weakness` | code | daily | solve rate by tag and rating |
| `pod4.recommend` | code | daily | unsolved problems in target band |
| `pod4.contests` | code | daily | upcoming contests as tasks |

### Pod 5: Opportunities and Applications (tier 4, Phase 3, planned)
Lead `pod5.lead`, voice `voice-pod5`, briefing: weekly.  
Integrations: feeds and official APIs only. Tables: opportunities, applications.  
Emits: DEADLINE_APPROACHING. Consumes: INTERVIEW_DETECTED. Approval: submit application.

| Helper | Compute | Trigger | Does |
|---|---|---|---|
| `pod5.collect` | code | daily | fetch and dedupe listings |
| `pod5.match` | code | daily | filter on skills and eligibility |
| `pod5.track` | code | daily | application status and dates |
| `pod5.draft` | model | on request | application text for approval |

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

### Pod 7: Session and Voice Orchestrator (tier 1, Phase 2, planned)
Lead `pod7.lead`, voice `voice-pod7`, briefing: 2-3 sessions daily.  
Integrations: browser audio; TTS and STT providers. Tables: voice_briefings, voice_sessions.  
Emits: -. Consumes: all high-priority events. Approval: modify external invite.

| Helper | Compute | Trigger | Does |
|---|---|---|---|
| `pod7.agenda` | code | per session | speaking order and time limits |
| `pod7.render` | model | per session | speech from text, cached by hash |
| `pod7.session` | code | live | turn-taking, barge-in, recovery |
| `pod7.transcript` | model | after session | transcribe, apply retention |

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

### Pod 9: Knowledge and Spaced Repetition (tier 2, Phase 2, planned)
Lead `pod9.lead`, voice `voice-pod9`, briefing: daily.  
Integrations: uploads and notes. Tables: knowledge_items, flashcards, reviews.  
Emits: -. Consumes: EXAM_CRUNCH_MODE. Approval: delete data.

| Helper | Compute | Trigger | Does |
|---|---|---|---|
| `pod9.ingest` | code | on add | extract text, hash, dedupe |
| `pod9.cards` | model | on add | draft flashcards for review |
| `pod9.schedule` | code | daily | SM-2 style next review date |
| `pod9.search` | code | on request | full-text search; vectors later |

### Pod 10: Personal Finance and Expense Tracker (tier 5, Phase 3, planned)
Lead `pod10.lead`, voice `voice-pod10`, briefing: weekly.  
Integrations: CSV import; no payment access. Tables: ledger_entries, budgets.  
Emits: -. Consumes: -. Approval: financial transaction (no executor).

| Helper | Compute | Trigger | Does |
|---|---|---|---|
| `pod10.import` | code | on upload | parse and dedupe statements |
| `pod10.categorise` | code | after import | rules, user corrections |
| `pod10.budget` | code | daily | spend against limits |
| `pod10.subscriptions` | code | weekly | recurring charges |

### Pod 11: Focus, Health and Burnout Guard (tier 5, Phase 3, planned)
Lead `pod11.lead`, voice `voice-pod11`, briefing: event only.  
Integrations: self-reported check-ins. Tables: checkins, focus_sessions.  
Emits: BURNOUT_RISK. Consumes: EXAM_CRUNCH_MODE, SPRINT_LOCK. Approval: -.

| Helper | Compute | Trigger | Does |
|---|---|---|---|
| `pod11.checkin` | code | daily | sleep, energy, stress entry |
| `pod11.focus` | code | on request | focus timer and log |
| `pod11.load` | code | daily | workload against stated limits |
| `pod11.recovery` | code | event | propose rest blocks |

### Pod 12: Networking and Personal Brand (tier 4, Phase 3, planned)
Lead `pod12.lead`, voice `voice-pod12`, briefing: weekly.  
Integrations: LinkedIn posting (verify access). Tables: contacts, post_drafts.  
Emits: -. Consumes: HACKATHON_ACTIVE. Approval: publish post.

| Helper | Compute | Trigger | Does |
|---|---|---|---|
| `pod12.contacts` | code | weekly | follow-up reminders |
| `pod12.ideas` | code | weekly | post topics from real activity |
| `pod12.draft` | model | on request | post draft |
| `pod12.publish` | code | on approval | publish the approved text only |

### Pod 13: Resume, Portfolio and Interview Prep (tier 4, Phase 3, planned)
Lead `pod13.lead`, voice `voice-pod13`, briefing: event only; weekly while interviewing.  
Integrations: GitHub data from pod 3. Tables: resume_versions, interviews.  
Emits: -. Consumes: INTERVIEW_DETECTED. Approval: send email.

| Helper | Compute | Trigger | Does |
|---|---|---|---|
| `pod13.resume` | model | on request | tailor from verified facts only |
| `pod13.portfolio` | code | weekly | projects missing from portfolio |
| `pod13.prep` | model | event | preparation plan and questions |
| `pod13.evaluate` | model | on request | feedback on mock answers |

### Pod 14: Code Quality, DevOps and Repo Guardian (tier 3, Phase 3, planned)
Lead `pod14.lead`, voice `voice-pod14`, briefing: 3x weekly.  
Integrations: GitHub Actions, webhooks. Tables: repo_health.  
Emits: BUILD_FAILED, SECRET_LEAKED. Consumes: -. Approval: -.

| Helper | Compute | Trigger | Does |
|---|---|---|---|
| `pod14.ci` | code | webhook | failed builds |
| `pod14.secrets` | code | webhook | pattern and entropy scan |
| `pod14.dependencies` | code | daily | known vulnerable packages |
| `pod14.quality` | code | weekly | lint and complexity report |

### Pod 15: Research, AI and Tech News Radar (tier 3, Phase 3, planned)
Lead `pod15.lead`, voice `voice-pod15`, briefing: 3x weekly.  
Integrations: arXiv, feeds. Tables: news_items.  
Emits: -. Consumes: EXAM_CRUNCH_MODE, QUOTA_CRITICAL. Approval: -.

| Helper | Compute | Trigger | Does |
|---|---|---|---|
| `pod15.collect` | code | 6 h | fetch sources |
| `pod15.dedupe` | code | after collect | cluster repeats |
| `pod15.relevance` | code | daily | keyword scoring |
| `pod15.synthesise` | model | 3x weekly | brief with source links |

### Pod 16: Hackathon and Sprint Coordinator (tier 3, Phase 3, planned)
Lead `pod16.lead`, voice `voice-pod16`, briefing: event only.  
Integrations: manual entry, listing feeds. Tables: hackathons, sprints.  
Emits: HACKATHON_ACTIVE, SPRINT_LOCK. Consumes: BUILD_FAILED. Approval: -.

| Helper | Compute | Trigger | Does |
|---|---|---|---|
| `pod16.discover` | code | daily | upcoming hackathons |
| `pod16.register` | code | daily | registration deadlines |
| `pod16.sprint` | code | event | time-boxed plan |
| `pod16.submission` | code | hourly while active | checklist and deadline |

### Pod 17: Security, Privacy and Digital Hygiene (tier 5, Phase 3, planned)
Lead `pod17.lead`, voice `voice-pod17`, briefing: event only; weekly summary.  
Integrations: token inventory. Tables: security_alerts, credential_inventory.  
Emits: SECRET_LEAKED. Consumes: SECRET_LEAKED. Approval: revoke token, delete data.

| Helper | Compute | Trigger | Does |
|---|---|---|---|
| `pod17.alerts` | code | event | raise and track alerts |
| `pod17.tokens` | code | daily | scopes, age, expiry |
| `pod17.retention` | code | daily | purge under policy |
| `pod17.response` | code | event | rotation steps; revocation needs approval |

### Pod 18: Reading and Deep-Learning Curator (tier 2, Phase 2, planned)
Lead `pod18.lead`, voice `voice-pod18`, briefing: 3x weekly.  
Integrations: RSS or Atom feeds, saved links. Tables: reading_items.  
Emits: -. Consumes: EXAM_CRUNCH_MODE, BURNOUT_RISK, QUOTA_CRITICAL. Approval: -.

| Helper | Compute | Trigger | Does |
|---|---|---|---|
| `pod18.collect` | code | 6 h | fetch chosen feeds |
| `pod18.rank` | code | daily | score by interests and length |
| `pod18.summarise` | model | on selection | summary of untrusted text |
| `pod18.queue` | code | daily | fit reading into free time |

### Pod 19: Cloud, Quota and Environment Monitor (tier 5, Phase 3, planned)
Lead `pod19.lead`, voice `voice-pod19`, briefing: event only.  
Integrations: provider usage data, host metrics. Tables: llm_usage, quota_snapshots.  
Emits: QUOTA_CRITICAL. Consumes: -. Approval: -.

| Helper | Compute | Trigger | Does |
|---|---|---|---|
| `pod19.quota` | code | hourly | API limits remaining |
| `pod19.spend` | code | hourly | cost against budgets |
| `pod19.host` | code | 5 min | disk, memory, service health |
| `pod19.backup` | code | daily | backup age and restore checks |

### Pod 20: Weekly Strategist and OKR Alignment (tier 1, Phase 2, planned)
Lead `pod20.lead`, voice `voice-pod20`, briefing: weekly.  
Integrations: internal. Tables: weekly_okrs.  
Emits: -. Consumes: DEADLINE_APPROACHING, HACKATHON_ACTIVE. Approval: -.

| Helper | Compute | Trigger | Does |
|---|---|---|---|
| `pod20.rollup` | code | weekly | week's facts from all pods |
| `pod20.okr_progress` | code | daily | progress from linked tasks |
| `pod20.alignment` | code | weekly | time spent against objectives |
| `pod20.plan` | model | weekly | draft next week's priorities |

## 17. Event wiring (full system)

| Event | Emitted by pods | Consumed by pods |
|---|---|---|
| ATTENDANCE_LOW | 8 | 2; pod 7 if high priority |
| BUILD_FAILED | 14 | 16; pod 7 if high priority |
| BURNOUT_RISK | 11 | 18; pod 7 if high priority |
| DEADLINE_APPROACHING | 1, 2, 5 | 6, 20; pod 7 if high priority |
| EXAM_CRUNCH_MODE | 8 | 2, 4, 8, 9, 11, 15, 18; pod 7 if high priority |
| HACKATHON_ACTIVE | 16 | 12, 20; pod 7 if high priority |
| INTERVIEW_DETECTED | 1 | 5, 13; pod 7 if high priority |
| QUOTA_CRITICAL | 19 | 15, 18; pod 7 if high priority |
| SECRET_LEAKED | 14, 17 | 17; pod 7 if high priority |
| SPRINT_LOCK | 16 | 3, 4, 11; pod 7 if high priority |

## 18. LLM gateway (Phase 2)

One interface: `complete(task, schema, input, max_tokens) -> validated object`. Order of checks:
budget, cache by request hash, provider call with timeout, schema validation, one repair retry,
fallback provider, usage row. Small model for classification, larger model for synthesis. If all
providers fail the job stays queued and the dashboard shows degraded service. Keys come from the
environment or a secret store and are never logged.

## 19. Untrusted content

Email, web pages, feeds and documents are data. The model call that reads them gets no tools and no
secrets, its output must match a schema, and it cannot choose recipients, URLs or actions on its own.
Anything with an outside effect becomes an approval showing the exact payload.

## 20. Briefings

At most three sessions a day: morning (schedule, deadlines), optional midday (only new high-priority
items), evening (progress). Each pod appears on its own cadence and only if it has something new.
Quiet hours and pause apply. Critical security alerts are shown regardless.

## 21. Phases

| Phase | Scope | Agents after | Plan |
|---|---|---|---|
| 1 | Core + pods 2, 6, 8 (built) | 15 | PHASE1.md |
| 2 | Pods 1, 3, 4, 7, 9, 18, 20; gateway, voice, cloud | 50 | PHASE2.md |
| 3 | Pods 5, 10-17, 19 | 100 | PHASE3.md |
| 4 | Reliability, security, cost | 100 | PHASE4.md |
