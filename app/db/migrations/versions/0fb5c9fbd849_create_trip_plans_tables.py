"""create trip plans tables

Revision ID: 0fb5c9fbd849
Revises:
Create Date: 2026-11-28 16:45:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0fb5c9fbd849"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "road_nodes",
        sa.Column("node_id", sa.BigInteger(), nullable=False),
        sa.Column("longitude", sa.Numeric(), nullable=False),
        sa.Column("latitude", sa.Numeric(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("road_nodes_pkey")),
        sa.UniqueConstraint("node_id", name=op.f("road_nodes_node_id_key")),
    )
    op.create_table(
        "routes",
        sa.Column("route_id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("routes_pkey")),
    )
    op.create_index(
        op.f("routes_route_id_idx"),
        "routes",
        ["route_id"],
        unique=True,
    )
    op.create_table(
        "stops",
        sa.Column("stop_id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("longitude", sa.Numeric(), nullable=False),
        sa.Column("latitude", sa.Numeric(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("stops_pkey")),
    )
    op.create_index(
        op.f("stops_stop_id_idx"),
        "stops",
        ["stop_id"],
        unique=True,
    )
    op.create_table(
        "directions",
        sa.Column("direction_id", sa.String(), nullable=False),
        sa.Column("route_id", sa.String(), nullable=False),
        sa.Column("plan_version", sa.String(), nullable=False),
        sa.Column("from_stop_name", sa.String(), nullable=False),
        sa.Column("to_stop_name", sa.String(), nullable=False),
        sa.Column("timezone", sa.String(), nullable=False),
        sa.Column(
            "geometry",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["route_id"],
            ["routes.route_id"],
            name=op.f("directions_route_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("directions_pkey")),
    )
    op.create_index(
        op.f("directions_direction_id_idx"),
        "directions",
        ["direction_id"],
        unique=True,
    )
    op.create_index(
        op.f("directions_route_id_idx"),
        "directions",
        ["route_id"],
        unique=False,
    )
    op.create_table(
        "road_edges",
        sa.Column("edge_id", sa.String(), nullable=False),
        sa.Column("direction_id", sa.String(), nullable=False),
        sa.Column("way_id", sa.BigInteger(), nullable=False),
        sa.Column("from_node_id", sa.BigInteger(), nullable=False),
        sa.Column("to_node_id", sa.BigInteger(), nullable=False),
        sa.Column("highway", sa.String(), nullable=False),
        sa.Column(
            "geometry",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("on_plan", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["direction_id"],
            ["directions.direction_id"],
            name=op.f("road_edges_direction_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["from_node_id"],
            ["road_nodes.node_id"],
            name=op.f("road_edges_from_node_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["to_node_id"],
            ["road_nodes.node_id"],
            name=op.f("road_edges_to_node_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("road_edges_pkey")),
        sa.UniqueConstraint(
            "direction_id",
            "way_id",
            "from_node_id",
            name=op.f("road_edges_direction_id_key"),
        ),
        sa.UniqueConstraint("edge_id", name=op.f("road_edges_edge_id_key")),
    )
    op.create_index(
        op.f("road_edges_direction_id_idx"),
        "road_edges",
        ["direction_id"],
        unique=False,
    )
    op.create_table(
        "trips",
        sa.Column("trip_id", sa.String(), nullable=False),
        sa.Column("direction_id", sa.String(), nullable=False),
        sa.Column("departure_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["direction_id"],
            ["directions.direction_id"],
            name=op.f("trips_direction_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("trips_pkey")),
    )
    op.create_index(
        op.f("trips_direction_id_idx"),
        "trips",
        ["direction_id"],
        unique=False,
    )
    op.create_index(
        op.f("trips_trip_id_idx"),
        "trips",
        ["trip_id"],
        unique=True,
    )
    op.create_table(
        "visits",
        sa.Column("direction_id", sa.String(), nullable=False),
        sa.Column("visit_id", sa.String(), nullable=False),
        sa.Column("stop_id", sa.String(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "position > 0",
            name=op.f("visits_positive_position_check"),
        ),
        sa.ForeignKeyConstraint(
            ["direction_id"],
            ["directions.direction_id"],
            name=op.f("visits_direction_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["stop_id"],
            ["stops.stop_id"],
            name=op.f("visits_stop_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("visits_pkey")),
        sa.UniqueConstraint(
            "direction_id",
            "position",
            name=op.f("visits_direction_id_key"),
        ),
        sa.UniqueConstraint("visit_id", name=op.f("visits_visit_id_key")),
    )
    op.create_index(
        op.f("visits_direction_id_idx"),
        "visits",
        ["direction_id"],
        unique=False,
    )
    op.create_index(
        op.f("visits_stop_id_idx"),
        "visits",
        ["stop_id"],
        unique=False,
    )
    op.create_table(
        "schedule_entries",
        sa.Column("trip_id", sa.String(), nullable=False),
        sa.Column("visit_id", sa.String(), nullable=False),
        sa.Column("event", sa.String(), nullable=False),
        sa.Column("planned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "event IN ('departure', 'arrival')",
            name=op.f("schedule_entries_known_event_check"),
        ),
        sa.CheckConstraint(
            "source IN ('published', 'estimated')",
            name=op.f("schedule_entries_known_source_check"),
        ),
        sa.ForeignKeyConstraint(
            ["trip_id"],
            ["trips.trip_id"],
            name=op.f("schedule_entries_trip_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["visit_id"],
            ["visits.visit_id"],
            name=op.f("schedule_entries_visit_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("schedule_entries_pkey")),
        sa.UniqueConstraint(
            "trip_id",
            "visit_id",
            name=op.f("schedule_entries_trip_id_key"),
        ),
    )
    op.create_index(
        op.f("schedule_entries_trip_id_idx"),
        "schedule_entries",
        ["trip_id"],
        unique=False,
    )
    op.create_index(
        op.f("schedule_entries_visit_id_idx"),
        "schedule_entries",
        ["visit_id"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        op.f("schedule_entries_visit_id_idx"),
        table_name="schedule_entries",
    )
    op.drop_index(
        op.f("schedule_entries_trip_id_idx"),
        table_name="schedule_entries",
    )
    op.drop_table("schedule_entries")
    op.drop_index(op.f("visits_stop_id_idx"), table_name="visits")
    op.drop_index(op.f("visits_direction_id_idx"), table_name="visits")
    op.drop_table("visits")
    op.drop_index(op.f("trips_trip_id_idx"), table_name="trips")
    op.drop_index(op.f("trips_direction_id_idx"), table_name="trips")
    op.drop_table("trips")
    op.drop_index(op.f("road_edges_direction_id_idx"), table_name="road_edges")
    op.drop_table("road_edges")
    op.drop_index(op.f("directions_route_id_idx"), table_name="directions")
    op.drop_index(op.f("directions_direction_id_idx"), table_name="directions")
    op.drop_table("directions")
    op.drop_index(op.f("stops_stop_id_idx"), table_name="stops")
    op.drop_table("stops")
    op.drop_index(op.f("routes_route_id_idx"), table_name="routes")
    op.drop_table("routes")
    op.drop_table("road_nodes")
