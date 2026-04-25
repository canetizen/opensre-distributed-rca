#!/usr/bin/env bash
# DDS QoS-mismatch scenario. Restarts esm-sensor with an env override that
# forces RELIABLE writer QoS on the SourceTrack topic. Track-fusion's reader
# still expects BEST_EFFORT, so the readers/writers will not match and esm
# samples will be silently dropped at the layer below the application.
#
# This is the AI SRE's hardest test: there is no application-level error,
# only a missing-data signature in metrics.
#
# Created by: Mustafa Can Caliskan
# Date: 2026-04-25

set -euo pipefail

echo "[dds-qos-mismatch] forcing esm-sensor to publish with RELIABLE QoS..."
# `docker stop` leaves the container name occupied; force-remove instead so the
# follow-up `docker run --name esm-sensor` does not fail with a name conflict.
docker rm -f esm-sensor >/dev/null
docker run -d --rm \
  --name esm-sensor \
  --network opensre-distributed-rca_cms \
  -e SERVICE_NAME=esm-sensor \
  -e SENSOR_ID=ESM-2 \
  -e SENSOR_TYPE=ESM \
  -e PUBLISH_RATE_HZ=5 \
  -e METRICS_PORT=9102 \
  -e CMS_FORCE_QOS=RELIABLE_KEEP_LAST \
  -e OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
  opensre-distributed-rca/esm-sensor

echo "[dds-qos-mismatch] esm now publishing with mismatched QoS"
echo "[dds-qos-mismatch] expect 'Active tactical tracks dropped unexpectedly' if ESM is the dominant contributor"
echo "[dds-qos-mismatch] CycloneDDS will log INCOMPATIBLE_QOS warnings - check 'docker logs track-fusion'"
