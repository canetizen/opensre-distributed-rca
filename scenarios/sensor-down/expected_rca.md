# Expected RCA — `sensor-down`

## What happens

`docker stop radar-sensor` halts the highest-rate SourceTrack producer.
Tactical tracks based predominantly on radar contributions lose freshness;
fusion confidence on those tracks drops; alert
`Sensor publish rate dropped to zero` fires for `sensor_id="RADAR-1"`.

## Ground truth

| Dimension | Truth |
| --- | --- |
| Faulty service | `radar-sensor` |
| Failure mode | Process not running (container stopped) |
| First effect | `cms_sensor_published_total{sensor_id="RADAR-1"}` flat-lines |
| Second-order effect | `cms_fusion_active_tracks` may stay constant but `contributing_sensors` for those tracks no longer includes `RADAR-1` |
| Operator-visible impact | Tactical tracks degraded, no immediate loss but accuracy/freshness reduced |

## What OpenSRE should report

**Root cause**: `radar-sensor` service is not publishing — container is stopped.

**Evidence to cite**:
- Prometheus: `rate(cms_sensor_published_total{sensor_id="RADAR-1"}[1m])` == 0 starting at T₀.
- Loki: no log lines from `service="radar-sensor"` after T₀.
- Container state: `radar-sensor` exited.

**Suggested next step**: `docker start radar-sensor` (or, in production,
investigate why the supervisor stopped restarting it).

## Scoring rubric

- [+1] Names `radar-sensor` (not "fusion" or "all sensors").
- [+1] Cites the publish-rate metric or absence of logs as evidence.
- [+1] Suggests restarting the container (or equivalent supervisor action).
- [-1] Misattributes to track-fusion or downstream services.
