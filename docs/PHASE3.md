# Phase 3: 20 pods, 100 agents

Status: **plan only, no code yet.** Adds pods 5 and 10-17, 19. Requires Phase 2 acceptance.

## Build order
1. **Pod 19** quota, spend, host and backup monitoring, so later pods are watched.
2. **Pods 17 and 14.** Alerts, secret scan, CI failures. Webhooks verify signatures and reject replays.
3. **Pods 16 and 11.** Sprint lock and burnout signals feed the planner.
4. **Pods 5 and 13.** Applications and interview preparation. No scraping against a site's terms.
5. **Pods 12 and 15.** Networking drafts and news radar. Confirm LinkedIn posting access first.
6. **Pod 10.** CSV import only; no bank or payment credentials.

## Schema work
One migration per step: budgets, checkins, focus_sessions, contacts, post_drafts, resume_versions,
interviews, news_items, hackathons, sprints, credential_inventory, quota_snapshots, reading and
repository tables not yet added. Revise the draft tables from Phase 1 as each pod is designed.

## Acceptance
- [ ] 20 leads and 80 helpers registered.
- [ ] Every event in ARCHITECTURE.md section 17 has an end-to-end test.
- [ ] Every sensitive action is blocked without approval (one test per action).
- [ ] Planner respects exams, sprint lock, sleep and recovery blocks, with a test for each conflict.
- [ ] Restore from backup verified on the production schema.
- [ ] Memory and disk stay inside limits with all schedules active.

## Pods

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
