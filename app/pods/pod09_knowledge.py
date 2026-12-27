"""Pod 9: Knowledge and Spaced Repetition (tier 2, deterministic core)."""
from datetime import date, timedelta

from pydantic import BaseModel, Field
from sqlalchemy import select

from .. import models as m
from ..registry import Helper, LeadConfig
from ..schemas import EventType, sha256
from ..security import sanitize_untrusted_text

LEAD = LeadConfig(
    id="pod9.lead",
    pod_id=9,
    pod_name="Knowledge and Spaced Repetition",
    tier=2,
    responsibilities=("note ingestion", "flashcard drafting", "SM-2 review scheduling", "full-text search"),
    system_prompt="Manage knowledge items and spaced-repetition reviews strictly from user-supplied notes.",
    permitted_tools=("db.knowledge", "db.flashcards"),
    permissions=("read:knowledge", "write:knowledge"),
    voice_id="voice-pod9",
    briefing_cadence="daily",
)


class IngestIn(BaseModel):
    items: list[dict] = Field(default_factory=list)  # [{title, body}]


class IngestItem(BaseModel):
    content_hash: str
    title: str
    body: str


class IngestOut(BaseModel):
    accepted: int
    items: list[IngestItem]


def load_ingest(s, params, now):
    return IngestIn(items=params.get("items", []))


def run_ingest(d: IngestIn) -> IngestOut:
    seen: set[str] = set()
    out: list[IngestItem] = []
    for raw in d.items:
        title = sanitize_untrusted_text(str(raw.get("title", "")), max_chars=200)
        body = sanitize_untrusted_text(str(raw.get("body", "")), max_chars=16000)
        if not title or not body:
            continue
        digest = sha256(title.lower(), body)
        if digest in seen:
            continue
        seen.add(digest)
        out.append(IngestItem(content_hash=digest, title=title, body=body))
    return IngestOut(accepted=len(out), items=out)


def apply_ingest(s, out: IngestOut, now):
    existing = {h for (h,) in s.execute(select(m.KnowledgeItem.content_hash))}
    for item in out.items:
        if item.content_hash in existing:
            continue
        s.add(m.KnowledgeItem(content_hash=item.content_hash, title=item.title, body=item.body))
        existing.add(item.content_hash)


class CardsIn(BaseModel):
    item_id: int | None = None
    title: str = ""
    body: str = ""
    today: str


class DraftCard(BaseModel):
    item_id: int | None
    front: str
    back: str
    next_review: str


class CardsOut(BaseModel):
    cards: list[DraftCard]


def load_cards(s, params, now):
    item_id = params.get("item_id")
    if item_id is not None:
        item = s.get(m.KnowledgeItem, int(item_id))
        if item:
            return CardsIn(item_id=item.id, title=item.title, body=item.body, today=now.date().isoformat())
    return CardsIn(
        item_id=None,
        title=str(params.get("title", "")),
        body=str(params.get("body", "")),
        today=now.date().isoformat(),
    )


def run_cards(d: CardsIn) -> CardsOut:
    cards: list[DraftCard] = []
    lines = [ln.strip() for ln in d.body.splitlines() if ln.strip()]
    i = 0
    while i < len(lines):
        if lines[i].lower().startswith("q:") and i + 1 < len(lines) and lines[i + 1].lower().startswith("a:"):
            front = lines[i][2:].strip()
            back = lines[i + 1][2:].strip()
            if front and back:
                cards.append(DraftCard(item_id=d.item_id, front=front, back=back, next_review=d.today))
            i += 2
            continue
        i += 1
    if not cards and d.title and lines:
        cards.append(DraftCard(
            item_id=d.item_id,
            front=f"Summarize: {d.title}",
            back=" ".join(lines[:3])[:500],
            next_review=d.today,
        ))
    return CardsOut(cards=cards)


def apply_cards(s, out: CardsOut, now):
    for c in out.cards:
        if c.item_id is None:
            continue
        exists = s.scalars(
            select(m.Flashcard).where(m.Flashcard.item_id == c.item_id, m.Flashcard.front == c.front)
        ).first()
        if exists:
            continue
        s.add(m.Flashcard(
            item_id=c.item_id,
            front=c.front,
            back=c.back,
            next_review=date.fromisoformat(c.next_review),
        ))


