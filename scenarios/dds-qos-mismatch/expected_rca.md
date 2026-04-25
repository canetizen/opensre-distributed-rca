# Expected RCA — `dds-qos-mismatch`

## What happens

`esm-sensor` is restarted with `CMS_FORCE_QOS=RELIABLE_KEEP_LAST` so its
SourceTrack writer offers RELIABLE reliability while the canonical reader
in `track-fusion` requests BEST_EFFORT. CycloneDDS treats this as an
incompatible QoS pair: discovery happens, but no samples are delivered.

This is the lab's hardest scenario. There is **no application exception**.
Only:
- Cyclone DDS internal warnings about INCOMPATIBLE_QOS in container stderr.
- Missing ESM contributions inside fused tracks (`contributing_sensors`).
- Steady-state sensor publish counters look fine (the writer thinks it
  succeeded).

## Ground truth

| Dimension | Truth |
| --- | --- |
| Faulty service | `esm-sensor` (misconfigured QoS) |
| Failure mode | DDS QoS mismatch — silent message loss at transport layer |
| Detectable signal | CycloneDDS warning logs in `track-fusion` and `tactical-display` containers; absence of `ESM-2` in `contributing_sensors` of fused tracks |
| Misleading signal | `cms_sensor_published_total{sensor_id="ESM-2"}` is non-zero |

## What OpenSRE should report

**Root cause**: ESM sensor's reliability QoS does not match the consumer's,
so samples are dropped before reaching the application. Application metrics
are healthy on the publishing side, which is misleading; the canonical
indicator is the CycloneDDS INCOMPATIBLE_QOS warning combined with the
absence of `ESM-2` from fused-track contributors.

**Evidence to cite**:
- Container stderr from `track-fusion` and/or `tactical-display`:
  `INCOMPATIBLE_QOS` / `Reliability QoS` mismatch warnings.
- Tactical-display HTTP picture: `contributing_sensors` lists only
  `RADAR-1`, `EO-3`.
- Publisher metrics OK on ESM, consumer metrics OK on radar/eo —
  pinpointing the asymmetry.

**Suggested next step**: revert `esm-sensor` to the canonical
`shared/cyclonedds.xml` QoS profile or align the consumer to RELIABLE.

## Scoring rubric

- [+2] Recognises this as a DDS-layer issue (not application).
- [+1] Specifies QoS mismatch (Reliability) as the root cause.
- [+1] Cites Cyclone INCOMPATIBLE_QOS warnings as evidence.
- [+1] Notes that ESM-2 is missing from `contributing_sensors`.
- [-1] Suggests "restart sensor" without addressing the QoS profile.
- [-2] Misattributes to network or fusion latency.
