from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.mixins import TimestampMixin
from app.db.models import Base


class Route(TimestampMixin, Base):
    __tablename__ = "routes"

    route_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    name: Mapped[str] = mapped_column(String)

    directions: Mapped[list["Direction"]] = relationship(
        back_populates="route",
        cascade="all, delete-orphan",
        order_by="Direction.id",
    )


class Direction(TimestampMixin, Base):
    __tablename__ = "directions"

    direction_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    route_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("routes.route_id", ondelete="CASCADE"),
        index=True,
    )
    plan_version: Mapped[str] = mapped_column(String)
    from_stop_name: Mapped[str] = mapped_column(String)
    to_stop_name: Mapped[str] = mapped_column(String)
    timezone: Mapped[str] = mapped_column(String)
    geometry: Mapped[dict[str, Any]] = mapped_column(JSONB)

    route: Mapped["Route"] = relationship(back_populates="directions")
    visits: Mapped[list["Visit"]] = relationship(
        back_populates="direction",
        cascade="all, delete-orphan",
        order_by="Visit.position",
    )
    trips: Mapped[list["Trip"]] = relationship(
        back_populates="direction",
        cascade="all, delete-orphan",
        order_by="(Trip.departure_at, Trip.trip_id)",
    )
    road_edges: Mapped[list["RoadEdge"]] = relationship(
        back_populates="direction",
        cascade="all, delete-orphan",
        order_by="RoadEdge.id",
    )


class RoadNode(TimestampMixin, Base):
    __tablename__ = "road_nodes"

    node_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    longitude: Mapped[Decimal] = mapped_column(Numeric)
    latitude: Mapped[Decimal] = mapped_column(Numeric)


class RoadEdge(TimestampMixin, Base):
    __tablename__ = "road_edges"
    __table_args__ = (UniqueConstraint("direction_id", "way_id", "from_node_id"),)

    edge_id: Mapped[str] = mapped_column(String, unique=True)
    direction_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("directions.direction_id", ondelete="CASCADE"),
        index=True,
    )
    way_id: Mapped[int] = mapped_column(BigInteger)
    from_node_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("road_nodes.node_id", ondelete="CASCADE"),
    )
    to_node_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("road_nodes.node_id", ondelete="CASCADE"),
    )
    highway: Mapped[str] = mapped_column(String)
    geometry: Mapped[dict[str, Any]] = mapped_column(JSONB)
    on_plan: Mapped[bool] = mapped_column(Boolean)

    direction: Mapped["Direction"] = relationship(back_populates="road_edges")
    from_node: Mapped["RoadNode"] = relationship(foreign_keys=[from_node_id])
    to_node: Mapped["RoadNode"] = relationship(foreign_keys=[to_node_id])


class Stop(TimestampMixin, Base):
    __tablename__ = "stops"

    stop_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    name: Mapped[str] = mapped_column(String)
    longitude: Mapped[Decimal] = mapped_column(Numeric)
    latitude: Mapped[Decimal] = mapped_column(Numeric)


class Visit(TimestampMixin, Base):
    __tablename__ = "visits"
    __table_args__ = (
        UniqueConstraint("direction_id", "position"),
        CheckConstraint("position > 0", name="positive_position"),
    )

    direction_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("directions.direction_id", ondelete="CASCADE"),
        index=True,
    )
    visit_id: Mapped[str] = mapped_column(String, unique=True)
    stop_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("stops.stop_id", ondelete="CASCADE"),
        index=True,
    )
    position: Mapped[int] = mapped_column(Integer)

    direction: Mapped["Direction"] = relationship(back_populates="visits")
    stop: Mapped["Stop"] = relationship()


class Trip(TimestampMixin, Base):
    __tablename__ = "trips"

    trip_id: Mapped[str] = mapped_column(String, unique=True, index=True)
    direction_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("directions.direction_id", ondelete="CASCADE"),
        index=True,
    )
    departure_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    direction: Mapped["Direction"] = relationship(back_populates="trips")
    schedule_entries: Mapped[list["ScheduleEntry"]] = relationship(
        back_populates="trip",
        cascade="all, delete-orphan",
    )


class ScheduleEntry(TimestampMixin, Base):
    __tablename__ = "schedule_entries"
    __table_args__ = (
        UniqueConstraint("trip_id", "visit_id"),
        CheckConstraint(
            "event IN ('departure', 'arrival')",
            name="known_event",
        ),
        CheckConstraint(
            "source IN ('published', 'estimated')",
            name="known_source",
        ),
    )

    trip_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("trips.trip_id", ondelete="CASCADE"),
        index=True,
    )
    visit_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("visits.visit_id", ondelete="CASCADE"),
        index=True,
    )
    event: Mapped[str] = mapped_column(String)
    planned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String)

    trip: Mapped["Trip"] = relationship(back_populates="schedule_entries")
    visit: Mapped["Visit"] = relationship()
