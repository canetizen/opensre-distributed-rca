#!/usr/bin/env bash
# Sequentially injects each chaos scenario, lets the alert fire, runs an
# OpenSRE investigation, and saves run.log + rca.json under
# results/<scenario>/.
#
# Strict isolation between scenarios: before every run we wipe all four
# observability backends (Loki / Prometheus / Tempo / Grafana volumes) and
# recreate every CMS service container so in-memory state cannot leak
# forward. Ollama runs on the host and is intentionally not reset — it
# keeps the loaded model warm.
#
# Created by: Mustafa Can Caliskan
# Date: 2026-04-25

set -uo pipefail

LAB_ROOT=/home/mcc/work/opensre-distributed-rca
RESULTS=${LAB_ROOT}/results
COMPOSE="docker compose --profile sre"

# Order matters: cheap fast-fault first, expensive last. Override the
# default list by passing scenario names as positional arguments.
DEFAULT_SCENARIOS=(
  "sensor-down"
  "fusion-cpu-starvation"
  "message-flood"
  "network-partition"
  "dds-qos-mismatch"
  "memory-leak"
)
if [ "$#" -gt 0 ]; then
  SCENARIOS=("$@")
else
  SCENARIOS=("${DEFAULT_SCENARIOS[@]}")
fi

reset_lab() {
  echo "    [$(date +%H:%M:%S)] resetting lab to a clean baseline"
  cd "${LAB_ROOT}"
  if ! ${COMPOSE} down --volumes --remove-orphans 2>&1 | tail -3; then
    echo "    compose down failed"
    return 1
  fi
  if ! ${COMPOSE} up -d 2>&1 | tail -3; then
    echo "    compose up failed"
    return 1
  fi

  echo "    [$(date +%H:%M:%S)] waiting for cms-opensre to accept exec"
  local opensre_deadline=$(( $(date +%s) + 60 ))
  while [ "$(date +%s)" -lt "${opensre_deadline}" ]; do
    if docker exec cms-opensre /bin/true 2>/dev/null; then
      break
    fi
    sleep 2
  done

  echo "    [$(date +%H:%M:%S)] waiting for the stack to become observable"
  # 180 s — snap docker can be slow on the first cycle after compose down -v.
  local deadline=$(( $(date +%s) + 180 ))
  while [ "$(date +%s)" -lt "${deadline}" ]; do
    local rate
    rate=$(curl -sG http://localhost:19090/api/v1/query \
      --data-urlencode 'query=sum(rate(cms_sensor_published_total[30s]))' 2>/dev/null \
      | python3 -c 'import sys,json
try:
  r=json.load(sys.stdin)["data"]["result"]
  print(float(r[0]["value"][1]) if r else 0.0)
except Exception:
  print(0.0)' 2>/dev/null)
    if python3 -c "import sys; sys.exit(0 if float('${rate:-0}') > 1.0 else 1)" 2>/dev/null; then
      echo "    [$(date +%H:%M:%S)] sensors publishing at ${rate} msg/s, baseline OK"
      return 0
    fi
    sleep 5
  done
  echo "    [$(date +%H:%M:%S)] ERROR: baseline did not stabilise within 180s; aborting scenario"
  return 1
}

run_one() {
  local name=$1
  local outdir=${RESULTS}/${name}
  echo "==================================================================="
  echo ">>> [$(date +%H:%M:%S)] scenario: ${name}"
  echo "==================================================================="

  # Wipe any prior artefacts for this scenario so a partial / stale run
  # cannot pollute the new results. Other scenarios' folders are not
  # touched. The README is the canonical place to compare runs - the
  # runner does not generate observed.md any more.
  if [ -d "${outdir}" ]; then
    echo ">>> clearing previous artefacts in ${outdir}"
    rm -rf "${outdir}"
  fi
  mkdir -p "${outdir}"

  if ! reset_lab; then
    echo ">>> reset_lab failed; skipping scenario ${name}"
    echo "reset_lab failed at $(date)" > "${outdir}/SKIPPED.txt"
    return 1
  fi

  echo ">>> injecting"
  bash "${LAB_ROOT}/scenarios/${name}/inject.sh" 2>&1 | tee "${outdir}/inject.log"

  echo ">>> waiting 75s for the alert window to fill + Grafana to evaluate"
  sleep 75

  if ! docker exec cms-opensre /bin/true 2>/dev/null; then
    echo ">>> cms-opensre is not responding to exec; skipping ${name}"
    echo "cms-opensre missing at $(date)" > "${outdir}/SKIPPED.txt"
    return 1
  fi

  echo ">>> staging integrations + alert into the opensre container"
  docker exec cms-opensre mkdir -p /root/.tracer
  docker cp "${LAB_ROOT}/opensre-config/integrations.json" cms-opensre:/root/.tracer/integrations.json
  docker cp "${LAB_ROOT}/scenarios/${name}/alert.json" cms-opensre:/tmp/alert.json
  docker exec cms-opensre /bin/sh -c 'rm -f /tmp/rca.out /tmp/rca.json /tmp/rca.done'

  echo ">>> launching investigation (foreground, blocking)"
  local start_ts
  start_ts=$(date +%s)
  docker exec -d cms-opensre /bin/sh -c \
    'opensre investigate -i /tmp/alert.json -o /tmp/rca.json > /tmp/rca.out 2>&1; touch /tmp/rca.done'

  while true; do
    if docker exec cms-opensre /bin/sh -c 'test -f /tmp/rca.done' 2>/dev/null; then
      break
    fi
    if ! docker exec cms-opensre /bin/true 2>/dev/null; then
      echo ">>> cms-opensre disappeared during investigation; aborting wait"
      break
    fi
    local elapsed=$(( $(date +%s) - start_ts ))
    if [ "${elapsed}" -gt 1800 ]; then
      echo ">>> investigation exceeded 30 min, abandoning"
      break
    fi
    sleep 30
    echo "    [$(date +%H:%M:%S)] still running, +${elapsed}s"
  done

  echo ">>> investigation finished, copying artifacts"
  docker cp cms-opensre:/tmp/rca.out "${outdir}/run.log" 2>/dev/null || true
  docker cp cms-opensre:/tmp/rca.json "${outdir}/rca.json" 2>/dev/null || true

  echo ">>> reverting scenario"
  bash "${LAB_ROOT}/scenarios/${name}/cleanup.sh" 2>&1 | tee "${outdir}/cleanup.log"
  # No post-cleanup wait: the next iteration starts with a full reset
  # (compose down --volumes + up), which is the strongest isolation we
  # can give without redeploying Ollama.
}

for scenario in "${SCENARIOS[@]}"; do
  run_one "${scenario}"
done

echo "==================================================================="
echo ">>> all scenarios complete"
echo "==================================================================="
