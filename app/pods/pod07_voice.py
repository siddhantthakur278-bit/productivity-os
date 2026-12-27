"""Pod 7: Session and Voice Orchestrator (tier 1, single-speaker browser-first gateway)."""
from pydantic import BaseModel, Field
from sqlalchemy import select

from .. import models as m
from ..registry import Helper, LeadConfig
from ..schemas import EventType, sha256

LEAD = LeadConfig(
    id="pod7.lead",
    pod_id=7,
    pod_name="Session and Voice Orchestrator",
    tier=1,
    responsibilities=("briefing agenda", "single-speaker TTS caching", "turn-taking and barge-in", "transcript retention"),
    system_prompt="Control speaking order so only one Lead Agent speaks at a time. Keep briefings concise.",
    permitted_tools=("voice.browser", "db.voice_briefings"),
    permissions=("read:briefings", "write:voice_cache"),
    voice_id="voice-pod7",
    briefing_cadence="daily_3x",
)

ALL_EVENTS = tuple(EventType)


class AgendaItem(BaseModel):
    pod_id: int
    voice_id: str
    title: str
    text: str
    max_seconds: int


class AgendaIn(BaseModel):
    session_kind: str = "morning"  # morning | midday | evening
    items: list[dict] = Field(default_factory=list)
    max_seconds_total: int = 300


class AgendaOut(BaseModel):
    session_kind: str
    speakers: list[AgendaItem]
    total_seconds: int


def load_agenda(s, params, now):
    return AgendaIn(
        session_kind=str(params.get("session_kind", "morning")),
        items=params.get("items", []),
        max_seconds_total=max(30, int(params.get("max_seconds_total", 300))),
    )


def run_agenda(d: AgendaIn) -> AgendaOut:
    ordered = sorted(d.items, key=lambda x: (int(x.get("priority", 5)), int(x.get("pod_id", 99))))
    speakers: list[AgendaItem] = []
    used = 0
    for raw in ordered:
        dur = max(10, min(120, int(raw.get("max_seconds", 45))))
        if used + dur > d.max_seconds_total:
            continue
        pod_id = int(raw.get("pod_id", 7))
        speakers.append(AgendaItem(
            pod_id=pod_id,
            voice_id=str(raw.get("voice_id", f"voice-pod{pod_id}")),
            title=str(raw.get("title", f"Pod {pod_id} Update")),
            text=str(raw.get("text", "")),
            max_seconds=dur,
        ))
        used += dur
    return AgendaOut(session_kind=d.session_kind, speakers=speakers, total_seconds=used)


class RenderIn(BaseModel):
    pod_id: int = 7
    text: str = ""
    existing_hashes: list[str] = Field(default_factory=list)


class RenderOut(BaseModel):
    pod_id: int
    text_hash: str
    cache_hit: bool
    audio_path: str | None


def load_render(s, params, now):
    existing = list(s.scalars(select(m.VoiceBriefing.text_hash)))
    return RenderIn(
        pod_id=int(params.get("pod_id", 7)),
        text=str(params.get("text", "")),
        existing_hashes=existing,
    )


def run_render(d: RenderIn) -> RenderOut:
    digest = sha256(d.pod_id, d.text.strip())
    hit = digest in set(d.existing_hashes)
    return RenderOut(
        pod_id=d.pod_id,
        text_hash=digest,
        cache_hit=hit,
        audio_path=f"cache/tts/{digest}.mp3" if hit else None,
    )


def apply_render(s, out: RenderOut, now):
    exists = s.scalars(select(m.VoiceBriefing).where(m.VoiceBriefing.text_hash == out.text_hash)).first()
    if exists:
        return
    s.add(m.VoiceBriefing(pod_id=out.pod_id, text_hash=out.text_hash, audio_path=out.audio_path))


class SessionIn(BaseModel):
    total_turns: int = 0
    current_turn: int = 0
    action: str = "next"  # next | barge_in | resume | stop


class SessionOut(BaseModel):
    state: str  # speaking | interrupted | idle | finished
    current_turn: int
    active_speaker_count: int


def load_session(s, params, now):
    return SessionIn(
        total_turns=max(0, int(params.get("total_turns", 0))),
        current_turn=max(0, int(params.get("current_turn", 0))),
        action=str(params.get("action", "next")),
    )


def run_session(d: SessionIn) -> SessionOut:
    if d.action == "stop" or d.total_turns == 0:
        return SessionOut(state="idle", current_turn=d.current_turn, active_speaker_count=0)
    if d.action == "barge_in":
        return SessionOut(state="interrupted", current_turn=d.current_turn, active_speaker_count=0)
    if d.action == "resume":
        state = "speaking" if d.current_turn < d.total_turns else "finished"
        return SessionOut(state=state, current_turn=d.current_turn, active_speaker_count=1 if state == "speaking" else 0)
    nxt = d.current_turn + 1
    if nxt >= d.total_turns:
        return SessionOut(state="finished", current_turn=d.total_turns, active_speaker_count=0)
    return SessionOut(state="speaking", current_turn=nxt, active_speaker_count=1)


class TranscriptIn(BaseModel):
    lines: list[str] = Field(default_factory=list)
    max_lines: int = 200


class TranscriptOut(BaseModel):
    kept_lines: list[str]
    trimmed_count: int


def load_transcript(s, params, now):
    return TranscriptIn(
        lines=[str(ln) for ln in params.get("lines", [])],
        max_lines=max(1, int(params.get("max_lines", 200))),
    )


def run_transcript(d: TranscriptIn) -> TranscriptOut:
    if len(d.lines) <= d.max_lines:
        return TranscriptOut(kept_lines=d.lines, trimmed_count=0)
    trimmed = len(d.lines) - d.max_lines
    return TranscriptOut(kept_lines=d.lines[-d.max_lines:], trimmed_count=trimmed)


HELPERS = [
    Helper("pod7.agenda", 7, "Order single-speaker briefing agenda within time budget", AgendaIn, AgendaOut,
           load_agenda, run_agenda, on_events=ALL_EVENTS),
    Helper("pod7.render", 7, "Hash briefing text and cache TTS metadata", RenderIn, RenderOut,
           load_render, run_render, apply=apply_render),
    Helper("pod7.session", 7, "Manage single-speaker turn-taking, barge-in, and resume", SessionIn, SessionOut,
           load_session, run_session),
    Helper("pod7.transcript", 7, "Archive transcripts with bounded retention limits", TranscriptIn, TranscriptOut,
           load_transcript, run_transcript),
]
