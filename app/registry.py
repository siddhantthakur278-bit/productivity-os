from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import models as m
from .schemas import EventType, NewEvent


class NoParams(BaseModel):
    pass


@dataclass(frozen=True)
class LeadConfig:
    """Fields required of each Lead Agent. Model fields are unused while every helper is deterministic."""
    id: str
    pod_id: int
    pod_name: str
    tier: int
    responsibilities: tuple[str, ...]
    system_prompt: str
    permitted_tools: tuple[str, ...]
    permissions: tuple[str, ...]
    voice_id: str
    briefing_cadence: str = "daily"
    model_routing: str = "deterministic-only"
    token_budget_daily: int = 0
    timeout_seconds: int = 30
    max_attempts: int = 3


@dataclass(frozen=True)
class Helper:
    """A lightweight task definition. `load` reads, `run` is pure, `apply`/`emit` take effect on commit."""
    id: str
    pod_id: int
    description: str
    input_model: type[BaseModel]
    output_model: type[BaseModel]
    load: Callable[[Session, dict, datetime], BaseModel]
    run: Callable[[BaseModel], BaseModel]
    apply: Callable[[Session, BaseModel, datetime], None] | None = None
    emit: Callable[[BaseModel], list[NewEvent]] | None = None
    every_minutes: int | None = None
    then: tuple[str, ...] = ()  # DAG edges: queued when this helper commits
    on_events: tuple[EventType, ...] = ()
    priority: int = 5
    timeout_seconds: int = 30
    max_attempts: int = 3


class Registry:
    def __init__(self):
        self.leads: dict[int, LeadConfig] = {}
        self.helpers: dict[str, Helper] = {}

    def add_pod(self, lead: LeadConfig, helpers: list[Helper]) -> None:
        if lead.pod_id in self.leads:
            raise ValueError(f"pod {lead.pod_id} already registered")
        if len(helpers) != 4 or any(h.pod_id != lead.pod_id for h in helpers):
            raise ValueError("each pod needs exactly four of its own helpers")
        for h in helpers:
            if h.id in self.helpers:
                raise ValueError(f"duplicate helper {h.id}")
            self.helpers[h.id] = h
        self.leads[lead.pod_id] = lead

    @property
    def agent_count(self) -> int:
        return len(self.leads) + len(self.helpers)

    def sync(self, s: Session) -> None:
        for lead in self.leads.values():
            s.merge(m.Pod(id=lead.pod_id, name=lead.pod_name, tier=lead.tier))
        s.flush()
        for lead in self.leads.values():
            cfg = {k: (list(v) if isinstance(v, tuple) else v) for k, v in vars(lead).items()}
            s.merge(m.Agent(id=lead.id, pod_id=lead.pod_id, kind="lead", config=cfg))
        for h in self.helpers.values():
            s.merge(m.Agent(id=h.id, pod_id=h.pod_id, kind="helper", config={
                "description": h.description, "every_minutes": h.every_minutes,
                "on_events": [e.value for e in h.on_events], "then": list(h.then), "timeout_seconds": h.timeout_seconds,
                "max_attempts": h.max_attempts, "priority": h.priority,
                "input_schema": h.input_model.model_json_schema(),
                "output_schema": h.output_model.model_json_schema()}))
