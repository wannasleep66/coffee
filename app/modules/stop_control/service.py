from dataclasses import dataclass, field
from datetime import datetime
from math import isfinite

from app.core.errors import (
    DomainValidationError,
    EntityConflictError,
    EntityNotFoundError,
)
from app.modules.stop_control.control import (
    analyse_reference_stops,
    analyse_stops,
    analyse_stops_live,
    pending_stops,
)
from app.modules.stop_control.domain import (
    ControlStart,
    GpsPoint,
    Observation,
    ResolvedTripPlan,
    Rules,
    StopControlFinished,
    StopResult,
    TripFinished,
    VisitUpdate,
)

_MAX_LONGITUDE_DEG = 180.0
_MAX_LATITUDE_DEG = 90.0
_FULL_CIRCLE_DEG = 360.0


def _validate_rules(rules: Rules) -> None:
    finite_checks = (
        isfinite(rules.route_tolerance_m),
        isfinite(rules.stop_radius_m),
        isfinite(rules.max_gps_gap_s),
        isfinite(rules.early_tolerance_s),
        isfinite(rules.late_tolerance_s),
        isfinite(rules.min_confirmed_fraction),
        isfinite(rules.match_tolerance_s),
    )
    if (
        not all(finite_checks)
        or rules.route_tolerance_m <= 0
        or rules.stop_radius_m <= 0
        or rules.max_gps_gap_s <= 0
        or rules.early_tolerance_s < 0
        or rules.late_tolerance_s < 0
        or not (0.0 <= rules.min_confirmed_fraction <= 1.0)
        or rules.match_tolerance_s < 0
    ):
        code = "invalid_rules"
        raise DomainValidationError(code)


def _validate_plan(plan: ResolvedTripPlan) -> None:
    visit_ids = [visit.visit_id for visit in plan.visits]
    if len(set(visit_ids)) != len(visit_ids):
        code = "duplicate_visit_id"
        raise DomainValidationError(code)
    for visit in plan.visits:
        lon, lat = visit.coordinates
        if (
            not (isfinite(lon) and isfinite(lat))
            or not (-_MAX_LONGITUDE_DEG <= lon <= _MAX_LONGITUDE_DEG)
            or not (-_MAX_LATITUDE_DEG <= lat <= _MAX_LATITUDE_DEG)
        ):
            code = "invalid_stop_coordinates"
            raise DomainValidationError(code)


def _validate_gps_point(point: GpsPoint) -> None:
    lon, lat = point.coordinates
    if (
        point.seq < 1
        or not (isfinite(lon) and isfinite(lat))
        or not (-_MAX_LONGITUDE_DEG <= lon <= _MAX_LONGITUDE_DEG)
        or not (-_MAX_LATITUDE_DEG <= lat <= _MAX_LATITUDE_DEG)
        or not isfinite(point.speed_mps)
        or point.speed_mps < 0
        or (
            point.heading_deg is not None
            and (
                not isfinite(point.heading_deg)
                or not (0.0 <= point.heading_deg < _FULL_CIRCLE_DEG)
            )
        )
    ):
        code = "invalid_gps_point"
        raise DomainValidationError(code)


@dataclass
class _StopControlSession:
    start: ControlStart
    stops: StopResult
    points_by_seq: dict[int, Observation] = field(default_factory=dict)
    processed_seq: int = 0
    last_seq: int | None = None
    finished_at: datetime | None = None
    finished: bool = False

    def contiguous_observations(self) -> tuple[Observation, ...]:
        observations: list[Observation] = []
        seq = 1
        while seq in self.points_by_seq:
            observations.append(self.points_by_seq[seq])
            seq += 1
        return tuple(observations)

    def recompute(self, *, complete: bool) -> list[VisitUpdate]:
        observations = self.contiguous_observations()
        self.processed_seq = len(observations)
        old_visits = {visit.visit_id: visit for visit in self.stops.visits}

        new_stops = (
            analyse_stops(self.start.plan, observations, self.start.rules)
            if complete
            else analyse_stops_live(self.start.plan, observations, self.start.rules)
        )
        self.stops = new_stops

        return [
            VisitUpdate(
                run_id=self.start.run_id,
                run_trip_id=self.start.run_trip_id,
                visit=visit,
            )
            for visit in self.stops.visits
            if old_visits.get(visit.visit_id) != visit
        ]


