# Investigation Results

Each subdirectory holds the raw artefacts of one OpenSRE investigation run
against a chaos scenario:

```
results/<scenario>/
├── inject.log     # output of inject.sh
├── run.log        # full opensre investigate stdout (phases, tool calls, evidence)
├── rca.json       # structured RCA document (root_cause, report, problem_md)
└── cleanup.log    # output of cleanup.sh
```

These are raw artefacts; the human-written analysis (what OpenSRE got right
or wrong vs. ground truth) lives in the matrix in the top-level
[README](../README.md). The expected outcome for each scenario is in
`scenarios/<name>/expected_rca.md`.

The runner (`scripts/run-all-investigations.sh`) wipes the per-scenario
folder at the start of each run, so the artefacts here always reflect the
most recent execution.
