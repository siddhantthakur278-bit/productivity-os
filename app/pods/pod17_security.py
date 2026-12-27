"""Pod 17: Security, Privacy and Digital Hygiene (tier 5, approval-gated revocation/deletion)."""
from pydantic import BaseModel, Field
from sqlalchemy import select

from .. import models as m
from ..registry import Helper, LeadConfig
from ..schemas import EventType, sha256

LEAD = LeadConfig(
    id="pod17.lead",
    pod_id=17,
    pod_name="Security, Privacy and Digital Hygiene",
    tier=5,
    responsibilities=("security alerts", "token hygiene", "retention policy", "incident response"),
    system_prompt="Track security alerts and token hygiene. Never revoke tokens or delete data without approval.",
    permitted_tools=("db.security_alerts",),
    permissions=("read:security", "write:security_alerts"),
    voice_id="voice-pod17",
    briefing_cadence="event_only",
)


class AlertsIn(BaseModel):
    alerts: list[dict] = Field(default_factory=list)  # [{fingerprint?, severity, detail}]


class NormalizedAlert(BaseModel):
    fingerprint: str
    severity: str
    detail: dict


class AlertsOut(BaseModel):
    alerts: list[NormalizedAlert]


def load_alerts(s, params, now):
    return AlertsIn(alerts=params.get("alerts", []))


def run_alerts(d: AlertsIn) -> AlertsOut:
    out: list[NormalizedAlert] = []
    for raw in d.alerts:
        severity = str(raw.get("severity", "medium")).lower()[:10]
        detail = raw.get("detail") if isinstance(raw.get("detail"), dict) else {"message": str(raw.get("detail", ""))}
        fp = str(raw.get("fingerprint") or sha256(severity, detail))
        out.append(NormalizedAlert(fingerprint=fp[:64], severity=severity, detail=detail))
    return AlertsOut(alerts=out)


def apply_alerts(s, out: AlertsOut, now):
    existing = {f for (f,) in s.execute(select(m.SecurityAlert.fingerprint))}
    for a in out.alerts:
        if a.fingerprint in existing:
            continue
        s.add(m.SecurityAlert(fingerprint=a.fingerprint, severity=a.severity, detail=a.detail))
        existing.add(a.fingerprint)


class TokensIn(BaseModel):
    tokens: list[dict] = Field(default_factory=list)  # [{name, age_days, max_age_days, scopes}]


class TokensOut(BaseModel):
    rotation_due: list[str]
    overbroad: list[str]


def load_tokens(s, params, now):
    return TokensIn(tokens=params.get("tokens", []))


def run_tokens(d: TokensIn) -> TokensOut:
    rotation_due: list[str] = []
    overbroad: list[str] = []
    for t in d.tokens:
        name = str(t.get("name", "unnamed"))
        if int(t.get("age_days", 0)) >= int(t.get("max_age_days", 90)):
            rotation_due.append(name)
        scopes = [str(sc).lower() for sc in t.get("scopes", [])]
        if any(sc in ("admin", "*", "repo_delete") for sc in scopes):
            overbroad.append(name)
    return TokensOut(rotation_due=rotation_due, overbroad=overbroad)


class RetentionIn(BaseModel):
    retention_days: int = 30
    candidate_counts: dict[str, int] = Field(default_factory=dict)


class RetentionOut(BaseModel):
    retention_days: int
    total_eligible_for_purge: int
    requires_approval: bool = True


def load_retention(s, params, now):
    return RetentionIn(
        retention_days=max(1, int(params.get("retention_days", 30))),
        candidate_counts=params.get("candidate_counts", {}),
    )


def run_retention(d: RetentionIn) -> RetentionOut:
    total = sum(max(0, int(v)) for v in d.candidate_counts.values())
    return RetentionOut(retention_days=d.retention_days, total_eligible_for_purge=total, requires_approval=True)


class ResponseIn(BaseModel):
    secret_name: str = "unknown"
    provider: str = "unknown"


class ResponseOut(BaseModel):
    steps: list[str]
    requires_approval_to_revoke: bool = True


def load_response(s, params, now):
    return ResponseIn(
        secret_name=str(params.get("secret_name", "unknown")),
        provider=str(params.get("provider", "unknown")),
    )


def run_response(d: ResponseIn) -> ResponseOut:
    return ResponseOut(
        steps=[
            f"1. Pause automation touching {d.provider}.",
            f"2. Generate a replacement credential for {d.secret_name}.",
            f"3. Request approval to revoke the leaked credential in {d.provider}.",
            "4. Update secret store and verify audit log.",
        ],
        requires_approval_to_revoke=True,
    )


HELPERS = [
    Helper("pod17.alerts", 17, "Record and deduplicate security alerts", AlertsIn, AlertsOut,
           load_alerts, run_alerts, apply=apply_alerts, on_events=(EventType.SECRET_LEAKED,), priority=0),
    Helper("pod17.tokens", 17, "Audit token age and overbroad scopes", TokensIn, TokensOut,
           load_tokens, run_tokens, every_minutes=1440, priority=1),
    Helper("pod17.retention", 17, "Report records eligible for retention purge", RetentionIn, RetentionOut,
           load_retention, run_retention, every_minutes=1440),
    Helper("pod17.response", 17, "Generate rotation checklist for leaked secrets", ResponseIn, ResponseOut,
           load_response, run_response, on_events=(EventType.SECRET_LEAKED,), priority=0),
]
