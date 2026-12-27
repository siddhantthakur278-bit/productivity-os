import os
from dataclasses import dataclass, field


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


@dataclass
class Settings:
    database_url: str = field(default_factory=lambda: os.environ.get("DATABASE_URL", "sqlite:///./productivity.db"))
    api_token: str = field(default_factory=lambda: os.environ.get("API_TOKEN", ""))
    timezone: str = field(default_factory=lambda: os.environ.get("TIMEZONE", "Asia/Kolkata"))
    worker_concurrency: int = field(default_factory=lambda: _int("WORKER_CONCURRENCY", 4))
    memory_high_percent: int = field(default_factory=lambda: _int("MEMORY_HIGH_PERCENT", 85))
    lease_seconds: int = field(default_factory=lambda: _int("LEASE_SECONDS", 30))
    poll_seconds: float = field(default_factory=lambda: float(os.environ.get("POLL_SECONDS", "1")))
    sleep_start: str = field(default_factory=lambda: os.environ.get("SLEEP_START", "23:00"))
    sleep_end: str = field(default_factory=lambda: os.environ.get("SLEEP_END", "07:00"))
    log_retention_days: int = field(default_factory=lambda: _int("LOG_RETENTION_DAYS", 30))
    daily_llm_budget_usd: float = field(default_factory=lambda: float(os.environ.get("DAILY_LLM_BUDGET_USD", "0.50")))
    monthly_llm_budget_usd: float = field(default_factory=lambda: float(os.environ.get("MONTHLY_LLM_BUDGET_USD", "15.0")))
    github_username: str = field(default_factory=lambda: os.environ.get("GITHUB_USERNAME", ""))
    github_token: str = field(default_factory=lambda: os.environ.get("GITHUB_TOKEN", ""))
    codeforces_handle: str = field(default_factory=lambda: os.environ.get("CODEFORCES_HANDLE", ""))
    google_client_id: str = field(default_factory=lambda: os.environ.get("GOOGLE_CLIENT_ID", ""))
    google_client_secret: str = field(default_factory=lambda: os.environ.get("GOOGLE_CLIENT_SECRET", ""))
    google_refresh_token: str = field(default_factory=lambda: os.environ.get("GOOGLE_REFRESH_TOKEN", ""))
    google_redirect_uri: str = field(
        default_factory=lambda: os.environ.get("GOOGLE_REDIRECT_URI", "http://127.0.0.1:8000/oauth/google/callback")
    )
    gemini_api_key: str = field(default_factory=lambda: os.environ.get("GEMINI_API_KEY", ""))
    gemini_model: str = field(default_factory=lambda: os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite"))
    gemini_input_cost_per_mtok: float = field(
        default_factory=lambda: float(os.environ.get("GEMINI_INPUT_COST_PER_MTOK", "0.30"))
    )
    gemini_output_cost_per_mtok: float = field(
        default_factory=lambda: float(os.environ.get("GEMINI_OUTPUT_COST_PER_MTOK", "2.50"))
    )
    discord_webhook_url: str = field(default_factory=lambda: os.environ.get("DISCORD_WEBHOOK_URL", ""))
    telegram_bot_token: str = field(default_factory=lambda: os.environ.get("TELEGRAM_BOT_TOKEN", ""))
    telegram_chat_id: str = field(default_factory=lambda: os.environ.get("TELEGRAM_CHAT_ID", ""))


settings = Settings()
