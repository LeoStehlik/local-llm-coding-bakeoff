# Qwen4 needed 33m50s to write a SQLite method. Our old test stopped at 25 minutes.

30 December 2026 · Qwen4-35B-A3B Q8_0 and BF16 PLE · Goldcrest on Radeon 8060S · OpenCode 2.6.7

We asked Qwen4 to fetch rows in batches from SQLite. At 25 minutes neither run had edited a file. We let both spend the same 65,536 tokens. One pass ran out at 27m04s with an empty patch. At 33m50s the two-pass worker had generated 59,967 tokens and written a method that passed all 20 hidden checks. It ran out at 37m25s without the requested tests or handoff.

Our old cutoff would have hidden the working patch. We kept the 2.85 MiB adapter for coding trials. The fast single-pass model is back in service. We saw one strong result on one method. A separate table-name test found a bug, and the two-pass worker needed about ten minutes longer to spend its token allowance.

## One SQLite method, the same allowance

The [ticket](task/prompt.txt) asks for `Table.get_many` in sqlite-utils. Given an iterable of keys, return the rows in order. Keep duplicates. Return a placeholder for every miss. Support quoted names, composite keys, database collations and the connection’s limit on bound parameters. The method must yield a batch before asking its caller for the next one.

We ran both profiles with the same experimental executable. One loaded a 2.85 MiB adapter trained for 40 updates. It repeated layers 12 to 27 and read the first result through five learned connections. The other ran one ordinary pass. We kept reasoning at **low** on both. Both had the same tools, initial messages and clean source tree. We disabled speculation for both and allowed **65,536 generated tokens** each, counting reasoning, tool calls and auxiliary requests.

| SQLite ticket | One pass | Rank-16 two-pass |
| --- | ---: | ---: |
| Hidden acceptance checks | 0/20 | 20/20 |
| Upstream tests | 1,519 passed, 16 skipped, 0 failed | 1,519 passed, 16 skipped, 0 failed |
| Tests the agent added | None | None |
| First sample passing all 20 | None | 33m50s |
| First observed source edit | None | 33m00s |
| Completed output by that sample | None | 58,559 |
| Status at 25 minutes | Running | Running |
| Score at 25 minutes | 0/20 | 0/20 |
| Completed output at 25 minutes | 59,372 | 41,195 |
| End of run | Token limit | Token limit |
| Elapsed time | 27m04s | 37m25s |
| Generated tokens | 65,536 | 65,536 |
| Of which reasoning | 61,643 | 56,971 |
| Generated tokens per decode second | 44.94 | 33.00 |
| Request count | 20 | 31 |
| Tool actions | 24 | 43 |
| Distinct tool inputs | 24 | 43 |
| Compactions | 0 | 0 |
| Segments with a consecutive repeat | 0 | 0 |

We sampled the working copy roughly every two seconds. First edit means we saw a change to library source. The token figures at the samples count completed responses, so they leave out any reply already in progress. At 25 minutes we graded the last observed implementation or the final submission if the run had ended. The elapsed time includes the OpenCode container and its tools. Worker startup and independent scoring happen separately.

[One-pass receipt and empty patch hash](measurements/one.json) · [Two-pass patch](patches/two.patch) · [Hidden tests](task/test_get_many_hidden.py)

## What the tests caught

The [first edit](patches/import-only.patch) at 33 minutes added an import. It still scored zero. Fifty seconds later Qwen4 added the method. It gave each key a position, joined the batch to the table and used the positions to put matches and misses back in order. SQLite handled collations and type conversions. The method passed the checks for duplicates, composite keys, lazy consumption and splitting a batch at the connection's parameter limit. The project suite also passed on the unmodified checkout, so that suite alone could never tell us whether the new method worked.

After grading, we tried three extra table names. The model used `_k` for a temporary result inside its SQL query. With a real table called `_k`, SQLite resolved the name to the temporary result and reported a missing column. The grading reference made the same mistake with its own name, `__input`. Both passed two of the three extra cases. We kept these checks outside the original score and left both implementations untouched.

## What changed when we gave it 45 minutes?

The extra time applied only to the two-pass session. All 33 saved message records matched, as did the starting patch. We sent one word, “Continue.” The original clock included about 66 seconds to restart and about 73 seconds to reread the prompt.

After six more tool actions the patch was byte-for-byte identical. The checkout still had no new pytest file and the agent had yet to hand over the work. The six complete responses added 6,771 tokens. The worker logged another 1,699 on the call interrupted by the timer. These extra tokens are excluded from the matched comparison.

[Continuation receipt](measurements/continued.json) · [Additional table-name tests](task/test_names_after.py) · [Results](measurements/names-after.json)

## Did it still repeat?

The long copy we saw in December’s UPSERT test did not recur. Neither run repeated a passage of 64 tokens or more back to back in the recorded reasoning segments, or reused a 256-token span within one segment. Each of the 24 one-pass tool inputs was distinct. So were all 43 two-pass inputs. One pass still spent 94.1% of its output on reasoning. Two passes spent 86.9%. We counted every worker response, including the 1,704 tokens in two-pass request 24 that were absent from the main step events. Neither client database recorded a compaction.

These counts distinguish copied output from repeating a tool request. A model can keep reading the same file without ever generating a repeated paragraph. [How we counted](METHOD.md) explains what the counters can miss.

## What the extra traversal costs

| Where time went | One pass | Two passes |
| --- | ---: | ---: |
| New input tokens | 201,763 | 267,445 |
| Reused input tokens | 354,246 | 1,077,845 |
| Prefill | 152.25 s | 241.90 s |
| Decode | 1,458.42 s | 1,985.64 s |
| Everything else | 13.74 s | 17.40 s |
| Total | 1,624.41 s | 2,244.94 s |

Everything else is elapsed time less the worker's prefill and decode times. It includes running tools, preparing prompts, building checkpoints and waiting for responses.

[The adapter experiment](https://github.com/LeoStehlik/qwen-strix-halo/tree/main/experiments/qwen4-light-2026-12-30/) includes the closed-gate test, training records and both sides of the short repair comparison. This ticket was held out of training and checkpoint selection. It has appeared in our [earlier study](https://github.com/LeoStehlik/local-llm-coding-bakeoff/tree/e2f2927925a44d59bcb3fd1138c2f57f9351337e/results/qwen4-early-2026-12-30/). This is one new run per arm with no fixed sampler seed. We cannot attribute the difference to rank, update count or a particular training change in isolation.

## How much weight should one run carry?

We have one success on a held-out task. Our [earlier single-pass run](https://github.com/LeoStehlik/local-llm-coding-bakeoff/tree/e2f2927925a44d59bcb3fd1138c2f57f9351337e/results/qwen4-early-2026-12-30/) reached 19/20 with speculative decoding and made its first edit in about 16 minutes. It generated 80,869 tokens in 25 minutes, more than the entire allowance here. Today we turned drafting off on both arms so they used comparable settings. The unseeded single-pass result changed substantially. One trial cannot establish how often either worker will deliver a useful patch. The earlier Titus runs used UPSERT, a different ticket.

## Verify the result

Run `python3 -ISB verify.py` here to check the receipts and recompute the comparison. To test the agents' code against the pinned source, use the [replay instructions](METHOD.md#replay). The task, tests and patches are public. The adapter and modified engine remain in the lab.

[One-pass measurements](measurements/one.json) · [Two-pass measurements](measurements/two.json) · [Grader controls](measurements/grader-controls.json)