class StopControlService:
    def __init__(self) -> None:
        self._sessions: dict[tuple[str, str], _StopControlSession] = {}

    def start_control(self, start: ControlStart) -> StopControlFinished:
        if not start.run_id.strip() or not start.run_trip_id.strip():
            code = "invalid_control_start"
            raise DomainValidationError(code)
        _validate_rules(start.rules)
        _validate_plan(start.plan)

        key = (start.run_id, start.run_trip_id)
        existing = self._sessions.get(key)
        if existing is not None:
            if existing.start != start:
                code = "control_already_started"
                raise EntityConflictError(code)
            return self.get_result(start.run_id, start.run_trip_id)

        initial_stops = pending_stops(start.plan)
        self._sessions[key] = _StopControlSession(start=start, stops=initial_stops)
        return StopControlFinished(
            run_id=start.run_id,
            run_trip_id=start.run_trip_id,
            stops=initial_stops,
        )

    def ingest_point(self, point: GpsPoint) -> tuple[VisitUpdate, ...]:
        _validate_gps_point(point)
        key = (point.run_id, point.run_trip_id)
        session = self._sessions.get(key)
        if session is None:
            code = "run_trip_not_found"
            raise EntityNotFoundError(code)
        if session.last_seq is not None and point.seq > session.last_seq:
            code = "gps_seq_exceeds_last_seq"
            raise DomainValidationError(code)

        obs = point.to_observation()
        existing = session.points_by_seq.get(point.seq)
        if existing is not None:
            if existing != obs:
                code = "conflicting_gps_point"
                raise EntityConflictError(code)
            return ()

        for other_seq, other_obs in session.points_by_seq.items():
            if (other_seq < point.seq and obs.observed_at < other_obs.observed_at) or (
                other_seq > point.seq and obs.observed_at > other_obs.observed_at
            ):
                code = "out_of_order_timestamp"
                raise DomainValidationError(code)

        session.points_by_seq[point.seq] = obs
        contiguous_len = len(session.contiguous_observations())
        if contiguous_len == session.processed_seq:
            return ()

        complete = session.last_seq is not None and contiguous_len == session.last_seq
        if complete:
            session.finished = True
        return tuple(session.recompute(complete=complete))

    def finish_trip(self, finished: TripFinished) -> StopControlFinished:
        if finished.last_seq < 0:
            code = "invalid_last_seq"
            raise DomainValidationError(code)
        key = (finished.run_id, finished.run_trip_id)
        session = self._sessions.get(key)
        if session is None:
            code = "run_trip_not_found"
            raise EntityNotFoundError(code)
        if session.last_seq is not None and (
            session.last_seq != finished.last_seq
            or session.finished_at != finished.finished_at
        ):
            code = "conflicting_trip_finish"
            raise EntityConflictError(code)
        if any(seq > finished.last_seq for seq in session.points_by_seq):
            code = "gps_seq_exceeds_last_seq"
            raise DomainValidationError(code)

        session.last_seq = finished.last_seq
        session.finished_at = finished.finished_at
        contiguous_len = len(session.contiguous_observations())
        if contiguous_len == finished.last_seq and not session.finished:
            session.finished = True
            session.recompute(complete=True)
        return self.get_result(finished.run_id, finished.run_trip_id)

    def get_result(self, run_id: str, run_trip_id: str) -> StopControlFinished:
        session = self._sessions.get((run_id, run_trip_id))
        if session is None:
            code = "run_trip_not_found"
            raise EntityNotFoundError(code)
        return StopControlFinished(
            run_id=run_id,
            run_trip_id=run_trip_id,
            stops=session.stops,
        )

    def evaluate_track(
        self,
        run_id: str,
        run_trip_id: str,
        plan: ResolvedTripPlan,
        observations: tuple[Observation, ...],
        rules: Rules,
    ) -> StopControlFinished:
        if not run_id.strip() or not run_trip_id.strip():
            code = "invalid_control_start"
            raise DomainValidationError(code)
        _validate_rules(rules)
        _validate_plan(plan)
        stops = analyse_stops(plan, observations, rules)
        return StopControlFinished.from_stop_result(run_id, run_trip_id, stops)

    def evaluate_reference(
        self,
        plan: ResolvedTripPlan,
        visits: dict[str, datetime],
        rules: Rules,
    ) -> StopResult:
        _validate_rules(rules)
        _validate_plan(plan)
        return analyse_reference_stops(plan, visits, rules)
