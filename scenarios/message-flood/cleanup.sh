#!/usr/bin/env bash
# Restores radar-sensor to its canonical 10 Hz cadence under docker-compose.
#
# Created by: Mustafa Can Caliskan
# Date: 2026-04-25

set -euo pipefail

echo "[message-flood] restoring canonical radar-sensor..."
docker stop radar-sensor >/dev/null 2>&1 || true
docker compose up -d radar-sensor
echo "[message-flood] sensor back at 10 Hz"
