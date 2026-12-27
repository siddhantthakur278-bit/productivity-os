# Phase 2: 10 pods, 50 agents

Status: **plan only, no code yet.** Adds pods 1, 3, 4, 7, 9, 18, 20. Design: ARCHITECTURE.md.

## Before starting
- The original 20-Pod specification.
- Email provider, cloud host, monthly spending limit, and an LLM provider key.
- GitHub read-only token and Codeforces handle.

## Build order
Each step ends with tests passing and the app runnable.

1. **Foundations.** `app/integrations/` (one client per service, with timeouts, rate limit, cursor,
   backoff); `app/llm/` gateway; tables `llm_usage`, `sync_cursors`; daily and monthly budgets with
   80% and 90% behaviour.
2. **Lead briefings** for pods 2, 6, 8, as text in the dashboard.
3. **Cloud deployment** of what exists: build the images, run Compose on a server, scheduled
   off-site encrypted backups, TLS or SSH-only access, dashboard login.
4. **Pods 3 and 4** (read-only sources, lowest risk). Codeforces: at most one request per 2 s.
5. **Pods 9 and 18.** Flashcards and reading queue.
6. **Untrusted-content isolation**, with adversarial test inputs. Gate for step 7.
7. **Pod 1.** Read-only Gmail. Sending is a separate, later scope behind approval. An external Google
   OAuth app left in "Testing" gets refresh tokens that expire after 7 days, so settle publishing
   status and verification first.
8. **Pod 7.** Browser voice: agenda, cached speech, one speaker, stop-to-interrupt, resume after
   reload, transcript retention.
9. **Pod 20.** Weekly review and OKRs, once other pods supply data.

## Acceptance
- [ ] 50 agents registered.
- [ ] Email to INTERVIEW_DETECTED to task works end to end with recorded test fixtures and once live.
- [ ] A failed provider leaves jobs queued and the rest of the system working.
- [ ] Voice session survives a page reload.
- [ ] Server keeps running with the Mac off for 72 hours.
- [ ] Every model call appears in `llm_usage`; budget thresholds are tested.
- [ ] No action with an outside effect runs without approval.

## Main risks
Google OAuth verification for Gmail; speech quality and cost; model output errors in classification
(keep a "not sure" result and show the source).

## Pods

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
