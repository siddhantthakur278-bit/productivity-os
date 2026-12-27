"""Pod 12: Networking and Personal Brand (tier 4, publishing always requires approval)."""
from pydantic import BaseModel, Field

from ..registry import Helper, LeadConfig
from ..schemas import EventType

LEAD = LeadConfig(
    id="pod12.lead",
    pod_id=12,
    pod_name="Networking and Personal Brand",
    tier=4,
    responsibilities=("follow-up reminders", "post topic ideas", "draft posts", "approval-gated publishing"),
    system_prompt="Draft concise authentic posts from real completed work. Never publish without approval.",
    permitted_tools=("db.tasks",),
    permissions=("read:activity",),
    voice_id="voice-pod12",
    briefing_cadence="weekly",
)


class ContactsIn(BaseModel):
    contacts: list[dict] = Field(default_factory=list)  # [{name, days_since_contact, cadence_days}]


class ContactsOut(BaseModel):
    follow_up_due: list[str]


def load_contacts(s, params, now):
    return ContactsIn(contacts=params.get("contacts", []))


def run_contacts(d: ContactsIn) -> ContactsOut:
    due = [
        str(c.get("name", ""))
        for c in d.contacts
        if int(c.get("days_since_contact", 0)) >= int(c.get("cadence_days", 30))
    ]
    return ContactsOut(follow_up_due=sorted(n for n in due if n))


class IdeasIn(BaseModel):
    milestones: list[str] = Field(default_factory=list)


class IdeasOut(BaseModel):
    topics: list[str]


def load_ideas(s, params, now):
    return IdeasIn(milestones=[str(x) for x in params.get("milestones", [])])


def run_ideas(d: IdeasIn) -> IdeasOut:
    return IdeasOut(topics=[f"Lessons learned building: {m}" for m in d.milestones if m.strip()])


class DraftIn(BaseModel):
    topic: str = ""
    takeaways: list[str] = Field(default_factory=list)


class DraftOut(BaseModel):
    body: str
    requires_approval: bool = True
    published: bool = False


def load_draft(s, params, now):
    return DraftIn(topic=str(params.get("topic", "")), takeaways=[str(t) for t in params.get("takeaways", [])])


def run_draft(d: DraftIn) -> DraftOut:
    lines = [d.topic, ""] + [f"- {t}" for t in d.takeaways if t.strip()]
    return DraftOut(body="\n".join(lines).strip(), requires_approval=True, published=False)


class PublishIn(BaseModel):
    approved: bool = False
    payload_hash: str = ""


class PublishOut(BaseModel):
    published: bool
    reason: str


def load_publish(s, params, now):
    return PublishIn(approved=bool(params.get("approved", False)), payload_hash=str(params.get("payload_hash", "")))


def run_publish(d: PublishIn) -> PublishOut:
    if not d.approved or not d.payload_hash:
        return PublishOut(published=False, reason="Blocked: explicit approval and payload hash required.")
    return PublishOut(published=False, reason="Approved, but no LinkedIn posting integration is configured.")


HELPERS = [
    Helper("pod12.contacts", 12, "Surface networking contacts due for follow-up", ContactsIn, ContactsOut,
           load_contacts, run_contacts, every_minutes=10080),
    Helper("pod12.ideas", 12, "Generate post topics from real project milestones", IdeasIn, IdeasOut,
           load_ideas, run_ideas, every_minutes=10080, on_events=(EventType.HACKATHON_ACTIVE,)),
    Helper("pod12.draft", 12, "Draft social post text without publishing", DraftIn, DraftOut,
           load_draft, run_draft),
    Helper("pod12.publish", 12, "Enforce approval gate for social publishing", PublishIn, PublishOut,
           load_publish, run_publish),
]
