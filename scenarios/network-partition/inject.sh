#!/usr/bin/env bash
# Disconnects esm-sensor from the cms network, simulating a partition. The
# DDS participant disappears from discovery; track-fusion sees its samples
# stop arriving but its container is still alive (passes process health).
#
# Created by: Mustafa Can Caliskan
# Date: 2026-04-25

set -euo pipefail

NETWORK=opensre-distributed-rca_cms

echo "[network-partition] disconnecting esm-sensor from ${NETWORK}..."
docker network disconnect "${NETWORK}" esm-sensor
echo "[network-partition] esm-sensor isolated"
echo "[network-partition] expect 'Sensor publish rate dropped to zero' for ESM-2"
echo "[network-partition] differs from sensor-down: container still running, but no samples reach the bus"
