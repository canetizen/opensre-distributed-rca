#!/usr/bin/env bash
# Restores esm-sensor's network attachment.
#
# Created by: Mustafa Can Caliskan
# Date: 2026-04-25

set -euo pipefail

NETWORK=opensre-distributed-rca_cms

echo "[network-partition] reconnecting esm-sensor to ${NETWORK}..."
docker network connect "${NETWORK}" esm-sensor
echo "[network-partition] esm-sensor restored - DDS discovery may take ~10s"
