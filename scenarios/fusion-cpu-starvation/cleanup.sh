#!/usr/bin/env bash
# Removes the CPU quota previously applied to track-fusion.
#
# Created by: Mustafa Can Caliskan
# Date: 2026-04-25

set -euo pipefail

echo "[fusion-cpu-starvation] restoring CPU allocation..."
docker update --cpus 0 track-fusion || true
echo "[fusion-cpu-starvation] latency should normalise within ~1m"
