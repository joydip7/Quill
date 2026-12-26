from alembic import context
from sqlalchemy import create_engine, pool

from quill.db import models  # noqa: F401  (registers the tables)
from quill.db.base import Base

engine = create_engine(context.config.attributes["url"], poolclass=pool.NullPool)
with engine.connect() as connection:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        render_as_batch=engine.dialect.name == "sqlite",
        user_module_prefix="quill.db.base.",
    )
    with context.begin_transaction():
        context.run_migrations()
