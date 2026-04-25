"""
Deterministic ground-truth world used by every sensor simulator. Three hostile
aircraft fly distinct circular orbits at altitude. Because the model is a pure
function of time (no shared state), every sensor process can independently
reconstruct the same ground truth while still running fully isolated.

Created by: Mustafa Can Caliskan
Date: 2026-04-25
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Final

# Ground-truth catalogue. id is canonical, never published as-is - sensors
# only emit their own track_ids derived from observations.
_TARGET_COUNT: Final = 3
_ORBIT_RADIUS_M: Final = 50_000.0
_BASE_ALTITUDE_M: Final = 8_000.0
_BASE_ANGULAR_VEL: Final = 0.001  # rad/s -> ~50s orbit at this radius


@dataclass(frozen=True)
class GroundTruthTarget:
    """A single hostile aircraft as known to the simulation (not to sensors)."""

    target_id: str
    classification: str  # AIRCRAFT | MISSILE | SHIP
    x: float
    y: float
    z: float
    vx: float
    vy: float
    vz: float


def targets_at(t_seconds: float) -> list[GroundTruthTarget]:
    """Return the position/velocity of every hostile target at time t."""
    out: list[GroundTruthTarget] = []
    for i in range(_TARGET_COUNT):
        phase = i * (2.0 * math.pi / _TARGET_COUNT)
        omega = _BASE_ANGULAR_VEL * (1.0 + 0.25 * i)
        theta = omega * t_seconds + phase

        x = _ORBIT_RADIUS_M * math.cos(theta)
        y = _ORBIT_RADIUS_M * math.sin(theta)
        z = _BASE_ALTITUDE_M + 250.0 * math.sin(0.0005 * t_seconds + phase)

        vx = -_ORBIT_RADIUS_M * omega * math.sin(theta)
        vy = _ORBIT_RADIUS_M * omega * math.cos(theta)
        vz = 250.0 * 0.0005 * math.cos(0.0005 * t_seconds + phase)

        # Vary classification to make threat-evaluator interesting.
        classification = "MISSILE" if i == 0 else "AIRCRAFT"

        out.append(
            GroundTruthTarget(
                target_id=f"TGT-{i + 1}",
                classification=classification,
                x=x,
                y=y,
                z=z,
                vx=vx,
                vy=vy,
                vz=vz,
            )
        )
    return out
