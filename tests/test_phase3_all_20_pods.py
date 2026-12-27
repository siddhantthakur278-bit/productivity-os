from app import models as m
from app.pods import build_registry
from app.pods.pod05_opportunities import DraftIn as OppDraftIn, MatchIn, run_draft as opp_draft, run_match
from app.pods.pod10_finance import BudgetIn, CategoriseIn, ImportIn, SubsIn, run_budget, run_categorise, run_import, run_subscriptions
from app.pods.pod11_health import CheckinIn, emit_checkin, run_checkin
from app.pods.pod12_networking import PublishIn, run_publish
from app.pods.pod13_career import EvaluateIn, PortfolioIn, run_evaluate, run_portfolio
from app.pods.pod14_devops import CIIn, SecretsIn, emit_ci, emit_secrets, run_ci, run_secrets
from app.pods.pod15_news import CollectIn as NewsCollectIn, DedupeIn as NewsDedupeIn, run_collect as news_collect, run_dedupe as news_dedupe
from app.pods.pod16_hackathon import SprintIn, emit_sprint, run_sprint
from app.pods.pod17_security import AlertsIn, TokensIn, apply_alerts, run_alerts, run_tokens
from app.pods.pod19_monitor import BackupIn, QuotaIn, emit_quota, run_backup, run_quota
from app.schemas import EventType


def test_all_20_pods_100_agents_registered(db):
    reg = build_registry()
    assert set(reg.leads) == set(range(1, 21))
    assert len(reg.leads) == 20
    assert len(reg.helpers) == 80
    assert reg.agent_count == 100
    with db.session() as s:
        reg.sync(s)
        assert s.query(m.Pod).count() == 20
        assert s.query(m.Agent).count() == 100


def test_phase3a_events_and_security(db):
    q = run_quota(QuotaIn(quotas=[{"provider": "anthropic", "used_percent": 94}]))
    assert emit_quota(q)[0].event_type == EventType.QUOTA_CRITICAL
    assert run_backup(BackupIn(last_backup_age_hours=30, max_age_hours=24)).ok is False

    ci = run_ci(CIIn(repo="me/app", commit_sha="abc123", conclusion="failure"))
    assert emit_ci(ci)[0].event_type == EventType.BUILD_FAILED

    sec = run_secrets(SecretsIn(repo="me/app", ref="main", diff_text="key=github_pat_1234567890123456789012345"))
    assert "github_pat" in sec.findings
    assert "1234567890" not in str(emit_secrets(sec)[0].payload)  # never echoes secret value

    alerts = run_alerts(AlertsIn(alerts=[{"severity": "high", "detail": {"kind": "github_pat"}}]))
    with db.session() as s:
        apply_alerts(s, alerts, None)
        apply_alerts(s, alerts, None)
        assert s.query(m.SecurityAlert).count() == 1

    tok = run_tokens(TokensIn(tokens=[{"name": "old", "age_days": 120, "max_age_days": 90, "scopes": ["admin"]}]))
    assert tok.rotation_due == ["old"] and tok.overbroad == ["old"]

    sp = run_sprint(SprintIn(name="Hack2026", hours_remaining=6, lock_threshold_hours=12))
    assert {e.event_type for e in emit_sprint(sp)} == {EventType.HACKATHON_ACTIVE, EventType.SPRINT_LOCK}

    chk = run_checkin(CheckinIn(sleep_hours=4.5, energy=2, stress=5))
    assert chk.burnout_risk is True and emit_checkin(chk)[0].event_type == EventType.BURNOUT_RISK


def test_phase3b_opportunities_finance_brand_career_news():
    matched = run_match(MatchIn(skills=["python"], listings=[{"title": "SWE", "skills": ["python", "sql"]}]))
    assert matched.matched[0]["score"] == 0.5
    assert opp_draft(OppDraftIn(role="SWE", company="Acme")).requires_approval is True

    imp = run_import(ImportIn(csv_text="date,description,amount,currency\n2026-12-01,Uber ride,250,INR\n2026-12-01,Uber ride,250,INR\n2026-12-02,Netflix,499,INR\n2026-12-15,Netflix,499,INR\n"))
    assert len(imp.entries) == 3 and imp.duplicates_dropped == 1
    cats = run_categorise(CategoriseIn(entries=[e.model_dump() for e in imp.entries]))
    assert cats.entries[0].category == "transport"
    assert run_subscriptions(SubsIn(entries=[e.model_dump() for e in imp.entries])).recurring == ["netflix"]
    assert run_budget(BudgetIn(spent_by_category={"food": 500}, limits_by_category={"food": 400})).over_budget == ["food"]

    assert run_publish(PublishIn(approved=False)).published is False

    assert run_portfolio(PortfolioIn(github_repos=["a", "b"], portfolio_repos=["a"])).missing_from_portfolio == ["b"]
    ev = run_evaluate(EvaluateIn(answer="I used PostgreSQL and indexes", expected_keywords=["postgresql", "caching"]))
    assert ev.coverage_percent == 50.0 and ev.missing_keywords == ["caching"]

    col = news_collect(NewsCollectIn(items=[
        {"source": "arxiv", "title": "Agents", "url": "https://ex.test/p", "abstract": "Summary"},
        {"source": "arxiv", "title": "Agents", "url": "https://ex.test/p", "abstract": "Summary"},
    ]))
    ded = news_dedupe(NewsDedupeIn(items=[i.model_dump() for i in col.items]))
    assert len(ded.unique) == 1 and ded.dropped == 1
