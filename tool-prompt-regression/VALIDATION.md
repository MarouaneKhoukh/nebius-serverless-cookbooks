# Validation · November 28, 2026

## Repeat run on November 28

A fresh Job on one preemptible H100 finished as **Completed** in 12 min 3 s (14:16:15–14:28:18 UTC). The worker took 218.24 s including model load. The attached GPU price cap was verified at $2.50/GPU-hour. It processed all 2,000 pairs with zero reused batches. Both downloaded prediction files matched the November 25 exports byte for byte, including every raw model response.

## Original live run on November 25

One price-capped preemptible H100 Job in `eu-north1` finished as **Completed**. It used `gpu-h100-sxm` / `1gpu-16vcpu-200gb`, 100 GiB of disk and a one-hour timeout. The attached policy was verified against the approved $2.50/GPU-hour ceiling. The ceiling is a limit; we did not measure an invoice amount.

We ran the README upload, dry run and submission with the bundled data and both shipped prompts. The worker and launch files are from revision `131b0e82f151aad1863aad18a66f45389b6ac73c`. vLLM `v0.19.1` loaded `Qwen/Qwen3-4B-Instruct-2507` at `cdbee75f17c01a7cc42f958dc650907174af0554`. Settings were greedy decoding, seed 42, eight output tokens, BF16 and 32 paired requests per checkpoint.

| Measured interval | Duration |
| --- | ---: |
| Job creation to completion, including provisioning and image pull | 12 min 11 s |
| Worker start to both final exports, including model load | 217.14 s |

Job creation was 13:49:42.976 UTC and completion was 14:01:53.562 UTC. The final worker summary was `{"paired": 2000, "new": 2000, "reused": 0, "worker_seconds": 217.14}`.

## What changed

| Exact tool-name match | Current prompt | Candidate prompt |
| --- | ---: | ---: |
| Correct / 2,000 | 1,972 | 1,969 |
| Accuracy | 98.60% | 98.45% |
| Invalid menu responses | 0 | 5 |

Both prompts were right on 1,964 requests and wrong on 23. The candidate fixed five and regressed on eight, a difference of −0.15 percentage points on this slice. One additional request switched between two incorrect answers. All 4,000 raw responses were independently decoded against their original menus and the paired counts matched the report.

The [report](examples/review/report.html), [changes CSV](examples/review/changes.csv), [summary](examples/review/summary.json) and both original prediction exports are bundled. From this folder, regenerate them without a cloud account:

```bash
python3 report.py --current examples/current.jsonl.gz --candidate examples/candidate.jsonl.gz --output report
```

## Offline and recovery checks

`python3 -m unittest discover -s tests` passed all 10 tests. They cover paired scoring, invalid responses, incomplete or duplicate inputs, HTML escaping, cap enforcement at the launcher, hidden references and checkpoint reuse. In the controlled failure test, the second prompt failed partway through a 35-case run. A fresh invocation reused the first 32 paired cases and recomputed the final three. The live Job finished in one attempt; preemption was tested locally by simulation.

The six pinned Toucan shards reproduced the distributed input byte for byte. Data provenance, licensing and the rebuild command are in [data/SOURCE.md](data/SOURCE.md).
