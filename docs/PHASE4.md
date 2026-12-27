# Phase 4: reliability and optimisation

Status: **plan only.** Requires Phase 3. No new pods. Targets below are proposals to confirm.

| Area | Test | Pass when |
|---|---|---|
| Load | 10x normal job volume for 1 h | no lost or duplicated effects; p95 queue wait under 60 s |
| Failure | kill worker, API, database; cut network; provider 429 and 500 | all jobs finish or dead-letter; recovery needs no data repair |
| Memory | profile 24 h on the Mac and the server | no steady growth |
| Quotas | exhaust each API limit in a test double | backoff and circuit breaker open; critical jobs continue |
| Security | dependency audit, secret scan, prompt-injection suite, access review | no unresolved high findings |
| Recovery | rebuild a new server from backups | RPO 24 h and RTO 1 h met |
| Cost | compare a month of `llm_usage` and bills with the estimate | within the agreed limit |
| Soak | 14 days unattended | no manual intervention; every alert explained |

## Work items
1. OpenTelemetry traces and LLM tracing; outbound alerts for dead jobs, disk, backup age and budget.
2. Purge or archive events, audit logs and dead jobs.
3. Hung-helper handling: run network or heavy helpers in killable subprocesses.
4. Tune `WORKER_CONCURRENCY` from measurements.
5. Write runbooks: restore, rotate keys, replay, roll back.

## Exit
Call it production-ready only when every row above has a recorded result.
