from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

from test.trium.conftest import TEST_DB_URL, alembic_config, requires_db, reset_schema
from trium.db import Base


@requires_db
def test_migrations_match_models_and_round_trip():
    reset_schema(TEST_DB_URL)
    cfg = alembic_config(TEST_DB_URL)
    command.upgrade(cfg, "head")

    engine = create_engine(TEST_DB_URL)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
    assert diff == [], f"models and migrations differ: {diff}"

    tables = set(inspect(engine).get_table_names())
    assert {"users", "blobs", "media_assets", "projects", "project_revisions", "jobs"} <= tables

    command.downgrade(cfg, "base")
    with engine.connect() as conn:
        assert set(inspect(conn).get_table_names()) == {"alembic_version"}
        enum_count = conn.execute(text("SELECT count(*) FROM pg_type WHERE typtype = 'e'")).scalar()
    assert enum_count == 0

    command.upgrade(cfg, "head")
    engine.dispose()
