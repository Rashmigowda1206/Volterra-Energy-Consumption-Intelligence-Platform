"""Initial VOLTERRA schema with TimescaleDB hypertable support

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core.database import Base
import app.models  # noqa: F401

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    Base.metadata.create_all(bind=bind)

    if dialect == "postgresql":
        # Convert high-volume time-series tables to TimescaleDB hypertables if extension is available
        has_timescaledb = bind.execute(
            sa.text("SELECT 1 FROM pg_extension WHERE extname = 'timescaledb'")
        ).fetchone()
        if has_timescaledb:
            bind.execute(sa.text("ALTER TABLE device_readings DROP CONSTRAINT IF EXISTS device_readings_pkey"))
            bind.execute(sa.text("ALTER TABLE device_readings ADD PRIMARY KEY (id, recorded_at)"))
            bind.execute(
                sa.text("SELECT create_hypertable('device_readings', 'recorded_at', if_not_exists => TRUE)")
            )

            bind.execute(sa.text("ALTER TABLE energy_consumption DROP CONSTRAINT IF EXISTS energy_consumption_pkey"))
            bind.execute(sa.text("ALTER TABLE energy_consumption ADD PRIMARY KEY (id, period_start)"))
            bind.execute(
                sa.text("SELECT create_hypertable('energy_consumption', 'period_start', if_not_exists => TRUE)")
            )


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