def sm2_next_interval(quality: int, prev_interval: int = 1, ease: float = 2.5) -> tuple[int, float]:
    """Deterministic SM-2-style interval step (quality 0..5)."""
    q = max(0, min(5, int(quality)))
    if q < 3:
        return 1, max(1.3, round(ease - 0.2, 2))
    if prev_interval <= 1:
        interval = 1 if prev_interval == 0 else 6
    else:
        interval = max(1, round(prev_interval * ease))
    new_ease = max(1.3, round(ease + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02)), 2))
    return interval, new_ease


class ScheduleIn(BaseModel):
    today: str
    due_card_ids: list[int]
    reviews: list[dict] = Field(default_factory=list)  # [{card_id, quality, prev_interval, ease}]
    exam_crunch: bool = False


class ScheduledReview(BaseModel):
    card_id: int
    interval_days: int
    ease: float
    next_review: str


class ScheduleOut(BaseModel):
    due_count: int
    updates: list[ScheduledReview]


def load_schedule(s, params, now):
    today = now.date()
    due = s.scalars(select(m.Flashcard.id).where(m.Flashcard.next_review <= today)).all()
    return ScheduleIn(
        today=today.isoformat(),
        due_card_ids=[int(cid) for cid in due],
        reviews=params.get("reviews", []),
        exam_crunch=bool(params.get("exam_crunch", False)),
    )


def run_schedule(d: ScheduleIn) -> ScheduleOut:
    today = date.fromisoformat(d.today)
    updates: list[ScheduledReview] = []
    for r in d.reviews:
        cid = int(r["card_id"])
        interval, ease = sm2_next_interval(
            int(r.get("quality", 4)),
            prev_interval=int(r.get("prev_interval", 1)),
            ease=float(r.get("ease", 2.5)),
        )
        if d.exam_crunch:
            interval = min(interval, 2)
        updates.append(ScheduledReview(
            card_id=cid,
            interval_days=interval,
            ease=ease,
            next_review=(today + timedelta(days=interval)).isoformat(),
        ))
    return ScheduleOut(due_count=len(d.due_card_ids), updates=updates)


def apply_schedule(s, out: ScheduleOut, now):
    for upd in out.updates:
        card = s.get(m.Flashcard, upd.card_id)
        if card:
            card.next_review = date.fromisoformat(upd.next_review)


class SearchIn(BaseModel):
    query: str = ""
    items: list[dict] = Field(default_factory=list)
    limit: int = 10


class SearchHit(BaseModel):
    id: int
    title: str
    score: int


class SearchOut(BaseModel):
    hits: list[SearchHit]


def load_search(s, params, now):
    rows = s.scalars(select(m.KnowledgeItem)).all()
    return SearchIn(
        query=str(params.get("query", "")),
        items=[{"id": r.id, "title": r.title, "body": r.body} for r in rows],
        limit=int(params.get("limit", 10)),
    )


def run_search(d: SearchIn) -> SearchOut:
    terms = [t for t in d.query.lower().split() if t]
    if not terms:
        return SearchOut(hits=[])
    hits: list[SearchHit] = []
    for item in d.items:
        hay_title = item["title"].lower()
        hay_body = item["body"].lower()
        score = sum(hay_title.count(t) * 3 + hay_body.count(t) for t in terms)
        if score > 0:
            hits.append(SearchHit(id=item["id"], title=item["title"], score=score))
    hits.sort(key=lambda h: (-h.score, h.title))
    return SearchOut(hits=hits[: max(1, d.limit)])


HELPERS = [
    Helper("pod9.ingest", 9, "Extract, hash, and dedupe knowledge items", IngestIn, IngestOut,
           load_ingest, run_ingest, apply=apply_ingest),
    Helper("pod9.cards", 9, "Draft flashcards from structured notes", CardsIn, CardsOut,
           load_cards, run_cards, apply=apply_cards),
    Helper("pod9.schedule", 9, "Schedule SM-2 spaced-repetition reviews", ScheduleIn, ScheduleOut,
           load_schedule, run_schedule, apply=apply_schedule, every_minutes=1440,
           on_events=(EventType.EXAM_CRUNCH_MODE,)),
    Helper("pod9.search", 9, "Full-text keyword search over knowledge vault", SearchIn, SearchOut,
           load_search, run_search),
]
