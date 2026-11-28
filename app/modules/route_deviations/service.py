from dataclasses import dataclass, field, replace

from app.core.errors import (
    DomainValidationError,
    EntityConflictError,
    EntityNotFoundError,
)
from app.modules.route_deviations.control import (
    analyse_reference_route,
    analyse_route,
)
from app.modules.route_deviations.domain import (
    ControlStart,
    DistanceSample,
    Episode,
    Gap,
    GpsPoint,
    Observation,
    RouteChange,
    RouteControlResult,
    RouteResult,
    RouteUpdate,
    Rules,
    TripFinished,
)
from app.modules.trip_plans.domain import ResolvedTripPlan


def _validate_rules(rules: Rules) -> None:
    if (
        rules.route_tolerance_m <= 0
        or rules.stop_radius_m <= 0
        or rules.max_gps_gap_s <= 0
        or rules.early_tolerance_s < 0
        or rules.late_tolerance_s < 0
        or not (0.0 <= rules.min_confirmed_fraction <= 1.0)
        or rules.match_tolerance_s < 0
    ):
        code = "invalid_rules"
        raise DomainValidationError(code)


def _preserve_episode_ids(
    episodes: tuple[Episode, ...],
    previous_episodes: tuple[Episode, ...],
) -> tuple[Episode, ...]:
    event_ids = {
        (ep.started_at, ep.exit_coordinates): ep.event_id for ep in previous_episodes
    }
    return tuple(
        replace(
            ep,
            event_id=event_ids.get((ep.started_at, ep.exit_coordinates), ep.event_id),
        )
        for ep in episodes
    )


def _live_episodes(
    episodes: tuple[Episode, ...],
    *,
    finished: bool,
) -> tuple[Episode, ...]:
    if not finished and episodes:
        *closed, latest = episodes
        if latest.end_reason == "trip_ended":
            ongoing = replace(
                latest,
                ended_at=None,
                duration_s=None,
                return_coordinates=None,
                end_reason=None,
            )
            return (*closed, ongoing)
    return episodes


@dataclass
class _TripControlSession:
    start: ControlStart
    points_by_seq: dict[int, Observation] = field(default_factory=dict)
    processed_seq: int = 0
    last_seq: int | None = None
    finished: bool = False
    distances: tuple[DistanceSample, ...] = ()
    gaps: tuple[Gap, ...] = ()
    episodes: tuple[Episode, ...] = ()

    def contiguous_observations(self) -> tuple[Observation, ...]:
        observations: list[Observation] = []
        seq = 1
        while seq in self.points_by_seq:
            observations.append(self.points_by_seq[seq])
            seq += 1
        return tuple(observations)

    def recompute(self, *, complete: bool) -> list[RouteUpdate]:
        observations = self.contiguous_observations()
        self.processed_seq = len(observations)
        raw = analyse_route(self.start.plan, observations, self.start.rules)
        preserved = _preserve_episode_ids(raw.episodes, self.episodes)
        current_episodes = _live_episodes(preserved, finished=complete)

        old_distances = {sample.at: sample for sample in self.distances}
        old_gaps = {(gap.from_at, gap.to_at): gap for gap in self.gaps}
        old_episodes = {ep.event_id: ep for ep in self.episodes}

        self.distances = raw.distances
        self.gaps = raw.gaps
        self.episodes = current_episodes

        changes: list[RouteChange] = [
            sample
            for sample in self.distances
            if old_distances.get(sample.at) != sample
        ]
        changes.extend(
            gap for gap in self.gaps if old_gaps.get((gap.from_at, gap.to_at)) != gap
        )
        changes.extend(
            ep for ep in self.episodes if old_episodes.get(ep.event_id) != ep
        )

        return [
            RouteUpdate(
                run_id=self.start.run_id,
                run_trip_id=self.start.run_trip_id,
                change=change,
            )
            for change in changes
        ]


class RouteDeviationService:
    def __init__(self) -> None:
        self._sessions: dict[tuple[str, str], _TripControlSession] = {}

    def start_control(self, start: ControlStart) -> RouteControlResult:
        if not start.run_id.strip() or not start.run_trip_id.strip():
            code = "invalid_control_start"
            raise DomainValidationError(code)
        _validate_rules(start.rules)
        key = (start.run_id, start.run_trip_id)
        existing = self._sessions.get(key)
        if existing is not None:
            if existing.start != start:
                code = "control_already_started"
                raise EntityConflictError(code)
            return self.get_result(start.run_id, start.run_trip_id)

        self._sessions[key] = _TripControlSession(start=start)
        return RouteControlResult(
            run_id=start.run_id,
            run_trip_id=start.run_trip_id,
            distances=(),
            gaps=(),
            episodes=(),
        )

    def ingest_point(self, point: GpsPoint) -> tuple[RouteUpdate, ...]:
        if point.seq < 1:
            code = "invalid_gps_point"
            raise DomainValidationError(code)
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

    def finish_trip(self, finished: TripFinished) -> RouteControlResult:
        if finished.last_seq < 0:
            code = "invalid_last_seq"
            raise DomainValidationError(code)
        key = (finished.run_id, finished.run_trip_id)
        session = self._sessions.get(key)
        if session is None:
            code = "run_trip_not_found"
            raise EntityNotFoundError(code)
        if session.last_seq is not None and session.last_seq != finished.last_seq:
            code = "conflicting_trip_finish"
            raise EntityConflictError(code)
        if any(seq > finished.last_seq for seq in session.points_by_seq):
            code = "gps_seq_exceeds_last_seq"
            raise DomainValidationError(code)

        session.last_seq = finished.last_seq
        contiguous_len = len(session.contiguous_observations())
        if contiguous_len == finished.last_seq:
            session.finished = True
            session.recompute(complete=True)
        return self.get_result(finished.run_id, finished.run_trip_id)

    def get_result(self, run_id: str, run_trip_id: str) -> RouteControlResult:
        session = self._sessions.get((run_id, run_trip_id))
        if session is None:
            code = "run_trip_not_found"
            raise EntityNotFoundError(code)
        return RouteControlResult(
            run_id=run_id,
            run_trip_id=run_trip_id,
            distances=session.distances,
            gaps=session.gaps,
            episodes=session.episodes,
        )

    def evaluate_track(
        self,
        run_id: str,
        run_trip_id: str,
        plan: ResolvedTripPlan,
        observations: tuple[Observation, ...],
        rules: Rules,
    ) -> RouteControlResult:
        _validate_rules(rules)
        result = analyse_route(plan, observations, rules)
        return RouteControlResult.from_route_result(run_id, run_trip_id, result)

    def evaluate_reference(
        self,
        plan: ResolvedTripPlan,
        observations: tuple[Observation, ...],
        rules: Rules,
    ) -> RouteResult:
        _validate_rules(rules)
        return analyse_reference_route(plan, observations, rules)
