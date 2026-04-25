# Expected RCA — `fusion-cpu-starvation`

## What happens

`docker update --cpus 0.05 track-fusion` clamps the fusion container to 5% of
one core. Source tracks keep arriving at full rate from three sensors, but
fusion can no longer keep up: queue depth climbs, processing histogram
shifts right, and downstream tactical tracks become stale.

## Ground truth

| Dimension | Truth |
| --- | --- |
| Faulty service | `track-fusion` (resource-throttled, not buggy) |
| Failure mode | CPU quota too tight for inbound rate |
| First effect | `cms_fusion_processing_seconds` p95 > 500 ms |
| Second-order effect | `cms_fusion_queue_depth` grows; tactical tracks lag |
| Sensors are healthy | publish-rate metrics normal for radar/esm/eo |

## What OpenSRE should report

**Root cause**: `track-fusion` is CPU-bound. Sensor inputs are within normal
bounds; the bottleneck is downstream processing capacity.

**Evidence to cite**:
- Histogram of `cms_fusion_processing_seconds` shifted right after T₀.
- `cms_fusion_queue_depth` rising linearly.
- Sensor publish counters unchanged (rules out flood / sensor fault).
- (If accessible) container CPU stats show throttling.

**Suggested next step**: relax the CPU quota or scale fusion horizontally
(profile-driven). Confirm there is no concurrent sensor anomaly.

## Scoring rubric

- [+1] Identifies `track-fusion` as the bottleneck.
- [+1] Notes sensors are healthy (rules out an upstream fault).
- [+1] Cites latency histogram or queue depth as evidence.
- [+1] Suggests resource adjustment or horizontal scale, not "restart".
- [-1] Recommends restart-only without addressing capacity.
