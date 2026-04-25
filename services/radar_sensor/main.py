"""
Radar sensor entrypoint. Builds a SensorProfile representing a high-rate active
radar (10 Hz, low position noise, near-perfect detection, no classification),
opens a SourceTrackTopic writer, and runs the shared sensor loop until SIGTERM.

Created by: Mustafa Can Caliskan
Date: 2026-04-25
"""

from __future__ import annotations

from pydantic import Field

from shared_lib.config import ServiceConfig
from shared_lib.dds_io import DdsBus
from shared_lib.messages import TOPIC_SOURCE_TRACK, SourceTrack
from shared_lib.runtime import ServiceRuntime
from shared_lib.sensor_runtime import SensorProfile, run_sensor_loop


class RadarSensorConfig(ServiceConfig):
    sensor_id: str = Field("RADAR-1", alias="SENSOR_ID")
    sensor_type: str = Field("RADAR", alias="SENSOR_TYPE")
    publish_rate_hz: float = Field(10.0, alias="PUBLISH_RATE_HZ")


def main() -> None:
    config = RadarSensorConfig()  # type: ignore[call-arg]
    runtime = ServiceRuntime(config)
    runtime.start()

    bus = DdsBus(config.service_name)
    writer = bus.writer(SourceTrack, TOPIC_SOURCE_TRACK)

    profile = SensorProfile(
        sensor_id=config.sensor_id,
        sensor_type=config.sensor_type,
        publish_rate_hz=config.publish_rate_hz,
        position_sigma_m=15.0,
        velocity_sigma_mps=2.0,
        detection_probability=0.98,
        classifies=False,
    )
    run_sensor_loop(profile, writer, runtime.stop_event)


if __name__ == "__main__":
    main()
