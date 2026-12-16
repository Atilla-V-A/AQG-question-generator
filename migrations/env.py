from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, text

from app.config import get_settings

# The app sets configure_logger=False so migrations at startup don't override its logging setup.
if context.config.config_file_name is not None and context.config.attributes.get("configure_logger", True):
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)

CREATE_DATABASE_IF_MISSING = text("""
DECLARE @name SYSNAME = :name;
IF DB_ID(@name) IS NULL
BEGIN
    DECLARE @sql NVARCHAR(MAX) = N'CREATE DATABASE ' + QUOTENAME(@name);
    EXEC (@sql);
END
""")


def ensure_database() -> None:
    settings = get_settings()
    engine = create_engine(settings.database_url("master"), isolation_level="AUTOCOMMIT")
    with engine.connect() as connection:
        connection.execute(CREATE_DATABASE_IF_MISSING, {"name": settings.mssql_database})
    engine.dispose()


def run_migrations() -> None:
    ensure_database()
    engine = create_engine(get_settings().database_url())
    with engine.connect() as connection:
        context.configure(connection=connection, transaction_per_migration=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    raise RuntimeError("Offline (SQL script) mode is not supported; run migrations against a live database.")

run_migrations()
