"""
Pure correlation logic for track fusion. No DDS, no logging, no clocks - the
sole I/O is integers and floats. Tested in isolation and reused by main.py.

Algorithm: nearest-neighbour association in 3D Euclidean space, with a
configurable maximum association distance and a sliding-window expiry. When a
SourceTrack arrives, we find the existing TacticalTrack whose last position
is closest in space and ingests that observation; otherwise a new
TacticalTrack is born.

Created by: Mustafa Can Caliskan
Date: 2026-04-25
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass, field

from shared_lib.messages import (
    Position3D,
    SourceTrack,
    TacticalTrack,
    TraceContext,
    Velocity3D,
)


@dataclass
class FusionParameters:
    """Knobs for the correlation algorithm."""

    max_association_distance_m: float = 500.0
    track_timeout_s: float = 3.0
    min_contributors: int = 1     # required for the fused track to be published


@dataclass
class _FusedTrackState:
    """Mutable internal state for one tactical track."""

    tactical_track_id: str
    last_update_ns: int
    position: Position3D
    velocity: Velocity3D
    confidence: float
    classification: str
    contributing_sensors: set[str] = field(default_factory=set)
    contributing_track_ids: set[str] = field(default_factory=set)


class FusionEngine:
    """Stateful nearest-neighbour fuser. Single-thread by contract."""

    def __init__(self, parameters: FusionParameters) -> None:
        self._params = parameters
        self._tracks: dict[str, _FusedTrackState] = {}

    @property
    def active_tracks(self) -> int:
        return len(self._tracks)

    def ingest(self, src: SourceTrack) -> TacticalTrack:
        """Associate src with an existing tactical track or birth a new one.

        Returns the (now updated) tactical track to publish.
        """
        self._evict_stale(src.timestamp_ns)

        nearest_id = self._nearest_track(src.position)
        if nearest_id is None:
            return self._create_track(src)

        return self._update_track(nearest_id, src)

    # --- internals ---------------------------------------------------

    def _evict_stale(self, now_ns: int) -> None:
        timeout_ns = int(self._params.track_timeout_s * 1e9)
        stale = [
            tid
            for tid, state in self._tracks.items()
            if now_ns - state.last_update_ns > timeout_ns
        ]
        for tid in stale:
            del self._tracks[tid]

    def _nearest_track(self, pos: Position3D) -> str | None:
        best_id: str | None = None
        best_dist = self._params.max_association_distance_m
        for tid, state in self._tracks.items():
            d = _distance(pos, state.position)
            if d <= best_dist:
                best_id = tid
                best_dist = d
        return best_id

    def _create_track(self, src: SourceTrack) -> TacticalTrack:
        tid = f"TT-{uuid.uuid4().hex[:8]}"
        state = _FusedTrackState(
            tactical_track_id=tid,
            last_update_ns=src.timestamp_ns,
            position=src.position,
            velocity=src.velocity,
            confidence=src.confidence,
            classification=src.classification,
            contributing_sensors={src.sensor_id},
            contributing_track_ids={src.track_id},
        )
        self._tracks[tid] = state
        return _to_message(state, src.trace_context)

    def _update_track(self, tid: str, src: SourceTrack) -> TacticalTrack:
        state = self._tracks[tid]
        state.last_update_ns = src.timestamp_ns
        # Weighted average biases towards higher-confidence measurements.
        w_existing = max(state.confidence, 0.1)
        w_new = max(src.confidence, 0.1)
        total = w_existing + w_new
        state.position = Position3D(
            x=(state.position.x * w_existing + src.position.x * w_new) / total,
            y=(state.position.y * w_existing + src.position.y * w_new) / total,
            z=(state.position.z * w_existing + src.position.z * w_new) / total,
        )
        state.velocity = Velocity3D(
            vx=(state.velocity.vx * w_existing + src.velocity.vx * w_new) / total,
            vy=(state.velocity.vy * w_existing + src.velocity.vy * w_new) / total,
            vz=(state.velocity.vz * w_existing + src.velocity.vz * w_new) / total,
        )
        state.confidence = min(1.0, (state.confidence + src.confidence) / 2.0 + 0.05)
        state.contributing_sensors.add(src.sensor_id)
        state.contributing_track_ids.add(src.track_id)
        if state.classification == "UNKNOWN" and src.classification != "UNKNOWN":
            state.classification = src.classification
        return _to_message(state, src.trace_context)


# --- helpers -------------------------------------------------------------


def _distance(a: Position3D, b: Position3D) -> float:
    return math.sqrt((a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2)


def _to_message(state: _FusedTrackState, trace_ctx: TraceContext) -> TacticalTrack:
    return TacticalTrack(
        tactical_track_id=state.tactical_track_id,
        timestamp_ns=state.last_update_ns,
        position=state.position,
        velocity=state.velocity,
        confidence=state.confidence,
        classification=state.classification,
        contributing_sensors=sorted(state.contributing_sensors),
        contributing_track_ids=sorted(state.contributing_track_ids),
        trace_context=trace_ctx,
    )
