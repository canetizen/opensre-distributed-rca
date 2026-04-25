#!/usr/bin/env bash
# Restarts track-fusion with a chaos-only env var (CMS_LEAK_RATE_BYTES) that
# retains a 10 KiB buffer per ingested source track. Combined with a 256 MiB
# container memory limit, the leak becomes visible within a few minutes
# and ultimately triggers OOM kill + cascade.
#
# Created by: Mustafa Can Caliskan
# Date: 2026-04-25

set -euo pipefail

echo "[memory-leak] restarting track-fusion with leak hook + 256MiB limit..."
# `docker stop` leaves the container name occupied; force-remove instead so the
# follow-up `docker run --name track-fusion` does not fail with a name conflict.
docker rm -f track-fusion >/dev/null
docker run -d --rm \
  --name track-fusion \
  --network opensre-distributed-rca_cms \
  --memory 256m \
  --memory-swap 256m \
  -e SERVICE_NAME=track-fusion \
  -e METRICS_PORT=9104 \
  -e CORRELATION_DISTANCE_M=500 \
  -e CORRELATION_WINDOW_S=3 \
  -e CMS_LEAK_RATE_BYTES=10240 \
  -e OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317 \
  opensre-distributed-rca/track-fusion

echo "[memory-leak] expect 'Track-fusion queue depth' alert and eventual OOM"
echo "[memory-leak] watch: docker stats track-fusion (memory % climbing)"
