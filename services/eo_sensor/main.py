"""
EO/IR sensor entrypoint. Optical sensors give the best angular accuracy when
they do detect, but conditions and clutter mean detection is unreliable - we
model that with a 70% detection probability and tight position noise.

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


class EoSensorConfig(ServiceConfig):
    sensor_id: str = Field("EO-3", alias="SENSOR_ID")
    sensor_type: str = Field("EO", alias="SENSOR_TYPE")
    publish_rate_hz: float = Field(2.0, alias="PUBLISH_RATE_HZ")


def main() -> None:
    config = EoSensorConfig()  # type: ignore[call-arg]
    runtime = ServiceRuntime(config)
    runtime.start()

    bus = DdsBus(config.service_name)
    writer = bus.writer(SourceTrack, TOPIC_SOURCE_TRACK)

    profile = SensorProfile(
        sensor_id=config.sensor_id,
        sensor_type=config.sensor_type,
        publish_rate_hz=config.publish_rate_hz,
        position_sigma_m=8.0,
        velocity_sigma_mps=3.0,
        detection_probability=0.70,
        classifies=True,
    )
    run_sensor_loop(profile, writer, runtime.stop_event)


if __name__ == "__main__":
    main()
