"""Pod 19: Cloud, Quota and Environment Monitor (tier 5, critical alerts never throttled)."""
import psutil
from pydantic import BaseModel, Field

from ..config import settings
from ..llm import budget_status
from ..registry import Helper, LeadConfig
from ..schemas import EventType, NewEvent

LEAD = LeadConfig(
    id="pod19.lead",
    pod_id=19,
    pod_name="Cloud, Quota and Environment Monitor",
    tier=5,
    responsibilities=("API quota monitoring", "spend tracking", "host health", "backup age checks"),
    system_prompt="Report quota, spend, host resource, and backup status accurately. Never suppress critical alerts.",
    permitted_tools=("system.metrics", "db.llm_usage"),
    permissions=("read:system", "read:usage"),
    voice_id="voice-pod19",
    briefing_cadence="event_only",
)


class QuotaIn(BaseModel):
    quotas: list[dict] = Field(default_factory=list)  # [{provider, used_percent}]


class QuotaOut(BaseModel):
    critical: list[dict]
    warning: list[dict]


def load_quota(s, params, now):
    return QuotaIn(quotas=params.get("quotas", []))


def run_quota(d: QuotaIn) -> QuotaOut:
    critical = [q for q in d.quotas if float(q.get("used_percent", 0)) >= 90.0]
    warning = [q for q in d.quotas if 80.0 <= float(q.get("used_percent", 0)) < 90.0]
    return QuotaOut(critical=critical, warning=warning)


def emit_quota(out: QuotaOut) -> list[NewEvent]:
    return [
        NewEvent(
            event_type=EventType.QUOTA_CRITICAL,
            source_pod=19,
            target_pods=[7, 15, 18],
            priority="critical",
            payload={"provider": str(q.get("provider", "unknown")), "used_percent": q.get("used_percent")},
            dedupe=f"quota:{q.get('provider', 'unknown')}:{int(float(q.get('used_percent', 0)))}",
        )
        for q in out.critical
    ]


class SpendIn(BaseModel):
    daily_spend_usd: float
    daily_budget_usd: float
    daily_percent: float
    monthly_spend_usd: float
    monthly_budget_usd: float
    monthly_percent: float
    tier: str


class SpendOut(SpendIn):
    pass


def load_spend(s, params, now):
    return SpendIn(**budget_status(s, settings, now=now))


def run_spend(d: SpendIn) -> SpendOut:
    return SpendOut(**d.model_dump())


class HostIn(BaseModel):
    memory_percent: float
    disk_percent: float
    memory_high_percent: int = 85
    disk_high_percent: int = 90


class HostOut(HostIn):
    healthy: bool
    warnings: list[str]


def load_host(s, params, now):
    return HostIn(
        memory_percent=psutil.virtual_memory().percent,
        disk_percent=psutil.disk_usage(".").percent,
        memory_high_percent=settings.memory_high_percent,
    )


def run_host(d: HostIn) -> HostOut:
    warnings: list[str] = []
    if d.memory_percent >= d.memory_high_percent:
        warnings.append(f"high memory: {d.memory_percent:.1f}% >= {d.memory_high_percent}%")
    if d.disk_percent >= d.disk_high_percent:
        warnings.append(f"high disk: {d.disk_percent:.1f}% >= {d.disk_high_percent}%")
    return HostOut(**d.model_dump(), healthy=not warnings, warnings=warnings)


class BackupIn(BaseModel):
    last_backup_age_hours: float | None = None
    max_age_hours: float = 24.0


class BackupOut(BaseModel):
    ok: bool
    message: str


def load_backup(s, params, now):
    age = params.get("last_backup_age_hours")
    return BackupIn(
        last_backup_age_hours=float(age) if age is not None else None,
        max_age_hours=float(params.get("max_age_hours", 24.0)),
    )


def run_backup(d: BackupIn) -> BackupOut:
    if d.last_backup_age_hours is None:
        return BackupOut(ok=False, message="No backup timestamp supplied; verify cron backup schedule.")
    if d.last_backup_age_hours > d.max_age_hours:
        return BackupOut(ok=False, message=f"Backup stale: {d.last_backup_age_hours:.1f}h > {d.max_age_hours:.1f}h.")
    return BackupOut(ok=True, message=f"Backup fresh: {d.last_backup_age_hours:.1f}h old.")


HELPERS = [
    Helper("pod19.quota", 19, "Check remaining API quotas and emit QUOTA_CRITICAL", QuotaIn, QuotaOut,
           load_quota, run_quota, emit=emit_quota, every_minutes=60, priority=0),
    Helper("pod19.spend", 19, "Track daily and monthly LLM spend against budgets", SpendIn, SpendOut,
           load_spend, run_spend, every_minutes=60, priority=0),
    Helper("pod19.host", 19, "Check host memory and disk pressure", HostIn, HostOut,
           load_host, run_host, every_minutes=5, priority=0),
    Helper("pod19.backup", 19, "Verify backup age stays inside RPO", BackupIn, BackupOut,
           load_backup, run_backup, every_minutes=1440, priority=0),
]
