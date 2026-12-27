"""Pod 10: Personal Finance and Expense Tracker (tier 5, CSV import only; no payment access)."""
import csv
import io
from datetime import date

from pydantic import BaseModel, Field

from ..registry import Helper, LeadConfig
from ..schemas import sha256

LEAD = LeadConfig(
    id="pod10.lead",
    pod_id=10,
    pod_name="Personal Finance and Expense Tracker",
    tier=5,
    responsibilities=("CSV import", "rule-based categorisation", "budget monitoring", "subscription detection"),
    system_prompt="Analyze imported ledger entries strictly deterministically. Never access payment credentials.",
    permitted_tools=("db.ledger_entries",),
    permissions=("read:finance", "write:finance"),
    voice_id="voice-pod10",
    briefing_cadence="weekly",
)

_CATEGORY_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("food", ("cafe", "restaurant", "swiggy", "zomato", "coffee", "grocery")),
    ("transport", ("uber", "ola", "metro", "fuel", "flight", "train")),
    ("cloud", ("aws", "gcp", "hetzner", "openai", "anthropic", "vercel")),
    ("subscriptions", ("netflix", "spotify", "github", "youtube", "icloud")),
)


class ImportIn(BaseModel):
    csv_text: str = ""


class ParsedEntry(BaseModel):
    source_hash: str
    spent_on: str
    description: str
    amount: float
    currency: str = "INR"


class ImportOut(BaseModel):
    entries: list[ParsedEntry]
    duplicates_dropped: int


def load_import(s, params, now):
    return ImportIn(csv_text=str(params.get("csv_text", "")))


def run_import(d: ImportIn) -> ImportOut:
    seen: set[str] = set()
    entries: list[ParsedEntry] = []
    dropped = 0
    reader = csv.DictReader(io.StringIO(d.csv_text.strip()))
    for row in reader:
        spent_on = str(row.get("date", date.today().isoformat())).strip()
        desc = str(row.get("description", "")).strip()
        try:
            amount = round(float(row.get("amount", 0)), 2)
        except ValueError:
            continue
        currency = str(row.get("currency", "INR")).strip().upper()[:3] or "INR"
        digest = sha256(spent_on, desc.lower(), amount, currency)
        if digest in seen:
            dropped += 1
            continue
        seen.add(digest)
        entries.append(ParsedEntry(source_hash=digest, spent_on=spent_on, description=desc,
                                   amount=amount, currency=currency))
    return ImportOut(entries=entries, duplicates_dropped=dropped)


class CategoriseIn(BaseModel):
    entries: list[dict] = Field(default_factory=list)


class CategorisedEntry(BaseModel):
    description: str
    amount: float
    category: str


class CategoriseOut(BaseModel):
    entries: list[CategorisedEntry]


def load_categorise(s, params, now):
    return CategoriseIn(entries=params.get("entries", []))


def run_categorise(d: CategoriseIn) -> CategoriseOut:
    out: list[CategorisedEntry] = []
    for e in d.entries:
        desc = str(e.get("description", ""))
        low = desc.lower()
        cat = "other"
        for name, kws in _CATEGORY_RULES:
            if any(k in low for k in kws):
                cat = name
                break
        out.append(CategorisedEntry(description=desc, amount=float(e.get("amount", 0)), category=cat))
    return CategoriseOut(entries=out)


class BudgetIn(BaseModel):
    spent_by_category: dict[str, float] = Field(default_factory=dict)
    limits_by_category: dict[str, float] = Field(default_factory=dict)


class BudgetOut(BaseModel):
    over_budget: list[str]
    total_spent: float


def load_budget(s, params, now):
    return BudgetIn(
        spent_by_category=params.get("spent_by_category", {}),
        limits_by_category=params.get("limits_by_category", {}),
    )


def run_budget(d: BudgetIn) -> BudgetOut:
    over = [
        cat for cat, spent in sorted(d.spent_by_category.items())
        if cat in d.limits_by_category and float(spent) > float(d.limits_by_category[cat])
    ]
    return BudgetOut(over_budget=over, total_spent=round(sum(float(v) for v in d.spent_by_category.values()), 2))


class SubsIn(BaseModel):
    entries: list[dict] = Field(default_factory=list)  # [{description, amount}]


class SubsOut(BaseModel):
    recurring: list[str]


def load_subscriptions(s, params, now):
    return SubsIn(entries=params.get("entries", []))


def run_subscriptions(d: SubsIn) -> SubsOut:
    counts: dict[str, int] = {}
    for e in d.entries:
        key = str(e.get("description", "")).strip().lower()
        if key:
            counts[key] = counts.get(key, 0) + 1
    return SubsOut(recurring=sorted(k for k, v in counts.items() if v >= 2))


HELPERS = [
    Helper("pod10.import", 10, "Parse and deduplicate CSV ledger statements", ImportIn, ImportOut,
           load_import, run_import),
    Helper("pod10.categorise", 10, "Apply deterministic category rules to expenses", CategoriseIn, CategoriseOut,
           load_categorise, run_categorise),
    Helper("pod10.budget", 10, "Compare category spend against monthly limits", BudgetIn, BudgetOut,
           load_budget, run_budget, every_minutes=1440),
    Helper("pod10.subscriptions", 10, "Detect recurring charges across statements", SubsIn, SubsOut,
           load_subscriptions, run_subscriptions, every_minutes=10080),
]
