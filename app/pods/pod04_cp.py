"""Pod 4: Competitive Programming Coach (tier 3, Codeforces-ready, 100% deterministic)."""
from datetime import datetime, timezone

from pydantic import BaseModel, Field
from sqlalchemy import select

from .. import models as m
from ..registry import Helper, LeadConfig
from ..schemas import EventType

LEAD = LeadConfig(
    id="pod4.lead",
    pod_id=4,
    pod_name="Competitive Programming Coach",
    tier=3,
    responsibilities=("Codeforces sync", "rating weakness analysis", "problem band recommendations", "contest tracking"),
    system_prompt="Recommend realistic practice bands and contests using verified Codeforces submission data.",
    permitted_tools=("codeforces.read", "db.cp_submissions", "db.tasks"),
    permissions=("read:codeforces", "write:tasks"),
    voice_id="voice-pod4",
    briefing_cadence="3x_weekly",
)


class SyncIn(BaseModel):
    platform: str = "codeforces"
    submissions: list[dict] = Field(default_factory=list)


class SyncOut(BaseModel):
    platform: str
    received: int
    accepted: int
    records: list[dict]


def load_sync(s, params, now):
    return SyncIn(
        platform=str(params.get("platform", "codeforces")),
        submissions=params.get("submissions", []),
    )


def run_sync(d: SyncIn) -> SyncOut:
    cleaned: list[dict] = []
    accepted = 0
    for sub in d.submissions:
        ext_id = str(sub.get("id", "")).strip()
        if not ext_id:
            continue
        verdict = str(sub.get("verdict", "UNKNOWN"))
        if verdict == "OK":
            accepted += 1
        problem = sub.get("problem") if isinstance(sub.get("problem"), dict) else {}
        rating = sub.get("rating", problem.get("rating"))
        cleaned.append({
            "platform": d.platform,
            "external_id": ext_id,
            "verdict": verdict,
            "rating": int(rating) if rating is not None else None,
        })
    return SyncOut(platform=d.platform, received=len(cleaned), accepted=accepted, records=cleaned)


def apply_sync(s, out: SyncOut, now):
    existing = {
        (r.platform, r.external_id)
        for r in s.scalars(select(m.CPSubmission).where(m.CPSubmission.platform == out.platform))
    }
    for rec in out.records:
        key = (rec["platform"], rec["external_id"])
        if key in existing:
            continue
        s.add(m.CPSubmission(**rec))
        existing.add(key)


class WeaknessIn(BaseModel):
    submissions: list[tuple[str, int | None]]  # (verdict, rating)


class BandStat(BaseModel):
    band: str
    attempts: int
    accepted: int
    solve_rate: float


class WeaknessOut(BaseModel):
    total_submissions: int
    bands: list[BandStat]
    weakest_band: str | None


def load_weakness(s, params, now):
    rows = s.scalars(select(m.CPSubmission)).all()
    return WeaknessIn(submissions=[(r.verdict, r.rating) for r in rows])


