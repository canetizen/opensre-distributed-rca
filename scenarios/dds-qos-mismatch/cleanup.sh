#!/usr/bin/env bash
# Reverts the QoS-mismatch scenario by recreating esm-sensor under
# docker-compose so it picks up the canonical QoS profile again.
#
# Created by: Mustafa Can Caliskan
# Date: 2026-04-25

set -euo pipefail

echo "[dds-qos-mismatch] restoring canonical esm-sensor..."
docker stop esm-sensor >/dev/null 2>&1 || true
docker compose up -d esm-sensor
echo "[dds-qos-mismatch] esm restored under docker-compose with canonical QoS"
