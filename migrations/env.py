from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from vifin.schema import metadata
from vifin.settings import database_url

url = database_url(admin=True)

if context.is_offline_mode():
    context.configure(url=url, target_metadata=metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url, poolclass=NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=metadata)
        with context.begin_transaction():
            context.run_migrations()
