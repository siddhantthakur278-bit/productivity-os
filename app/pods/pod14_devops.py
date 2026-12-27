"""Pod 14: Code Quality, DevOps and Repo Guardian (tier 3, secret scanning & CI alerts)."""
import re

from pydantic import BaseModel, Field

from ..registry import Helper, LeadConfig
from ..schemas import EventType, NewEvent, sha256

LEAD = LeadConfig(
    id="pod14.lead",
    pod_id=14,
    pod_name="Code Quality, DevOps and Repo Guardian",
    tier=3,
    responsibilities=("CI failure monitoring", "secret scanning", "dependency audit", "code quality metrics"),
    system_prompt="Report CI failures, secret findings, and dependency vulnerabilities accurately.",
    permitted_tools=("github.read", "db.repo_health"),
    permissions=("read:github", "write:repo_health"),
    voice_id="voice-pod14",
    briefing_cadence="3x_weekly",
)

_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("github_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("github_classic", re.compile(r"\bghp_[A-Za-z0-9]{20,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)


class CIIn(BaseModel):
    repo: str = ""
    commit_sha: str = ""
    conclusion: str = "success"  # success | failure | cancelled


class CIOut(BaseModel):
    repo: str
    commit_sha: str
    failed: bool


def load_ci(s, params, now):
    return CIIn(
        repo=str(params.get("repo", "")),
        commit_sha=str(params.get("commit_sha", "")),
        conclusion=str(params.get("conclusion", "success")),
    )


def run_ci(d: CIIn) -> CIOut:
    return CIOut(repo=d.repo, commit_sha=d.commit_sha, failed=d.conclusion.lower() == "failure")


def emit_ci(out: CIOut) -> list[NewEvent]:
    if not out.failed:
        return []
    return [NewEvent(
        event_type=EventType.BUILD_FAILED,
        source_pod=14,
        target_pods=[7, 16],
        priority="high",
        payload={"repo": out.repo, "commit_sha": out.commit_sha},
        dedupe=f"ci:{out.repo}:{out.commit_sha}",
    )]


class SecretsIn(BaseModel):
    repo: str = ""
    ref: str = ""
    diff_text: str = ""


class SecretsOut(BaseModel):
    repo: str
    ref: str
    findings: list[str]  # pattern names only; never echoes secret values!


def load_secrets(s, params, now):
    return SecretsIn(
        repo=str(params.get("repo", "")),
        ref=str(params.get("ref", "")),
        diff_text=str(params.get("diff_text", "")),
    )


def run_secrets(d: SecretsIn) -> SecretsOut:
    findings = [name for name, pat in _SECRET_PATTERNS if pat.search(d.diff_text)]
    return SecretsOut(repo=d.repo, ref=d.ref, findings=findings)


def emit_secrets(out: SecretsOut) -> list[NewEvent]:
    if not out.findings:
        return []
    return [NewEvent(
        event_type=EventType.SECRET_LEAKED,
        source_pod=14,
        target_pods=[7, 17],
        priority="critical",
        payload={"repo": out.repo, "ref": out.ref, "kinds": out.findings},
        dedupe=sha256("secret", out.repo, out.ref, out.findings),
    )]


class DepsIn(BaseModel):
    vulnerabilities: list[dict] = Field(default_factory=list)


class DepsOut(BaseModel):
    high_count: int
    total_count: int


def load_deps(s, params, now):
    return DepsIn(vulnerabilities=params.get("vulnerabilities", []))


def run_deps(d: DepsIn) -> DepsOut:
    high = sum(1 for v in d.vulnerabilities if str(v.get("severity", "")).lower() in ("high", "critical"))
    return DepsOut(high_count=high, total_count=len(d.vulnerabilities))


class QualityIn(BaseModel):
    lint_errors: int = 0
    test_passed: int = 0
    test_failed: int = 0


class QualityOut(QualityIn):
    score: float


def load_quality(s, params, now):
    return QualityIn(
        lint_errors=max(0, int(params.get("lint_errors", 0))),
        test_passed=max(0, int(params.get("test_passed", 0))),
        test_failed=max(0, int(params.get("test_failed", 0))),
    )


def run_quality(d: QualityIn) -> QualityOut:
    total = d.test_passed + d.test_failed
    pass_rate = (d.test_passed / total * 100.0) if total else 100.0
    score = max(0.0, round(pass_rate - min(d.lint_errors * 2.0, 50.0), 1))
    return QualityOut(**d.model_dump(), score=score)


HELPERS = [
    Helper("pod14.ci", 14, "Detect failed CI builds and emit BUILD_FAILED", CIIn, CIOut,
           load_ci, run_ci, emit=emit_ci, priority=2),
    Helper("pod14.secrets", 14, "Pattern scan diffs for secrets without echoing values", SecretsIn, SecretsOut,
           load_secrets, run_secrets, emit=emit_secrets, priority=0),
    Helper("pod14.dependencies", 14, "Count vulnerable dependencies by severity", DepsIn, DepsOut,
           load_deps, run_deps, every_minutes=1440),
    Helper("pod14.quality", 14, "Summarize lint errors and test pass rate", QualityIn, QualityOut,
           load_quality, run_quality, every_minutes=10080),
]
