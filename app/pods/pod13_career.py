"""Pod 13: Resume, Portfolio and Interview Prep (tier 4, grounded in verified facts)."""
from pydantic import BaseModel, Field

from ..registry import Helper, LeadConfig
from ..schemas import EventType

LEAD = LeadConfig(
    id="pod13.lead",
    pod_id=13,
    pod_name="Resume, Portfolio and Interview Prep",
    tier=4,
    responsibilities=("resume tailoring", "portfolio gap check", "interview prep plan", "mock answer evaluation"),
    system_prompt="Prepare resume bullets and interview feedback strictly from verified facts.",
    permitted_tools=("db.tasks", "db.repo_health"),
    permissions=("read:career",),
    voice_id="voice-pod13",
    briefing_cadence="event_only",
)


class ResumeIn(BaseModel):
    role: str = ""
    keywords: list[str] = Field(default_factory=list)
    facts: list[str] = Field(default_factory=list)


class ResumeOut(BaseModel):
    selected_bullets: list[str]


def load_resume(s, params, now):
    return ResumeIn(
        role=str(params.get("role", "")),
        keywords=[str(k).lower() for k in params.get("keywords", [])],
        facts=[str(f) for f in params.get("facts", [])],
    )


def run_resume(d: ResumeIn) -> ResumeOut:
    scored = sorted(
        d.facts,
        key=lambda f: (-sum(f.lower().count(k) for k in d.keywords), f),
    )
    return ResumeOut(selected_bullets=scored[:8])


class PortfolioIn(BaseModel):
    github_repos: list[str] = Field(default_factory=list)
    portfolio_repos: list[str] = Field(default_factory=list)


class PortfolioOut(BaseModel):
    missing_from_portfolio: list[str]


def load_portfolio(s, params, now):
    return PortfolioIn(
        github_repos=[str(r) for r in params.get("github_repos", [])],
        portfolio_repos=[str(r) for r in params.get("portfolio_repos", [])],
    )


def run_portfolio(d: PortfolioIn) -> PortfolioOut:
    have = {r.lower() for r in d.portfolio_repos}
    missing = sorted(r for r in d.github_repos if r.lower() not in have)
    return PortfolioOut(missing_from_portfolio=missing)


class PrepIn(BaseModel):
    company: str = ""
    topics: list[str] = Field(default_factory=list)


class PrepOut(BaseModel):
    checklist: list[str]


def load_prep(s, params, now):
    return PrepIn(
        company=str(params.get("company", "target company")),
        topics=[str(t) for t in params.get("topics", ["DSA", "system design", "projects"])],
    )


def run_prep(d: PrepIn) -> PrepOut:
    return PrepOut(checklist=[f"Review {t} examples for {d.company}." for t in d.topics])


class EvaluateIn(BaseModel):
    answer: str = ""
    expected_keywords: list[str] = Field(default_factory=list)


class EvaluateOut(BaseModel):
    word_count: int
    coverage_percent: float
    missing_keywords: list[str]


def load_evaluate(s, params, now):
    return EvaluateIn(
        answer=str(params.get("answer", "")),
        expected_keywords=[str(k).lower() for k in params.get("expected_keywords", [])],
    )


def run_evaluate(d: EvaluateIn) -> EvaluateOut:
    low = d.answer.lower()
    missing = [k for k in d.expected_keywords if k not in low]
    hit_ratio = ((len(d.expected_keywords) - len(missing)) / len(d.expected_keywords) * 100.0) if d.expected_keywords else 100.0
    return EvaluateOut(
        word_count=len(d.answer.split()),
        coverage_percent=round(hit_ratio, 1),
        missing_keywords=missing,
    )


HELPERS = [
    Helper("pod13.resume", 13, "Select verified resume bullets matching role keywords", ResumeIn, ResumeOut,
           load_resume, run_resume),
    Helper("pod13.portfolio", 13, "Find GitHub projects missing from portfolio", PortfolioIn, PortfolioOut,
           load_portfolio, run_portfolio, every_minutes=10080),
    Helper("pod13.prep", 13, "Build interview preparation checklist on INTERVIEW_DETECTED", PrepIn, PrepOut,
           load_prep, run_prep, on_events=(EventType.INTERVIEW_DETECTED,)),
    Helper("pod13.evaluate", 13, "Score mock interview answers against expected concepts", EvaluateIn, EvaluateOut,
           load_evaluate, run_evaluate),
]
