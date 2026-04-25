#!/usr/bin/env bash
# Throttles the track-fusion container to 5% of one CPU core. Real
# correlation work continues, so processing latency rises until the SLO
# alert fires.
#
# Created by: Mustafa Can Caliskan
# Date: 2026-04-25

set -euo pipefail

echo "[fusion-cpu-starvation] applying CPU quota to track-fusion..."
docker update --cpus 0.05 track-fusion
echo "[fusion-cpu-starvation] expect 'Track fusion p95 latency above SLO' within ~1m"
