# Qwen4 two-pass coding evidence

[Read the full report](../../docs/qwen4-two-pass.md) · 29 December 2026

The [identity file](identities.json) links the 900-update adapter to its [training records](https://github.com/LeoStehlik/qwen-strix-halo/tree/main/experiments/qwen4-t2-2026-12-29). The Q8 runs used OpenCode 2.6.7 and the same Q8_0 and BF16 PLE base. The archived Titus runs used Q4 and OpenCode 2.3.2. The [caption run](action/) used the same worker with a new adapter, identified in its [receipt](action/receipt.json). The synthetic starter task is public. Private session inputs, generated reasoning and submissions are excluded.

| Directory | Units | What can be checked |
| --- | --- | --- |
| [ticket](ticket/) | One record per HTTP request and a list of native segments within it | WrenLore member picker, shared fixture, one hour at xhigh per arm, snapshots, native timing, patch grades and final API usage |
| [low](low/) | One SQLite job, request counters, one entry per saved reasoning part in the repeat scan | Shortest practical follow-up at low effort, 25-minute cutoff, historical comparisons, repeated positions and overlap |
| [repetition](repetition/) | 6,180 aligned decisions, conditional scores for the first 248 positions of an exact copy, grouped controls and shorter free continuations | Forced-path agreement, sampler calculation, mixer ablation and control comparisons |
| [action](action/) | One new low-effort ticket after 72 additional training updates | Prompt and case generator, worker totals, external grades, new tests on the starter and patched modules |
| [retry](retry/) | Matched SQLite repeat after the 72 updates | Same starting request, source snapshots, quality checks, session and worker tokens, exact copies |
| [high](high/) | Same revised adapter and SQLite ticket, high reasoning | Time to first edit, source snapshots through 45 minutes, quality at the end, exact copies, worker output and independent checks |
| [Talus comparison](talus/) | Four archived Titus patches graded against the same newer SQLite checks | Per-case agreement, first-edit time, adapter weights and cost of additional tokens |
| [Mixer and layer controls](mixers/) | Four interventions on the revised adapter plus one pass | Copied spans, tool calls, matched next-token scores and the effect of prior copies at equal prompt length |

The HTTP request sequence includes the title. Job token totals for SQLite and captions exclude it. A native segment can end when the server closes reasoning, before the HTTP request ends. Use `segments[].output` for worker totals, `completion` for reported API usage and `reasoning` for its reasoning subset. Interrupted responses can lack final usage. Read and decode durations in these records are in milliseconds. Control hashes establish equality of the logged values at their printed precision.

## Offline checks

From the repository root with Python 3.11 or later run

```sh
python3 -ISB scripts/verify_qwen4_t2.py
python3 -ISB results/qwen4-t2-2026-12-29/repetition/verify.py
python3 -ISB results/qwen4-t2-2026-12-29/action/verify.py
python3 -ISB results/qwen4-t2-2026-12-29/retry/verify.py
python3 -ISB results/qwen4-t2-2026-12-29/high/verify.py
python3 -ISB results/qwen4-t2-2026-12-29/talus/verify.py
python3 -ISB results/qwen4-t2-2026-12-29/mixers/verify.py
python3 -ISB scripts/count_tandems.py --self-test
python3 -ISB scripts/qwen4_copy_figure.py | cmp - docs/qwen4-copies.svg
```

The [repeat counter](../../scripts/count_tandems.py) also accepts a JSON array of integer token IDs on standard input. Run it separately on each segment to avoid inventing a cycle across unrelated replies. One complete period counts as the initial occurrence. The matched positions after it include any partial final copy. The published counts and chart can be checked without sharing the original text. Independent extraction of those counts from the original session would require the original IDs.
