from sqlalchemy.orm import Session

from . import models as m


def is_paused(s: Session) -> bool:
    row = s.get(m.Preference, "automation")
    return bool(row and row.value.get("paused"))


def set_paused(s: Session, paused: bool) -> None:
    s.merge(m.Preference(key="automation", value={"paused": paused}))
    s.add(m.AuditLog(action="automation.paused" if paused else "automation.resumed", detail={}))
