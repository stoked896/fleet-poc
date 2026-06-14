"""telemetry hypertable, derived-state tables, continuous aggregate

Revision ID: a1b2c3d4e5f6
Revises: 25c57bb4b045
Create Date: 2026-06-14 00:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: str | None = "25c57bb4b045"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

vehicle_status = postgresql.ENUM(
    "moving", "idle", "charging", "faulted", name="vehicle_status", create_type=False
)
mission_status = postgresql.ENUM(
    "active", "completed", "cancelled", name="mission_status", create_type=False
)
anomaly_type = postgresql.ENUM(
    "overspeed", "battery_drop", "low_battery", "error_code", name="anomaly_type", create_type=False
)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS timescaledb")

    bind = op.get_bind()
    vehicle_status.create(bind, checkfirst=True)
    mission_status.create(bind, checkfirst=True)
    anomaly_type.create(bind, checkfirst=True)

    op.add_column("vehicles", sa.Column("external_id", sa.String(length=255), nullable=True))
    op.create_unique_constraint("uq_vehicles_external_id", "vehicles", ["external_id"])

    op.create_table(
        "zones",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("entry_count", sa.Integer(), server_default="0", nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )

    op.create_table(
        "missions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("vehicle_id", sa.Uuid(), nullable=False),
        sa.Column("status", mission_status, nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["vehicle_id"], ["vehicles.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_active_mission_per_vehicle",
        "missions",
        ["vehicle_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )

    op.create_table(
        "maintenance",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("vehicle_id", sa.Uuid(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["vehicle_id"], ["vehicles.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_active_maintenance_per_vehicle",
        "maintenance",
        ["vehicle_id"],
        unique=True,
        postgresql_where=sa.text("active"),
    )

    op.create_table(
        "telemetry",
        sa.Column("vehicle_id", sa.Uuid(), nullable=False),
        sa.Column("timestamp", sa.BigInteger(), nullable=False),  # epoch milliseconds
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lon", sa.Float(), nullable=False),
        sa.Column("battery_pct", sa.Integer(), nullable=False),
        sa.Column("speed_mps", sa.Float(), nullable=False),
        sa.Column("status", vehicle_status, nullable=False),
        sa.Column("error_codes", sa.JSON(), nullable=False),
        sa.Column("zone_entered", sa.String(length=255), nullable=True),
        sa.ForeignKeyConstraint(["vehicle_id"], ["vehicles.id"]),
        sa.PrimaryKeyConstraint("vehicle_id", "timestamp"),
    )
    # Hypertable on an integer (epoch-ms) time column: chunk interval must be given
    # explicitly (7 days in ms). Then a hash space dimension on vehicle_id.
    op.execute("SELECT create_hypertable('telemetry', by_range('timestamp', 604800000))")
    op.execute("SELECT add_dimension('telemetry', by_hash('vehicle_id', 4))")
    # Integer time columns need a "now" function for continuous-aggregate policies.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION telemetry_now_ms() RETURNS BIGINT
        LANGUAGE SQL STABLE AS $$ SELECT (EXTRACT(EPOCH FROM now()) * 1000)::BIGINT $$
        """
    )
    op.execute("SELECT set_integer_now_func('telemetry', 'telemetry_now_ms')")

    op.create_table(
        "vehicle_latest_state",
        sa.Column("vehicle_id", sa.Uuid(), nullable=False),
        sa.Column("last_ts", sa.BigInteger(), nullable=False),  # epoch milliseconds
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lon", sa.Float(), nullable=False),
        sa.Column("battery_pct", sa.Integer(), nullable=False),
        sa.Column("speed_mps", sa.Float(), nullable=False),
        sa.Column("status", vehicle_status, nullable=False),
        sa.Column("current_zone_id", sa.Uuid(), nullable=True),
        sa.Column("active_mission_id", sa.Uuid(), nullable=True),
        sa.Column("active_maintenance_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(["vehicle_id"], ["vehicles.id"]),
        sa.ForeignKeyConstraint(["current_zone_id"], ["zones.id"]),
        sa.ForeignKeyConstraint(["active_mission_id"], ["missions.id"]),
        sa.ForeignKeyConstraint(["active_maintenance_id"], ["maintenance.id"]),
        sa.PrimaryKeyConstraint("vehicle_id"),
    )
    op.create_index(
        "ix_latest_state_zone", "vehicle_latest_state", ["current_zone_id"]
    )

    op.create_table(
        "anomalies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("vehicle_id", sa.Uuid(), nullable=False),
        sa.Column("type", anomaly_type, nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("detail", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["vehicle_id"], ["vehicles.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_anomalies_vehicle", "anomalies", ["vehicle_id", "timestamp"])

    # Per-vehicle 1-minute continuous aggregate (cannot run inside a transaction;
    # env.py runs online migrations in AUTOCOMMIT).
    op.execute(
        """
        CREATE MATERIALIZED VIEW telemetry_1min
        WITH (timescaledb.continuous) AS
        SELECT
            vehicle_id,
            time_bucket(60000, timestamp) AS bucket,
            avg(battery_pct) AS avg_battery,
            min(battery_pct) AS min_battery,
            avg(speed_mps) AS avg_speed,
            max(speed_mps) AS max_speed,
            count(*) AS sample_count
        FROM telemetry
        GROUP BY vehicle_id, bucket
        WITH NO DATA
        """
    )
    op.execute(
        """
        SELECT add_continuous_aggregate_policy('telemetry_1min',
            start_offset => 3600000,
            end_offset => 60000,
            schedule_interval => INTERVAL '1 minute')
        """
    )


def downgrade() -> None:
    op.execute("DROP MATERIALIZED VIEW IF EXISTS telemetry_1min")
    op.drop_index("ix_anomalies_vehicle", table_name="anomalies")
    op.drop_table("anomalies")
    op.drop_index("ix_latest_state_zone", table_name="vehicle_latest_state")
    op.drop_table("vehicle_latest_state")
    op.drop_table("telemetry")
    op.execute("DROP FUNCTION IF EXISTS telemetry_now_ms()")
    op.drop_index("uq_active_maintenance_per_vehicle", table_name="maintenance")
    op.drop_table("maintenance")
    op.drop_index("uq_active_mission_per_vehicle", table_name="missions")
    op.drop_table("missions")
    op.drop_table("zones")
    op.drop_constraint("uq_vehicles_external_id", "vehicles", type_="unique")
    op.drop_column("vehicles", "external_id")

    bind = op.get_bind()
    anomaly_type.drop(bind, checkfirst=True)
    mission_status.drop(bind, checkfirst=True)
    vehicle_status.drop(bind, checkfirst=True)
