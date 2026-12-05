"""Add vehicle live telemetry state, components, and DTC lifecycle.

Revision ID: c2d4f7a910ab
Revises: 84b1d6aad5a2
Create Date: 2026-10-30
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "c2d4f7a910ab"
down_revision: Union[str, Sequence[str], None] = "84b1d6aad5a2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("vehicles", sa.Column("revision", sa.String(length=30), nullable=True))
    op.add_column("vehicles", sa.Column("firmware", sa.String(length=50), nullable=True))
    op.add_column("vehicles", sa.Column("battery_config", sa.String(length=30), nullable=True))
    op.add_column("vehicles", sa.Column("motor_type", sa.String(length=80), nullable=True))
    op.create_index(
        "ix_telemetry_logs_vehicle_timestamp",
        "telemetry_logs",
        ["vehicle_id", "timestamp"],
        unique=False,
    )
    op.create_table(
        "vehicle_states",
        sa.Column("vehicle_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("packets_received", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("packets_dropped", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_sequence", sa.Integer(), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("first_seen_session_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ingest_rate_hz", sa.Float(), nullable=True),
        sa.Column("jitter_ms", sa.Float(), nullable=True),
        sa.Column("previous_interval_s", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(["vehicle_id"], ["vehicles.vehicle_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("vehicle_id"),
    )
    op.create_table(
        "vehicle_components",
        sa.Column("vehicle_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("component_id", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("component_type", sa.String(length=50), nullable=False),
        sa.Column("thermal_max_c", sa.Float(), nullable=True),
        sa.Column("disassembly_steps", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("torque_nm", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(["vehicle_id"], ["vehicles.vehicle_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("vehicle_id", "component_id"),
    )
    op.create_table(
        "dtc_records",
        sa.Column("dtc_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("vehicle_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False, server_default="ADVISORY"),
        sa.Column("source", sa.String(length=80), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("component_id", sa.String(length=50), nullable=True),
        sa.Column("first_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.ForeignKeyConstraint(["vehicle_id"], ["vehicles.vehicle_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("dtc_id"),
    )
    op.create_index("ix_dtc_records_vehicle_id", "dtc_records", ["vehicle_id"], unique=False)
    op.create_index("ix_dtc_records_active", "dtc_records", ["active"], unique=False)
    op.create_index("ix_dtc_records_vehicle_active", "dtc_records", ["vehicle_id", "active"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_dtc_records_vehicle_active", table_name="dtc_records")
    op.drop_index("ix_dtc_records_active", table_name="dtc_records")
    op.drop_index("ix_dtc_records_vehicle_id", table_name="dtc_records")
    op.drop_table("dtc_records")
    op.drop_table("vehicle_components")
    op.drop_table("vehicle_states")
    op.drop_index("ix_telemetry_logs_vehicle_timestamp", table_name="telemetry_logs")
    op.drop_column("vehicles", "motor_type")
    op.drop_column("vehicles", "battery_config")
    op.drop_column("vehicles", "firmware")
    op.drop_column("vehicles", "revision")
