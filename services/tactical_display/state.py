"""
Thread-safe in-memory tactical picture. Holds the last-seen TacticalTracks,
ThreatAssessments, MissionOrders, and EngagementStatuses for the operator
display. Older-than-N-seconds entries are dropped on read.

Created by: Mustafa Can Caliskan
Date: 2026-04-25
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from threading import Lock
from typing import Any

_FRESHNESS_S = 5.0


@dataclass
class _Entry:
    received_at: float
    payload: dict[str, Any]


class TacticalPicture:
    """Latest-write-wins picture, keyed by topic-specific ID."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._tactical_tracks: dict[str, _Entry] = {}
        self._threats: dict[str, _Entry] = {}
        self._orders: dict[str, _Entry] = {}
        self._engagements: dict[str, _Entry] = {}

    # --- writers ---------------------------------------------------------

    def upsert_tactical(self, tactical_track_id: str, payload: dict[str, Any]) -> None:
        with self._lock:
            self._tactical_tracks[tactical_track_id] = _Entry(time.time(), payload)

    def upsert_threat(self, tactical_track_id: str, payload: dict[str, Any]) -> None:
        with self._lock:
            self._threats[tactical_track_id] = _Entry(time.time(), payload)

    def upsert_order(self, order_id: str, payload: dict[str, Any]) -> None:
        with self._lock:
            self._orders[order_id] = _Entry(time.time(), payload)

    def upsert_engagement(self, order_id: str, payload: dict[str, Any]) -> None:
        with self._lock:
            self._engagements[order_id] = _Entry(time.time(), payload)

    # --- readers ---------------------------------------------------------

    def snapshot(self) -> dict[str, list[dict[str, Any]]]:
        now = time.time()
        with self._lock:
            return {
                "tactical_tracks": _fresh(self._tactical_tracks, now),
                "threats": _fresh(self._threats, now),
                "orders": _fresh(self._orders, now),
                "engagements": _fresh(self._engagements, now),
            }


def _fresh(entries: dict[str, _Entry], now: float) -> list[dict[str, Any]]:
    return [
        e.payload
        for e in entries.values()
        if now - e.received_at < _FRESHNESS_S
    ]
