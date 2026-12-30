# One method, four original attempts and a follow-up

We asked Qwen4 to add [`Table.get_many`](task/prompt.txt) to [sqlite-utils at 8c3da23](https://github.com/simonw/sqlite-utils/tree/8c3da23ae856055a67bb5325364e52fde8074ec4). The caller can supply keys one at a time. The method has to return independent dictionaries in order, keep duplicate keys and misses in place, let SQLite do the comparisons and avoid a round trip for every row.

## Why these four runs

Our starting question was whether an early two-pass adapter would make useful changes sooner than the final one. We tested the [seven saved checkpoints on the earlier failing request](https://github.com/LeoStehlik/qwen-strix-halo/tree/main/experiments/qwen4-early-2026-12-30/). Only updates 25 and 100 requested a tool within the budget on **both** seeds. We chose the earliest of those to pass the short programming checks as our primary candidate. Update 25 passed all fourteen.

Before starting any of the four agent runs, we fixed the order and the cutoff. We used one fresh attempt per profile, the same prompt and one checkout each. We gave no hints after launch.

1. Update 25, the primary two-pass candidate.
2. Stock single pass with depth-three multi-token prediction (MTP), the everyday configuration we wanted it to beat.
3. Update 100, which asked for a tool quickly in both saved-turn replays.
4. Update 900, the final export of the original run.

We chose to include 100 and 900 before update 100’s short coding checks had finished. No result from this ticket influenced that choice. We checked the recorded adapter training and development examples for the exact task and the strings `get_many`, `sqlite_utils` and `sqlite-utils`. We found none. We cannot rule out similar examples in the base model’s pretraining.

## Why we tried a fifth configuration

After seeing the empty patches from 25 and 100, we set up one follow-up before scoring 900. We picked 25 because it retained the short programming skills and produced no detected long copy on this ticket. Then we applied the same [72 additional updates we had tried on 900](https://github.com/LeoStehlik/qwen-strix-halo/tree/main/experiments/qwen4-t2-2026-12-29/continuation/). We reduced the strength of the learned mixers and used a second set of examples that taught the model to end its reasoning, take action and recover after repetition. The final adapter is labelled `25p72` in the files. It had 97 updates in total.

We chose the parent using the initial results on this ticket. We kept the ticket, tests and agent responses out of training. We tried the final adapter once, from the original source with a fresh agent. We required a handoff within the same 25 minutes and a patch that passed all 20 independent checks and the upstream suite. The grading time falls outside the budget. This is an exploratory follow-up. Comparing it with update 100 changes the training data, objective and mixer strength as well as the update count.

## What the timer includes

| Setting | All attempts |
| --- | --- |
| Agent | OpenCode 2.6.7 in a fresh home on a separate Linux machine |
| Source checkout | sqlite-utils 8c3da23ae856055a67bb5325364e52fde8074ec4 |
| Environment | Offline container, local tools and the same model endpoint via a private socket |
| Client limits | 131,072 context tokens, 32,768 output tokens per request |
| Sampling | Low reasoning effort, temperature 0.2, top p 0.95, top k 20, no sampling seed supplied |
| Inference | One AMD Ryzen AI Max+ 395, Radeon 8060S, 128 GB shared RAM, one Qwen4-35B-A3B Q8_0 and BF16 PLE worker at a time |
| Engine | December 29 binary `ff1c55ae`, 262,144-token context, INT8 KV cache, prefill batch 4,096 |
| KV reuse | Six prompt checkpoints, four parked slots, 8,192 MiB, disk spill off |
| Time limit | 1,500 seconds from starting the container |

The relay recorded the incoming byte count, a digest of the original request body and a digest of the tool schemas. It kept the model label seen by the client fixed. For two-pass runs it sent the request to the two-pass worker. All requests carried `reasoning_effort=low`. For a request with the full 32,768-token allowance, the server reserves a quarter for the reply, leaving up to 24,576 reasoning tokens even on low. This is a per-turn budget. OpenCode also issued requests with smaller allowances, which are recorded individually.

The model was loaded before the clock started. The clock includes installing the checkout from local files, starting OpenCode, model work, tool calls, tests and the final handoff. A timeout counts as the full 25 minutes. We also retained raw elapsed times, independent of cleanup. Running the grader after the agent exited is outside this clock.

All the adapters used the same two-pass worker without drafting. It revisits layers 12 through 27. The stock configuration used MTP. Differences from stock include both the extra layer work and the drafting difference. The comparison among the adapters holds that part fixed. The December 29 executable lets us compare training checkpoints without introducing Goldcrest’s later prefill changes.

## How we graded a moving patch

Every two seconds we looked for a changed diff in tracked files under `sqlite_utils/`. We saved each new nonempty source state and made a final observation after exit. Our **first edit** time is the first such observation. A change could have happened between observations, and a new untracked file could be missing until exit. A long tool call can change several files between samples. These timestamps measure the checkout. The tool timestamps record events on the OpenCode session’s clock, which starts a little later. The [timeline](timeline.svg) adds that offset back before plotting each event against the container clock. An event is a point in time. Its mark does not show the duration of a call.

We applied each sampled source patch to a clean copy of the original revision and ran the same [20 independent tests](task/test_get_many_hidden.py). **First green** means the earliest captured state within the time budget that passed all 20. A later patch can break a passing implementation. The final grade uses the actual submitted patch, including any new files under `sqlite_utils/`. We applied no changes to tests when measuring it.

We then ran the original project suite. Separately, we applied the submitted tests and ran the test files supplied or modified by the model. This last number is for the files, which can include older tests. It does not raise an acceptance score. For an unfinished attempt we score whatever source the agent left on disk. A partial solution and a handoff are separate outcomes.

We checked the [grader itself](measurements/grader-controls.json) before the runs. All 20 checks failed on the untouched tree. The [reference implementation](replay/reference.txt) passed 20. Forcing it to fetch one row at a time passed 18. Both bulk-query checks caught the excess reads. The checks include a nine-variable SQLite limit for two-column keys, case-insensitive text, numeric affinity, quoted identifiers, an iterator with a consumption limit and independent dictionaries for duplicate results. These are behavioural samples, with no claim of exhaustive coverage.

After grading, we repeated one failing check on the unchanged stock submission. For [this diagnostic](measurements/connection-limits.json) we set the connection limit to 9, 33 and 34. Only the limit and the assertion that reads it back changed. Each test ran in a separate process with its own in-memory database. This experiment had no effect on the original grade.

## What the token counts include

**Main session** totals come from completed OpenCode steps. We add visible output and reasoning exactly once. ISO timestamps with UTC offsets, step counts, categories of tool calls, sampled patch digests and raw counters are in [measurements](measurements/). We matched each step to a single request by prompt tokens, reused tokens, total output and reasoning tokens. An HTTP call can have a tool schema and still be absent from the step events. For example, stock request 18 had the same tools as the main session, a 19,660-token cap and 3,273 generated tokens. It started seven milliseconds after request 17. It contributed to total client usage and was absent from the completed steps. We classify it by those facts without guessing its purpose.

**Worker output** sums generation counts from the server at the end of each request. It includes every extra call and the actual partial output on a timeout. We reconcile those lines with HTTP usage where present. Worker output is a count of tokens produced, including reasoning. It excludes rejected speculative drafts. The verifier reports accepted and proposed drafts separately for requests that returned timing data. A response can supply final usage just before the connection closes. We retain that usage even if the relay saw a cancelled stream.

For example, update 25 finished 21 main steps totalling 35,664 tokens. Another call used 18. The two requests still open at the cutoff had generated 4,385 and zero tokens. Together they cost 40,067 output tokens. Our prefill and decode time subtotals cover only calls with completed timings. We use the container clock to compare the cost of the whole job.

The local socket bridge logged connection resets. We kept each run’s warning count and checked it against the request records. All 157 requests in the five runs returned HTTP 200. Of those, 149 reached the stream’s end marker and reported usage. The relay marked 31 of those streams cancelled even though they had supplied both. The eight requests without final usage were at the time limits. No request body appeared twice within a run. We cannot assign every transport warning to a specific request or rule out an effect on time.

We also checked persisted reasoning segments in memory for consecutive copies using the [same 64-token minimum period](../../scripts/count_tandems.py) as in the earlier study. We re-encoded each individual segment with the worker’s tokenizer. Display formatting can change edge tokens, so these counts are separate from the worker counters. We checked each reported cycle against the saved text as well. A round trip through the tokenizer still finds the original 2,174-token cycle, nine consecutive copies and 18,644 positions after the first. As a secondary check, `repeat_256` counts the union of later matches at least 256 tokens long, with no overlap between the earlier and later windows. Unlike the native saved-prompt diagnostic, this check cannot exclude text copied from prompts. Neither detector measures paraphrases. We retain only numeric summaries here.

A tool loop can span many successful calls. For each run we numbered the actions from one. The `first_occurrences.argument` array points to the first identical combination of tool name and JSON input, with object keys sorted. Likewise `result` compares tool name, completion status and returned output, and `message` compares the visible text parts in their own sequence. A repeat therefore reveals equality without publishing the text. A repeated read can be useful when the file changes. We checked returned results separately. The verifier can check the structure and count these labels. It cannot verify the original private text from them.

The acceptance suite and the patches can be [replayed on CPU](README.md#replay-a-patch). The private model histories and unpublished candidate adapter weights remain outside the repository. One attempt per profile, no paired random seed, one ticket. Treat even a large difference in time as an observation on this task.
