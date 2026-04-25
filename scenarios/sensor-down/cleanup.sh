#!/usr/bin/env bash
# Reverts sensor-down by restarting the radar-sensor container.
#
# Created by: Mustafa Can Caliskan
# Date: 2026-04-25

set -euo pipefail

echo "[sensor-down] restarting radar-sensor..."
docker start radar-sensor
echo "[sensor-down] sensor returning; alert should resolve within ~1m"
