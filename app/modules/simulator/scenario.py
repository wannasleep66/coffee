from random import Random

from app.modules.runs.simulation import (
    GpsLoss,
    GpsNoise,
    GpsOutlier,
    Motion,
    ScenarioEvent,
    SimulationAssignment,
    Traffic,
)
from app.modules.simulator.stream import Path


def generate_scenario(
    run_id: str, assignments: tuple[SimulationAssignment, ...], motion: Motion
) -> tuple[ScenarioEvent, ...]:
    random = Random(run_id)  # noqa: S311
    events: list[ScenarioEvent] = []
    gps_interval_s = max(1e-6, motion.gps_interval_s)
    for assignment in assignments:
        bus_id = assignment.bus_id
        event_id = f"random:{assignment.run_trip_id}"
        # Use the earliest possible arrival so events also fit on short trips.
        window_s = min(120, Path(assignment).length_m / motion.max_speed_mps)
        events.append(
            Traffic(
                f"{event_id}:traffic",
                bus_id,
                round(window_s * random.uniform(0.1, 0.5), 3),
                random.randint(20, 45),
                round(random.uniform(0.3, 0.7), 2),
                "traffic",
            )
        )
        # Start GPS events on a measurement, including the first on very short trips.
        slots = int(min(12, window_s / gps_interval_s))
        offset_s = round(random.randint(0, slots) * gps_interval_s, 6)
        gps_id = f"{event_id}:gps"
        duration_s = random.randint(10, 40)
        events.append(
            random.choice(
                (
                    GpsLoss(gps_id, bus_id, offset_s, duration_s, "gps_loss"),
                    GpsNoise(
                        gps_id,
                        bus_id,
                        offset_s,
                        duration_s,
                        random.randint(20, 65),
                        "gps_noise",
                    ),
                    GpsOutlier(
                        gps_id, bus_id, offset_s, random.randint(70, 150), "gps_outlier"
                    ),
                )
            )
        )
    return tuple(events)
