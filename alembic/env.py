from alembic import context

from app import models  # noqa: F401  (registers tables)
from app.config import Settings
from app.db import Base, Database

db = Database(Settings().database_url)
with db.engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
    connection.commit()
