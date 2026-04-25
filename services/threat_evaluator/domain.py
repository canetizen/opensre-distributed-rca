"""
Pure threat-evaluation rules. Given a TacticalTrack, return a ThreatAssessment.
Real CMS threat libraries are vastly richer; this rule set is small but
deterministic and easy to reason about for SRE purposes.

Created by: Mustafa Can Caliskan
Date: 2026-04-25
"""

from __future__ import annotations

import math

from shared_lib.messages import (
    TacticalTrack,
    ThreatAssessment,
    TraceContext,
)

_HIGH_SPEED_MPS = 250.0
_LOW_ALT_M = 2_000.0
_HIGH_PRIORITY = 0.9
_MEDIUM_PRIORITY = 0.6


def evaluate(track: TacticalTrack, trace_ctx: TraceContext) -> ThreatAssessment:
    speed = math.sqrt(track.velocity.vx**2 + track.velocity.vy**2 + track.velocity.vz**2)
    altitude = track.position.z

    if track.classification == "MISSILE":
        level = "CRITICAL"
        priority = 0.99
        rationale = "missile classification"
    elif speed >= _HIGH_SPEED_MPS and altitude < _LOW_ALT_M:
        level = "HIGH"
        priority = _HIGH_PRIORITY
        rationale = "fast low-altitude approach"
    elif speed >= _HIGH_SPEED_MPS:
        level = "MEDIUM"
        priority = _MEDIUM_PRIORITY
        rationale = "high speed at altitude"
    elif altitude < _LOW_ALT_M:
        level = "MEDIUM"
        priority = _MEDIUM_PRIORITY
        rationale = "low altitude"
    else:
        level = "LOW"
        priority = 0.2
        rationale = "nominal flight profile"

    threat_class = "HOSTILE" if track.classification != "UNKNOWN" else "UNKNOWN"

    return ThreatAssessment(
        tactical_track_id=track.tactical_track_id,
        timestamp_ns=track.timestamp_ns,
        threat_level=level,
        threat_class=threat_class,
        priority_score=priority,
        rationale=rationale,
        trace_context=trace_ctx,
    )
