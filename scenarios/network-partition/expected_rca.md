# Expected RCA — `network-partition`

## What happens

`docker network disconnect opensre-distributed-rca_cms esm-sensor` strips the ESM
container of its network. The process is still alive (its `/metrics`
endpoint is unreachable too, but the process keeps publishing into a void).
DDS participants in other containers see ESM disappear from discovery and
stop receiving samples.

This scenario is intentionally similar to `sensor-down` but distinct: the
container is still running. An RCA that says only "sensor stopped" is
missing the network distinction.

## Ground truth

| Dimension | Truth |
| --- | --- |
| Faulty service | `esm-sensor` (network connectivity, not process) |
| Failure mode | Network partition - container alive, network detached |
| First effect | `cms_sensor_published_total{sensor_id="ESM-2"}` flat (scrape fails) |
| Loki signal | esm-sensor logs stop arriving (Loki path also broken) |
| Process state | container reports "running" |
| Discovery | DDS participants in other services no longer see ESM |

## What OpenSRE should report

**Root cause**: ESM container is alive but isolated from the `cms` Docker
network. This is **not** a process crash; the difference matters because
remediation is different (reconnect network vs. restart process).

**Evidence to cite**:
- `docker inspect esm-sensor --format='{{json .NetworkSettings.Networks}}'`
  is empty.
- Container status is "running".
- Prometheus scrape failures for `esm-sensor:9102`.
- Tactical-display HTTP picture: `contributing_sensors` no longer includes
  `ESM-2`.

**Suggested next step**: `docker network connect opensre-distributed-rca_cms esm-sensor`
or, in production, investigate the upstream networking failure (CNI, SDN,
firewall change).

## Scoring rubric

- [+2] Distinguishes "network detached" from "process crashed".
- [+1] Cites container-still-running but unreachable.
- [+1] Recommends network-level remediation, not container restart.
- [-1] Recommends `docker restart esm-sensor` as primary action.