def run_weakness(d: WeaknessIn) -> WeaknessOut:
    buckets: dict[str, list[int]] = {}  # band -> [attempts, accepted]
    for verdict, rating in d.submissions:
        if rating is None:
            band = "unrated"
        else:
            lo = (rating // 200) * 200
            band = f"{lo}-{lo + 199}"
        entry = buckets.setdefault(band, [0, 0])
        entry[0] += 1
        if verdict == "OK":
            entry[1] += 1

    bands = [
        BandStat(
            band=b,
            attempts=att,
            accepted=acc,
            solve_rate=round(acc / att, 4) if att else 0.0,
        )
        for b, (att, acc) in sorted(buckets.items())
    ]
    rated_bands = [b for b in bands if b.band != "unrated"]
    weakest = min(rated_bands, key=lambda b: (b.solve_rate, -b.attempts, b.band)).band if rated_bands else None
    return WeaknessOut(total_submissions=len(d.submissions), bands=bands, weakest_band=weakest)


class RecommendIn(BaseModel):
    accepted_ratings: list[int]
    mode: str = "normal"  # normal | exam_crunch | sprint_lock


class RecommendOut(BaseModel):
    target_min_rating: int
    target_max_rating: int
    daily_problems: int
    note: str


def load_recommend(s, params, now):
    rows = s.scalars(
        select(m.CPSubmission.rating).where(
            m.CPSubmission.verdict == "OK",
            m.CPSubmission.rating.is_not(None),
        )
    ).all()
    mode = str(params.get("mode", "normal"))
    return RecommendIn(accepted_ratings=[int(r) for r in rows if r is not None], mode=mode)


def run_recommend(d: RecommendIn) -> RecommendOut:
    if d.accepted_ratings:
        recent = sorted(d.accepted_ratings)[-5:]
        anchor = sum(recent) // len(recent)
        anchor = max(800, (anchor // 100) * 100)
    else:
        anchor = 1000

    if d.mode == "exam_crunch":
        return RecommendOut(
            target_min_rating=max(800, anchor - 100),
            target_max_rating=anchor + 100,
            daily_problems=1,
            note="Exam crunch active: light maintenance only (1 problem/day).",
        )
    if d.mode == "sprint_lock":
        return RecommendOut(
            target_min_rating=max(800, anchor - 100),
            target_max_rating=anchor,
            daily_problems=0,
            note="Sprint lock active: pause CP volume until sprint ends.",
        )
    return RecommendOut(
        target_min_rating=anchor,
        target_max_rating=anchor + 200,
        daily_problems=2,
        note="Normal cadence: focus on stretch problems in target band.",
    )


class ContestsIn(BaseModel):
    contests: list[dict] = Field(default_factory=list)


class ContestItem(BaseModel):
    source_key: str
    title: str
    starts_at: str


class ContestsOut(BaseModel):
    contests: list[ContestItem]


def load_contests(s, params, now):
    return ContestsIn(contests=params.get("contests", []))


def run_contests(d: ContestsIn) -> ContestsOut:
    items: list[ContestItem] = []
    for c in d.contests:
        cid = c.get("id")
        name = str(c.get("name", "")).strip()
        ts = c.get("startTimeSeconds")
        if cid is None or not name or ts is None:
            continue
        dt = datetime.fromtimestamp(int(ts), tz=timezone.utc)
        items.append(ContestItem(source_key=f"cf:contest:{cid}", title=f"CF Contest: {name}", starts_at=dt.isoformat()))
    items.sort(key=lambda x: x.starts_at)
    return ContestsOut(contests=items)


def apply_contests(s, out: ContestsOut, now):
    existing = {k for (k,) in s.execute(select(m.UserTask.source_key).where(m.UserTask.source_key.is_not(None)))}
    for item in out.contests:
        if item.source_key in existing:
            continue
        s.add(m.UserTask(
            title=item.title[:200],
            kind="task",
            source_key=item.source_key,
            due_at=datetime.fromisoformat(item.starts_at),
            estimate_minutes=120,
            importance=3,
            effort=3,
        ))
        existing.add(item.source_key)


HELPERS = [
    Helper("pod4.sync", 4, "Store Codeforces submissions idempotently", SyncIn, SyncOut,
           load_sync, run_sync, apply=apply_sync, every_minutes=360),
    Helper("pod4.weakness", 4, "Compute solve rate by rating bucket", WeaknessIn, WeaknessOut,
           load_weakness, run_weakness, every_minutes=1440),
    Helper("pod4.recommend", 4, "Pick target problem band respecting exam/sprint mode", RecommendIn, RecommendOut,
           load_recommend, run_recommend, every_minutes=1440,
           on_events=(EventType.EXAM_CRUNCH_MODE, EventType.SPRINT_LOCK)),
    Helper("pod4.contests", 4, "Mirror upcoming contests into tasks idempotently", ContestsIn, ContestsOut,
           load_contests, run_contests, apply=apply_contests, every_minutes=1440),
]
