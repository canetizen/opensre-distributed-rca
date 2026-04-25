"""
DDS message types for the CMS pipeline. Mirrors shared/messages.idl one-to-one;
both files must change together. Defined as cyclonedds.idl IdlStruct
dataclasses so the Python runtime can publish/subscribe natively without an
external IDL compiler step.

Created by: Mustafa Can Caliskan
Date: 2026-04-25
"""

from dataclasses import dataclass, field
from typing import Final

from cyclonedds.idl import IdlStruct
from cyclonedds.idl.types import sequence

# --- topic name constants (single source) -------------------------------

TOPIC_SOURCE_TRACK: Final = "SourceTrackTopic"
TOPIC_TACTICAL_TRACK: Final = "TacticalTrackTopic"
TOPIC_THREAT_ASSESSMENT: Final = "ThreatAssessmentTopic"
TOPIC_MISSION_ORDER: Final = "MissionOrderTopic"
TOPIC_ENGAGEMENT_STATUS: Final = "EngagementStatusTopic"


# --- helper structs ------------------------------------------------------


@dataclass
class TraceContext(IdlStruct, typename="cms.TraceContext"):
    """W3C-style trace context carried in every CMS message."""

    trace_id: str = ""
    span_id: str = ""
    trace_flags: int = 0


@dataclass
class Position3D(IdlStruct, typename="cms.Position3D"):
    """ENU-frame position, meters."""

    x: float = 0.0
    y: float = 0.0
    z: float = 0.0


@dataclass
class Velocity3D(IdlStruct, typename="cms.Velocity3D"):
    """Linear velocity, m/s."""

    vx: float = 0.0
    vy: float = 0.0
    vz: float = 0.0


# --- domain messages -----------------------------------------------------


@dataclass
class SourceTrack(IdlStruct, typename="cms.SourceTrack"):
    """Per-sensor detection. Multiple sensors may report the same target."""

    track_id: str = ""
    sensor_id: str = ""
    sensor_type: str = ""
    timestamp_ns: int = 0
    position: Position3D = field(default_factory=Position3D)
    velocity: Velocity3D = field(default_factory=Velocity3D)
    confidence: float = 0.0
    classification: str = "UNKNOWN"
    trace_context: TraceContext = field(default_factory=TraceContext)


@dataclass
class TacticalTrack(IdlStruct, typename="cms.TacticalTrack"):
    """Fused track produced by track-fusion from one or more SourceTracks."""

    tactical_track_id: str = ""
    timestamp_ns: int = 0
    position: Position3D = field(default_factory=Position3D)
    velocity: Velocity3D = field(default_factory=Velocity3D)
    confidence: float = 0.0
    classification: str = "UNKNOWN"
    contributing_sensors: sequence[str] = field(default_factory=list)  # type: ignore[valid-type]
    contributing_track_ids: sequence[str] = field(default_factory=list)  # type: ignore[valid-type]
    trace_context: TraceContext = field(default_factory=TraceContext)


@dataclass
class ThreatAssessment(IdlStruct, typename="cms.ThreatAssessment"):
    """Threat classification of a TacticalTrack."""

    tactical_track_id: str = ""
    timestamp_ns: int = 0
    threat_level: str = "LOW"
    threat_class: str = "UNKNOWN"
    priority_score: float = 0.0
    rationale: str = ""
    trace_context: TraceContext = field(default_factory=TraceContext)


@dataclass
class MissionOrder(IdlStruct, typename="cms.MissionOrder"):
    """Command center directive against a tactical track."""

    order_id: str = ""
    tactical_track_id: str = ""
    timestamp_ns: int = 0
    action: str = "MONITOR"
    effector_type: str = "NONE"
    trace_context: TraceContext = field(default_factory=TraceContext)


@dataclass
class EngagementStatus(IdlStruct, typename="cms.EngagementStatus"):
    """Effector report against a MissionOrder."""

    order_id: str = ""
    timestamp_ns: int = 0
    status: str = "ACCEPTED"
    trace_context: TraceContext = field(default_factory=TraceContext)
