"""Provider-independent LLM gateway with budgets, deduplication, validation, and fallback.

Check order (ARCHITECTURE.md §18):
1. Budget check (80% defers low-priority work; 90% allows critical-only; critical never blocked)
2. Request-hash cache lookup in `llm_usage`
3. Primary provider call -> schema validation -> one repair retry -> fallback provider
4. Record `llm_usage` row (tokens, cost, status, cached flag)
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Generic, Protocol, TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models as m
from ..config import Settings
from ..db import utcnow
from ..schemas import sha256

T = TypeVar("T", bound=BaseModel)


class BudgetExceededError(RuntimeError):
    """Raised when daily or monthly spend blocks a non-critical LLM call."""


class ProviderUnavailableError(RuntimeError):
    """Raised when no LLM provider is configured or all providers fail."""


@dataclass(frozen=True)
class ProviderResponse:
    provider: str
    model: str
    payload: dict[str, Any]
    input_tokens: int
    output_tokens: int
    cost_usd: float


class LLMProvider(Protocol):
    name: str
    model: str

    def complete_json(
        self,
        *,
        task: str,
        prompt: str,
        input_data: dict[str, Any],
        schema_json: dict[str, Any],
        max_tokens: int,
        repair_error: str | None = None,
    ) -> ProviderResponse: ...


@dataclass(frozen=True)
class LLMResult(Generic[T]):
    data: T
    provider: str
    model: str
    cached: bool
    cost_usd: float
    request_hash: str


def _period_starts(now: datetime) -> tuple[datetime, datetime]:
    utc_now = now.astimezone(timezone.utc)
    day_start = utc_now.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = day_start.replace(day=1)
    return day_start, month_start


def budget_status(s: Session, cfg: Settings, now: datetime | None = None) -> dict[str, Any]:
    now = now or utcnow()
    day_start, month_start = _period_starts(now)

    def _sum_since(since: datetime) -> float:
        total = s.scalar(
            select(func.coalesce(func.sum(m.LLMUsage.cost_usd), 0)).where(
                m.LLMUsage.created_at >= since,
                m.LLMUsage.cached.is_(False),
                m.LLMUsage.status == "ok",
            )
        )
        return float(Decimal(str(total or 0)))

    daily_spend = _sum_since(day_start)
    monthly_spend = _sum_since(month_start)
    daily_pct = (daily_spend / cfg.daily_llm_budget_usd * 100.0) if cfg.daily_llm_budget_usd > 0 else 100.0
    monthly_pct = (monthly_spend / cfg.monthly_llm_budget_usd * 100.0) if cfg.monthly_llm_budget_usd > 0 else 100.0
    peak_pct = max(daily_pct, monthly_pct)

    if peak_pct >= 90.0:
        tier = "critical_only_90"
    elif peak_pct >= 80.0:
        tier = "throttle_80"
    else:
        tier = "normal"

    return {
        "daily_spend_usd": round(daily_spend, 6),
        "daily_budget_usd": cfg.daily_llm_budget_usd,
        "daily_percent": round(daily_pct, 2),
        "monthly_spend_usd": round(monthly_spend, 6),
        "monthly_budget_usd": cfg.monthly_llm_budget_usd,
        "monthly_percent": round(monthly_pct, 2),
        "tier": tier,
    }


def _record_usage(
    s: Session,
    *,
    task: str,
    provider: str,
    model: str,
    request_hash: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cost_usd: float = 0.0,
    cached: bool = False,
    status: str = "ok",
    response_json: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    s.add(
        m.LLMUsage(
            task=task,
            provider=provider,
            model=model,
            request_hash=request_hash,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=cost_usd,
            cached=cached,
            status=status,
            response_json=response_json,
            error=error,
        )
    )


class LLMGateway:
    def __init__(self, cfg: Settings, providers: list[LLMProvider] | None = None):
        self.cfg = cfg
        self.providers = list(providers or [])

    def _check_budget(self, s: Session, task: str, request_hash: str, *, priority: int, critical: bool) -> None:
        if critical:
            return
        status = budget_status(s, self.cfg)
        tier = status["tier"]
        if tier == "critical_only_90":
            msg = f"budget at {max(status['daily_percent'], status['monthly_percent'])}% (>=90%): critical-only mode"
            _record_usage(s, task=task, provider="gateway", model="none", request_hash=request_hash,
                          status="budget_blocked", error=msg)
            raise BudgetExceededError(msg)
        if tier == "throttle_80" and priority >= 5:
            msg = f"budget at {max(status['daily_percent'], status['monthly_percent'])}% (>=80%): low-priority deferred"
            _record_usage(s, task=task, provider="gateway", model="none", request_hash=request_hash,
                          status="budget_blocked", error=msg)
            raise BudgetExceededError(msg)

    def complete(
        self,
        s: Session,
        *,
        task: str,
        schema: type[T],
        prompt: str,
        input_data: dict[str, Any],
        priority: int = 5,
        max_tokens: int = 1024,
        critical: bool = False,
    ) -> LLMResult[T]:
        schema_json = schema.model_json_schema()
        request_hash = sha256(task, prompt, input_data, schema_json, max_tokens)

        self._check_budget(s, task, request_hash, priority=priority, critical=critical)

        cached_row = s.scalars(
            select(m.LLMUsage)
            .where(
                m.LLMUsage.request_hash == request_hash,
                m.LLMUsage.status == "ok",
                m.LLMUsage.response_json.is_not(None),
            )
            .order_by(m.LLMUsage.id.desc())
            .limit(1)
        ).first()
        if cached_row is not None and cached_row.response_json is not None:
            parsed = schema.model_validate(cached_row.response_json)
            _record_usage(
                s,
                task=task,
                provider=cached_row.provider,
                model=cached_row.model,
                request_hash=request_hash,
                cached=True,
                status="ok",
                response_json=cached_row.response_json,
            )
            return LLMResult(
                data=parsed,
                provider=cached_row.provider,
                model=cached_row.model,
                cached=True,
                cost_usd=0.0,
                request_hash=request_hash,
            )

        if not self.providers:
            msg = "no LLM provider configured"
            _record_usage(s, task=task, provider="none", model="none", request_hash=request_hash,
                          status="error", error=msg)
            raise ProviderUnavailableError(msg)

        errors: list[str] = []
        for provider in self.providers:
            repair_error: str | None = None
            for _attempt in range(2):  # initial call + 1 repair retry on schema error
                try:
                    resp = provider.complete_json(
                        task=task,
                        prompt=prompt,
                        input_data=input_data,
                        schema_json=schema_json,
                        max_tokens=max_tokens,
                        repair_error=repair_error,
                    )
                except Exception as exc:
                    err = f"{provider.name}/{provider.model}: {exc}"
                    errors.append(err)
                    _record_usage(s, task=task, provider=provider.name, model=provider.model,
                                  request_hash=request_hash, status="error", error=err)
                    break  # move to fallback provider

                try:
                    parsed = schema.model_validate(resp.payload)
                except ValidationError as exc:
                    repair_error = str(exc)
                    _record_usage(
                        s,
                        task=task,
                        provider=resp.provider,
                        model=resp.model,
                        request_hash=request_hash,
                        input_tokens=resp.input_tokens,
                        output_tokens=resp.output_tokens,
                        cost_usd=resp.cost_usd,
                        status="error",
                        error=f"schema validation failed: {repair_error}"[:500],
                    )
                    if repair_error and _attempt == 1:
                        errors.append(f"{resp.provider}/{resp.model}: invalid schema after repair retry")
                    continue

                dumped = parsed.model_dump(mode="json")
                _record_usage(
                    s,
                    task=task,
                    provider=resp.provider,
                    model=resp.model,
                    request_hash=request_hash,
                    input_tokens=resp.input_tokens,
                    output_tokens=resp.output_tokens,
                    cost_usd=resp.cost_usd,
                    cached=False,
                    status="ok",
                    response_json=dumped,
                )
                return LLMResult(
                    data=parsed,
                    provider=resp.provider,
                    model=resp.model,
                    cached=False,
                    cost_usd=resp.cost_usd,
                    request_hash=request_hash,
                )

        raise ProviderUnavailableError("; ".join(errors) or "all LLM providers failed")
