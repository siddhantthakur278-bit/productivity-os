import hashlib
import json
import uuid
from enum import Enum
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from .db import utcnow


def sha256(*parts: Any) -> str:
    blob = json.dumps(parts, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()


class EventType(str, Enum):
    INTERVIEW_DETECTED = "INTERVIEW_DETECTED"
    BURNOUT_RISK = "BURNOUT_RISK"
    ATTENDANCE_LOW = "ATTENDANCE_LOW"
    QUOTA_CRITICAL = "QUOTA_CRITICAL"
    SECRET_LEAKED = "SECRET_LEAKED"
    HACKATHON_ACTIVE = "HACKATHON_ACTIVE"
    EXAM_CRUNCH_MODE = "EXAM_CRUNCH_MODE"
    SPRINT_LOCK = "SPRINT_LOCK"
    BUILD_FAILED = "BUILD_FAILED"
    DEADLINE_APPROACHING = "DEADLINE_APPROACHING"


Priority = Literal["critical", "high", "normal", "low"]
PRIORITY_RANK = {"critical": 0, "high": 2, "normal": 5, "low": 8}


class NewEvent(BaseModel):
    """What a helper emits. `dedupe` identifies the real-world fact, so re-detecting it is a no-op."""
    model_config = ConfigDict(extra="forbid")
    event_type: EventType
    source_pod: int = Field(ge=1, le=20)
    target_pods: list[int]
    payload: dict = Field(default_factory=dict)
    priority: Priority = "normal"
    dedupe: str


class EventEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    event_type: EventType
    source_pod: int = Field(ge=1, le=20)
    target_pods: list[int] = Field(min_length=1)
    timestamp: AwareDatetime = Field(default_factory=utcnow)
    idempotency_key: str = Field(pattern=r"^[0-9a-f]{64}$")
    payload: dict = Field(default_factory=dict)
    priority: Priority = "normal"
