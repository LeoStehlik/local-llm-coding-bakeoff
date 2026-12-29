# Where Qwen4 lost time against Talus + Titus

29 December 2026 · Skeptikal Strata on AMD Strix Halo

**The second Talus patch failed the same 22 final-value cases as our Q8 high patch.** Both scored 14/14 on the original SQLite ticket. The difference we can defend most clearly is how long it took the models to act.

We applied each archived source patch to a clean copy of sqlite-utils at `8c3da23` and ran the same independent [write checks](../../../tasks/upsert/check_upserts.py) and [three-update probe](../../../tasks/upsert/order_probe.py). No model ran for this comparison. The first four rows below are new offline grades of old code. The last two use the existing Q8 receipts.

| SQLite implementation | First edit | Handover or cutoff | Original score | Final values | Ordered writes | Revision counts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Talus + Titus, Dec 5](../../../patches/titus-t2/upsert-talus-native-original.patch) | 9m03s | 21m54s | 14/14 | 104/104 | 104/104 | 7/7 |
| [Talus + Titus, Dec 6](../../../patches/titus-t2/upsert-talus-native-repeat.patch) | 12m14s | 22m08s | 14/14 | 82/104 | 28/104 | 4/7 |
| [Strata + same Titus, Dec 6](../../../patches/titus-t2/upsert-strata-native-repeat.patch) | 29m33s | 60m cutoff | 14/14 | 104/104 | 52/104 | 4/7 |
| [Talus + Titus with drafting](../../../patches/titus-t2/upsert-talus-mtp.patch) | 14m21s | 45m16s | 14/14 | 91/104 | 28/104 | 4/7 |
| [Revised Skeptikal Q8, low](../retry/) | 9m28s | 18m26s | 13/14 | 104/104 | 104/104 | 7/7 |
| [Revised Skeptikal Q8, high](../high/) | 35m33s | 60m cutoff | 14/14 | 82/104 | 28/104 | 4/7 |

The December 5 and low patches matched across all 104 recorded cases and all seven revision checks. Low still missed a generated primary key in the legacy backend. The December 6 native Talus repeat and high matched on every recorded field in both sets and on both three-update examples. Both grouped rows by supplied columns across a batch. For three writes to one key they ran rows 1, 3, 2 and left the wrong value. Identical outcomes on these checks do not imply identical code.

## The 23m19s before the first edit

Compare the second native Talus run with our high run. Both used high reasoning without drafting. The clock stops at the first successful source edit.

| Through first edit | Talus + Titus, Dec 6 | Skeptikal Q8 high |
| --- | ---: | ---: |
| OpenCode output tokens | 24,147 | 55,265 |
| Worker output tokens excluding title | 24,164 | 57,152 |
| Worker decode tok/s | 36.49 | 31.52 |
| Prompt processing | 56.41 s | 304.56 s |
| Generation | 662.22 s | 1,813.42 s |

At Talus's measured rate the extra 32,988 worker tokens cost **15m04s**. Generating our volume at the lower rate adds **4m07s**. Prompt processing adds **4m08s**. The residual is under a second. The split holds Talus's rate fixed first. It describes the time spent and cannot predict a fresh trajectory. Q8 worker totals include an overlapping 1,905-token response absent from the saved client steps.

Our high run generated more tokens before editing than either Talus run needed for its entire handover. On high, one long response before the first edit and another afterwards hit their respective thinking limits while repeating the same 1,382-token passage. We found no comparable exact repeats in the four saved Talus sessions, including a [timeout with a different frontend](../../../docs/talus-native-repeat.md).

## Which design changed?

Both implementations repeat layers 12–27. We inspected the [actual checkpoints](layout.json). Titus alesha-v3 uses a rank-128 entry into the repeat and rank-128 mixers at layers 15, 19, 23 and 27. All 202 stored LoRA output matrices are zero. Our adapter has rank-32 mixers at all 16 layers and 56 nonzero LoRA output matrices. The two designs feed different information into the second pass.

The [original Q8 replay](../../../docs/qwen4-two-pass.md#how-hard-was-it-to-escape) implicated the learned mixers on one supplied failure. It used the initial 900-update adapter. The high result here used the revised adapter after another 72 updates. The earlier [Strata comparison](../../../docs/strata-native-repeat.md) already showed a delay with the same Q4 weights and Titus adapter. The archives cannot isolate the adapter, quantisation, engine or client. Talus used UD-Q4_K_XL with OpenCode 2.3.2 and adaptive prefill up to 16,384. Our Q8_0 and BF16 PLE job used OpenCode 2.6.7 and 4,096-token chunks. The original seed was uncontrolled.

## Reproduce the arithmetic

Run `python3 -ISB verify.py` here. It checks the [patch results](archive.json), fixture hashes, matching per-case records and elapsed-time split. The [17 native Talus requests through first edit](talus-edit.json) follow the original cost calculation. The high counters come from the [existing receipt](../high/receipt.json).

To regrade the four public patches, run `regrade.py` from an empty scratch directory with `SQLITE_UTILS_REPO` set to an existing sqlite-utils checkout containing the pinned revision. It uses the original Docker image by digest with networking off. To reproduce the layout summary locally, pass the two original safetensors files to `inspect_adapters.py` in Titus then Q8 order. No weights or private model text are included.
