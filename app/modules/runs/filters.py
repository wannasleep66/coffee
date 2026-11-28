from dataclasses import dataclass
from datetime import datetime

from app.modules.runs.domain import ScenarioKind, Source
from app.modules.runs.simulation import RunState


@dataclass(frozen=True)
class RunFilter:
    created_from: datetime | None = None
    created_to: datetime | None = None
    route_id: str | None = None
    bus_id: str | None = None
    bus_count: int | None = None
    state: RunState | None = None
    source: Source | None = None
    scenario_kind: ScenarioKind | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "created_from": (
                self.created_from.isoformat() if self.created_from is not None else None
            ),
            "created_to": (
                self.created_to.isoformat() if self.created_to is not None else None
            ),
            "route_id": self.route_id,
            "bus_id": self.bus_id,
            "bus_count": self.bus_count,
            "state": self.state,
            "source": self.source,
            "scenario_kind": self.scenario_kind,
        }
