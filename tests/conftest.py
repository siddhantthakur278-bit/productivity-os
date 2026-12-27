import os

import pytest

from app.config import Settings
from app.db import Base, Database
from app.pods import build_registry

# Runs on SQLite always, and on PostgreSQL too when TEST_POSTGRES_URL points at a disposable database.
URLS = ["sqlite"] + (["postgres"] if os.environ.get("TEST_POSTGRES_URL") else [])


@pytest.fixture(params=URLS)
def cfg(request, tmp_path):
    url = f"sqlite:///{tmp_path}/t.db" if request.param == "sqlite" else os.environ["TEST_POSTGRES_URL"]
    return Settings(database_url=url, api_token="test-token-0123456789", worker_concurrency=4,
                    memory_high_percent=101, poll_seconds=0.05, lease_seconds=30)


@pytest.fixture
def db(cfg, reg):
    database = Database(cfg.database_url)
    Base.metadata.drop_all(database.engine)
    Base.metadata.create_all(database.engine)
    with database.session() as s:
        reg.sync(s)
    yield database
    database.engine.dispose()


@pytest.fixture
def reg():
    return build_registry()
