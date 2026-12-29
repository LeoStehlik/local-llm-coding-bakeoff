# Qwen4 got past the loop and missed one SQLite case

29 December 2026 · Skeptikal Strata on AMD Strix Halo · OpenCode 2.6.7 · low reasoning

**The original run never changed the source. The revised adapter produced a working implementation in 10m19s and finished in 18m26s. It still had a bug.** I would keep the adapter for development and send the patch back.

| Same SQLite ticket | [Original two-pass](../low/upsert.json) | [Two-pass after 72 more updates](receipt.json) |
| --- | ---: | ---: |
| First source edit reported by OpenCode | None | 9m28s |
| Container time | 25m cutoff | 18m26s, completed |
| Tool actions | 11 | 43 |
| Task requests, excluding title | 12 | 43 |
| Native generated tokens, excluding title | 42,439 | 21,464 |
| Consecutive exact repeats, copied positions | 31,557 | 0 detected |
| Largest input to one worker step | 51,879 | 62,379 |
| Worker time reading prompts | 155.78 s | 343.47 s |
| Worker time generating | 1,336.90 s | 679.49 s |
| Decode tokens per second | 31.74 | 31.59 |
| Independent acceptance | No patch | 13/14 |
| Existing regression tests | No patch | 157/157 |
| Final row contents / ordered writes | No patch | 104/104 each |

Worker output fell **49.4%**. The revised run spent 657 seconds less generating and 188 seconds more reading. The model made more calls, spent much less time in each long response and reached handover. The original job was cut off, so its completion time remains unknown.

We counted 16 saved reasoning segments long enough to contain adjacent copies of 64 or more tokens. The largest was 2,601 tokens. None reproduced the original long exact repeats. This is one attempt per adapter, with all three training changes applied together. It is enough to show a completed attempt on the failing ticket. We cannot estimate how often the loop will recur or assign the change to a particular part of training.

## Where the patch fell short

The first sampled source change arrived at 9m29s, just over a second after the agent reported its edit. The second sample at 10m19s contained the final implementation. We graded that copy independently while the model worked. Its source hash matched the source at handover. The agent received no feedback from our grader.

With the legacy backend, the patch computed a primary key from the record, then looked up that key in the original input dictionary. The input did not contain `pk`. [The failing check](../../../tasks/upsert/acceptance.py) raised `KeyError`. A focused rerun passed with the native backend and reproduced the failure with the legacy one.

The agent added nine test functions covering 17 cases. Twelve failed on the original code and all 17 passed on its patch. They missed the generated-key case. The patch also passed both repeated-key ordering probes, all 104 checks of intermediate writes and all seven revision-count checks.

The performance trade-off is separate. The required homogeneous case stayed batched. For 100 records changing one set of fields followed by 100 changing another, the implementation emitted 200 single-row statements. Grouping consecutive records that share fields would reduce that cost.

## Why the client and worker totals differ

The worker generated 21,477 tokens including a 13-token title. Of the 43 task requests, 41 used a 32,768-token ceiling. Their prompt, completion and reasoning counts correspond in order to the 41 saved assistant records. Those add up to 20,250 generated tokens, including 12,829 reported as reasoning. Two overlapping requests had a 19,660-token ceiling and generated another 63 and 1,151 tokens. We include those 1,214 tokens in the cost of the task. The counts establish the difference. We did not establish why OpenCode issued those calls.

## What we held fixed

Both runs start from [the same sqlite-utils commit](https://github.com/simonw/sqlite-utils/tree/8c3da23ae856055a67bb5325364e52fde8074ec4). The [ticket](../../../tasks/upsert/prompt.txt) asks that a missing field leave an existing value alone, while an explicit `None` must set it to SQL NULL. Records must keep their input order, including repeated keys across batches. We asked for tests and a short handover.

We used a clean checkout and a fresh OpenCode 2.6.7 home each time. The agent ran in a container with no external network. The same Q8_0 and BF16 PLE worker ran two passes on one AMD Strix Halo. Both jobs used the low reasoning setting, temperature 0.2, top-p 0.95, top-k 20, no drafter, a 131,072-token client context and a configured 32,768-token maximum output. Each container had 1,500 seconds, including startup. Model loading is outside the clock.

The original adapter had 900 updates. We used the final checkpoint of the [72-update continuation](https://github.com/LeoStehlik/qwen-strix-halo/tree/main/experiments/qwen4-t2-2026-12-29/continuation) with unchanged weights since the [caption task](../action/). The worker executable and model settings matched. The first coding request matched byte for byte at the client relay. We did not set a sampling seed. The requests diverged immediately after the first task response. Their later tool results differ.

## What the counters mean

* The first edit clock starts at OpenCode session creation. A two-second poll samples diffs under `sqlite_utils/`. Test edits, text saying the code is fixed and tool calls that failed to change the source do not count.
* Worker token totals exclude the automatic title, include partial output interrupted at cutoff and count generated reasoning. An HTTP client may receive no usage data for its final request. Native read and decode times come from worker logs.
* We re-encode each saved reasoning segment separately before applying the [repeat counter](../../../scripts/count_tandems.py). It counts positions after the first occurrence of the longest adjacent exact copy with a period of at least 64 tokens, including a partial final copy. We add the per-segment counts. A zero does not rule out shorter cycles or repeated ideas.
* The [14 acceptance checks](../../../tasks/upsert/acceptance.py) and 157 existing regressions run against a clean copy with only the source patch applied. The model cannot see the hidden tests in its checkout. We score any available implementation independently of whether it finished its handover.
* The [batch probe](../../../tasks/upsert/batch_probe.py) counts statements over 200 records. The [ordering probe](../../../tasks/upsert/order_probe.py) checks repeated keys, including the integer and string forms of the same key. The [104-case check](../../../tasks/upsert/check_upserts.py) compares both the final values and every write against sequential expectations. Seven additional cases count per-row revisions. These probes are separate from the 14-point score.

## Check the records

Run `python3 -ISB verify.py` here with Python 3.11 or later. It compares [this attempt](receipt.json) with the [original](../low/upsert.json) and checks hashes, sampling, tool counts, repetitions and worker totals. The verifier reads the published counters. Reconstructing the extraction requires the private session. We exclude raw model text, submitted code and weights.
