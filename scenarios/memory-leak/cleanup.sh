#!/usr/bin/env bash
# Reverts memory-leak by recreating track-fusion under docker-compose so the
# canonical config (no leak hook, no memory limit) returns.
#
# Created by: Mustafa Can Caliskan
# Date: 2026-04-25

set -euo pipefail

echo "[memory-leak] restoring canonical track-fusion..."
docker stop track-fusion >/dev/null 2>&1 || true
docker compose up -d track-fusion
echo "[memory-leak] track-fusion back to clean configuration"
