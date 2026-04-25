"""
Track fusion service. Subscribes to SourceTracks from every sensor, correlates
detections that likely refer to the same physical target, and publishes a
single fused TacticalTrack per target.

Created by: Mustafa Can Caliskan
Date: 2026-04-25
"""
