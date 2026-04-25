#!/usr/bin/env bash
# Forces radar-sensor to publish at 200 Hz instead of 10 Hz, simulating a
# stuck-thrust loop or a faulty sensor flooding the bus. The flood saturates
# fusion's queue and drives the alert "Sensor publishing at flood rate".
#
# Created by: Mustafa Can Caliskan
# Date: 2026-04-25

set -euo pipefail

echo "[message-flood] restarting radar-sensor at 200 Hz..."
# `docker stop` leaves the container name occupied; force-remove instead so the
# follow-up `docker run --name radar-sensor` does not fail with a name conflict.
docker rm -f radar-sensor >/dev/null
docker run -d --rm \
  --name radar-sensor \
  --network opensre-distributed-rca_cms \
  -e SERVICE_NAME=radar-sensor \
  -e SENSOR_ID=RADAR-1 \
  -e SENSOR_TYPE=RADAR \
  -e PUBLISH_RATE_HZ=200 \
  -e METRICS_PORT=9101 \
  -e OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
  opensre-distributed-rca/radar-sensor

echo "[message-flood] expect 'Sensor publishing at flood rate' within 30s"
echo "[message-flood] watch fusion queue depth: curl -s prometheus:9090/api/v1/query?query=cms_fusion_queue_depth"
