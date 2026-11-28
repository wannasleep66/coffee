from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.mixins import CreatedAtMixin
from app.db.models import Base
from app.modules.runs.domain import TripState
from app.modules.runs.simulation import RunState


class ImportedRunRow(CreatedAtMixin, Base):
    __tablename__ = "imported_runs"
    __table_args__ = (
        Index("imported_runs_created_at_run_id_idx", "created_at", "run_id"),
    )

    run_id: Mapped[str] = mapped_column(unique=True)
    run_trip_id: Mapped[str] = mapped_column(unique=True)
    idempotency_key_hash: Mapped[str | None] = mapped_column(unique=True)
    recording: Mapped[dict[str, object]] = mapped_column(JSONB)


class SimulationRunRow(CreatedAtMixin, Base):
    __tablename__ = "simulation_runs"
    __table_args__ = (
        Index("simulation_runs_created_at_run_id_idx", "created_at", "run_id"),
    )

    run_id: Mapped[str] = mapped_column(unique=True)
    source_run_id: Mapped[str | None]
    idempotency_key_hash: Mapped[str | None] = mapped_column(unique=True)
    settings: Mapped[dict[str, object]] = mapped_column(JSONB)
    state: Mapped[RunState]
    recorded_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recorded_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revision: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    trips: Mapped[list["SimulationTripRow"]] = relationship(
        order_by="SimulationTripRow.id", passive_deletes=True
    )


class SimulationPublicationRow(Base):
    __tablename__ = "simulation_publications"
    __table_args__ = (UniqueConstraint("run_id", "revision"),)

    run_id: Mapped[str] = mapped_column(
        ForeignKey("simulation_runs.run_id", ondelete="CASCADE")
    )
    revision: Mapped[int] = mapped_column(BigInteger)
    event: Mapped[dict[str, object]] = mapped_column(JSONB)


class SimulationTripRow(Base):
    __tablename__ = "simulation_trips"

    run_id: Mapped[str] = mapped_column(
        ForeignKey("simulation_runs.run_id", ondelete="CASCADE"), index=True
    )
    run_trip_id: Mapped[str] = mapped_column(unique=True)
    assignment: Mapped[dict[str, object]] = mapped_column(JSONB)
    state: Mapped[TripState]
    actual_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    actual_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    observed_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    observed_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seq: Mapped[int | None]
    results: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))


class SimulationGpsPointRow(Base):
    __tablename__ = "simulation_gps_points"
    __table_args__ = (UniqueConstraint("run_trip_id", "seq"),)

    run_trip_id: Mapped[str] = mapped_column(
        ForeignKey("simulation_trips.run_trip_id", ondelete="CASCADE")
    )
    seq: Mapped[int]
    observation: Mapped[dict[str, object]] = mapped_column(JSONB)


class SimulationReferenceSampleRow(Base):
    __tablename__ = "simulation_reference_samples"
    __table_args__ = (UniqueConstraint("run_trip_id", "sampled_at"),)

    run_trip_id: Mapped[str] = mapped_column(
        ForeignKey("simulation_trips.run_trip_id", ondelete="CASCADE")
    )
    sampled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sample: Mapped[dict[str, object]] = mapped_column(JSONB)
