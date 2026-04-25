#!/usr/bin/env bash
# Stops the radar-sensor container so its SourceTrack publish rate falls to
# zero and downstream tactical tracks lose their highest-rate contributor.
#
# Created by: Mustafa Can Caliskan
# Date: 2026-04-25

set -euo pipefail

echo "[sensor-down] stopping radar-sensor..."
docker stop radar-sensor
echo "[sensor-down] expect Grafana alert 'Sensor publish rate dropped to zero' within 30s"
