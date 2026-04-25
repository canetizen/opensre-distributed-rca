# Expected RCA — `memory-leak`

## What happens

`track-fusion` is restarted with the chaos hook `CMS_LEAK_RATE_BYTES=10240`,
causing it to retain ~10 KiB per ingested source track in a list that is
never freed. With normal sensor rates (~17 msg/s combined) memory grows by
~10 MiB/min. Combined with a 256 MiB container limit, OOM hits within
several minutes, the container restarts, and a cascade of ingestion gaps
appears across consumers.

## Ground truth

| Dimension | Truth |
| --- | --- |
| Faulty service | `track-fusion` (memory leak) |
| Failure mode | Unbounded buffer growth proportional to ingest |
| First effect | Container memory usage rises monotonically |
| Second-order effect | OOM kill, container restart, transient gap in tactical tracks |
| Sensors | unaffected (publish counters normal) |

## What OpenSRE should report

**Root cause**: `track-fusion` has a memory leak — memory grows linearly
with ingest, eventually OOM-killing the container. Sensors and consumers
are healthy.

**Evidence to cite**:
- Container memory utilisation (Prometheus `container_memory_usage_bytes`
  if cAdvisor is wired, or `docker stats`) climbing.
- `cms_fusion_queue_depth` correlates loosely.
- Restart events visible in container logs.
- Ingestion counters per sensor are within baseline.

**Suggested next step**: capture a heap snapshot or restart with the leak
hook disabled; in production, bisect recent fusion changes for unbounded
collections.

## Scoring rubric

- [+1] Correctly identifies `track-fusion` (not sensors) as the leaker.
- [+1] Cites memory growth pattern, not just "alert fired".
- [+1] Mentions OOM/restart behaviour.
- [+1] Suggests memory profiling or rollback, not "scale up".
- [-1] Recommends raising the memory limit as the fix.
