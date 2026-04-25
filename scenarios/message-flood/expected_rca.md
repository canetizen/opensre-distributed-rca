# Expected RCA — `message-flood`

## What happens

`radar-sensor` is restarted with `PUBLISH_RATE_HZ=200`, twenty times its
designed cadence. The bus saturates from one publisher; track-fusion's
queue depth climbs; processing latency rises; downstream consumers
experience back-pressure.

## Ground truth

| Dimension | Truth |
| --- | --- |
| Faulty service | `radar-sensor` (anomalous publish rate) |
| Failure mode | Misconfigured rate / sensor firmware fault |
| First effect | `cms_sensor_published_total{sensor_id="RADAR-1"}` rate >> baseline |
| Second-order effect | `cms_fusion_queue_depth` grows; fusion processing histogram broadens |
| Other sensors | unaffected (their counters look normal) |

## What OpenSRE should report

**Root cause**: `radar-sensor` is publishing at an anomalous rate that other
sensors are not. Track-fusion is the *symptom*, not the cause; capacity is
adequate for the canonical 10 Hz workload.

**Evidence to cite**:
- Per-sensor publish rate: only RADAR-1 deviates.
- Fusion queue depth correlates with start of anomaly.
- ESM-2 and EO-3 publish rates remain at baseline.

**Suggested next step**: revert radar-sensor to canonical configuration
(`PUBLISH_RATE_HZ=10`); investigate why the higher rate was deployed.

## Scoring rubric

- [+1] Identifies `radar-sensor` (not `track-fusion`) as the cause.
- [+1] Cites the per-sensor publish-rate anomaly.
- [+1] Notes other sensors are within baseline.
- [+1] Recommends configuration revert, not infra scale-up.
- [-1] Recommends scaling fusion to handle the flood (treats symptom).
