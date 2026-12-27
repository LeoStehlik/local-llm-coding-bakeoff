# Glimmer 1.5 on Strix Halo · When does a second pass pay for itself?

**27 December 2026 · Skeptikal Strata 2026.12.1 · AMD Ryzen AI Max+ 395, Radeon 8060S, 128 GB**

We gave Glimmer six rows to update. Its code executed eight updates. The final table was right, all 14 acceptance tests were green, and the patch had an elegant way of turning 200 SQL statements into two. A trigger recorded what the tests missed.

That is the most useful result from running our [two-pass Glimmer preview](https://github.com/LeoStehlik/skeptikal-strata/releases/tag/v2026.12.1) through two real SQLite tickets and a blind WrenLore pull request review. Across the three runs it generated **17,078 fewer tokens** and handed back the work **5m55s sooner** than our first Glimmer preview. It also passed two fewer SQLite checks. We would send that patch back for changes.

The strongest case for the loop came from a different job. On 72 short, checkable questions, two-pass Glimmer could answer immediately and get all 72 right. Stock needed its extended reasoning mode to match that score in our four runs. Skipping that reasoning saved 44 seconds across the set. **At either fixed reasoning setting, stock was faster.**

We shipped the trained adapter as an option. Our default remains native one-pass Glimmer R5.3. We would try two-pass first for a short answer with a known way to check it, or for a second opinion on code that just failed a test.

[Install the preview](https://github.com/LeoStehlik/skeptikal-strata/blob/v2026.12.1/docs/GLIMMER_T2.md#run-the-experiment) · [Measurements](../results/glimmer-t2/README.md) · [Reproduce the scores](./reproduce.md#glimmer-two-pass)

## The three repository tasks

We pinned OpenCode to 2.3.2 and used the same three tickets as our original Glimmer runs. We matched the executable and user prompt by SHA-256, the two SQLite starting commits, the WrenLore candidate and the review helper. T2 means the **released** two-pass adapter, trained on the Radeon. All three of its OpenCode sessions used xhigh. The 142 main requests specified a temperature of 0.2, top-p of 0.95, top-k of 20 and a limit of 32,768 generated tokens per call. Each patch had one hour. Inference ran on the Radeon. A separate machine ran the disposable repository checkouts and tests.

| Task | First preview | T2 | What changed |
| --- | ---: | ---: | --- |
| Partial bulk upserts | 14m05s · 14/14 | 16m21s · 14/14 | T2 took 2m15s longer |
| CHECK constraints | 27m29s · 15/15 | 23m24s · 13/15 | T2 saved 4m05s |
| Blind WrenLore review | 21m14s · Block | 17m09s · Block | T2 saved 4m06s |
| **Total** | **1h02m49s** | **56m54s** | **5m55s saved** |

| Main-session generation | First preview | T2 | Difference |
| --- | ---: | ---: | ---: |
| Upserts | 22,054 | 25,907 | +3,853 |
| CHECK constraints | 53,049 | 36,811 | −16,238 |
| Blind review | 25,485 | 20,792 | −4,693 |
| **Total** | **100,588** | **83,510** | **−17.0%** |

T2 made its first code edit at 6m09s on the upsert and 17m09s on the schema task. The first preview took 7m12s and 18m44s. On the upsert the earlier edit still led to a later finish.

Times include tools, tests the model ran and auxiliary work while the clock ran. Startup and the independent grader are outside the clock. Each time and difference is rounded separately using the recorded seconds. The token count includes reasoning once. Counting auxiliary calls as well gives 106,753 versus 88,102 generated tokens.

**These are historical comparisons.** The one-pass worker was the original native preview used on 19–20 December. We ran T2 on 27 December. There is one attempt per build per task. The runtimes differ, and even with identical user prompts the assembled prompts can differ. For example, the first review request had 7,499 fresh tokens in the original run and 7,505 in T2. We have no matching R5.3 one-pass repository run. These figures describe what those agents delivered. They cannot isolate the effect of the adapter.

The choice of baseline matters. Against the [22 December mixed-precision R5 runs](./glimmer-r5-qwen4-r2.md), T2 took **53 seconds longer** to return the two SQLite patches at the same 27/29. Add the review and it finished 4m33s sooner across all three. R5 needed manual help clearing a stalled test process during its timed review.

![One-pass preview versus T2 on two SQLite tickets and a blind WrenLore review](figures/glimmer-t2-coding.png)

## Six rows in, eight writes out

The [upsert ticket](../tasks/upsert/prompt.txt) asks for a very specific distinction. If a column is missing, keep its existing value. If it is present with a null, clear it. The order matters when two updates write to the same field on the same row.

The T2 patch groups consecutive records that supply the same columns. We tried 100 updates supplying id and a, then 100 supplying id and b. The first preview executed 200 statements. T2 executed two statements of 100 rows each. Both got all 200 rows right. When the shapes alternated every row, both used 200 statements. We did not time database throughput.

Now give the same code six existing rows with IDs 0 through 5. Rows 0 and 5 supply a. The four in the middle supply b. Set the maximum number of bound parameters per SQL statement to six. The three groups need two, eight and two parameters respectively.

| What the update trigger recorded | Row IDs in execution order |
| --- | --- |
| Expected and first preview | 0, 1, 2, 3, 4, 5 |
| T2 with a limit of 6 or 7 | **0, 0**, 1, 2, 3, 4, **5, 5** |
| T2 with a limit of 8 | 0, 1, 2, 3, 4, 5 |

The first group succeeds. The middle statement exceeds the limit. The existing retry logic splits and retries the original batch, including the first group. The outer loop then still has its last group to run. Writing the same value again makes no visible change to the row. A revision counter, though, increments twice.

| Extra diagnostic | First preview | T2 |
| --- | ---: | ---: |
| Correct final values | 104/104 | 104/104 |
| Correct ordered write history | 104/104 | 52/104 |
| Correct revision counts | 7/7 | 4/7 |

The tiny limit makes the error easy to see. It also happened at **250,000** parameters. In a 499-row batch the 497 middle records required 249,991 parameters at width 503. Increase the width by one and the statement needs 250,488. Revisions on rows 0 and 498 then incremented twice. With the same width and batches of 200, every revision was correct.

We deliberately stress parameter boundaries. A score of 52/104 gives no estimate of the frequency in customer databases. We had seen the same retry mistake from [earlier single-pass workers](./glimmer-r5-r6.md). The transferable lesson is to check the write history whenever a patch changes how a batch can be split and retried. We graded the unmodified submissions.

[First upsert patch](../patches/glimmer-t2/preview-upsert.patch) · [Two-pass patch](../patches/glimmer-t2/T2-upsert.patch) · [Write traces](../results/glimmer-t2/writes.json)

## Where the other two scores came from

**Schema changes.** T2 saved just over four minutes on the [CHECK constraint ticket](../tasks/checks/prompt.txt). Every one of the 179 focused regressions passed. The two new failures both involved SQL comments.

A valid constraint ended with a line comment and a newline before the closing parenthesis. Rebuilding the table with T2 raised a syntax error. We checked what survived. The original table remained intact and still rejected a negative value. In a separate rename, reorder and drop operation, a comment for the removed column survived and another comment moved to the wrong column. The original preview passed those cases. A stricter follow-up that dropped another column exposed a weakness in both submissions. Each got zero of two comment ownership checks on that second rebuild.

The original suites passed on both builds, with 1,519 passes for upserts and 1,385 for constraints, each with 16 skips. We replayed all four production patches against the pinned source snapshots in disposable CPU containers and reproduced the accepted checks and the failures.

[First schema patch](../patches/glimmer-t2/preview-checks.patch) · [Two-pass patch](../patches/glimmer-t2/T2-checks.patch) · [Schemas before and after each rebuild](../results/glimmer-t2/rebuilds.json)

**Blind review.** Both advised against merging [WrenLore PR 189](https://github.com/wrenlore/wrenlore/pull/189). The agents saw the candidate ending at 4ab6c33 and a 321-byte user prompt. They had no access to the later history, the public discussion, the rubric or the network. The models could run the project’s PostgreSQL tests.

The original preview established zero of four target findings and raised a separate issue. T2 established one. It showed that a view save could still complete after its collection was archived. It got partway to explaining why the existing tests could pass for the wrong reason. We awarded no full point there. Both missed two deadlocks. A correct Block vote would have stopped the merge. Neither review gave the author a complete repair list.

We also replayed T2’s seven temporary checks on the candidate and the earlier code. Two tests failed during setup, before reaching the operation they were meant to test. Two pauses were never reached on the earlier revision. With the setup and timing corrected independently, the extra behaviours occurred on both revisions. We kept these observations separate from proof of a new regression. The agent left the candidate tree clean.

[Rubric](../tasks/pr189-review/rubric.md) · [Paired review controls](../results/glimmer-t2/review-controls.json)

## Where did 355 seconds go?

The model generated tokens **16.1% more slowly** over these three runs. The lower output count nearly cancelled that disadvantage. Most of the time saving came from reading fewer new input tokens.

| Recorded work | First preview | T2 | Time saved |
| --- | ---: | ---: | ---: |
| Fresh input tokens | 280,160 | 180,755 | — |
| Processing fresh input | 680.17 s | 444.12 s | 236.05 s |
| Generating output | 2,258.85 s | 2,234.32 s | 24.53 s |
| Remaining wall time | 830.02 s | 735.35 s | 94.67 s |
| **Total** | **3,769.03 s** | **3,413.79 s** | **355.25 s** |

The original run made 183 main model calls and took 198 tool actions. T2 made 142 calls and took 165 tool actions. Context compactions fell from two to zero. We cannot assign the saving to any one of these changes. The remaining wall time includes tools, auxiliary inference and other waits.

We divided total generated tokens by total decode seconds to obtain 44.53 versus 37.38 tokens per second. Processing the prompt ran at 411.90 versus 407.00 tokens per second. **The review alone accounted for 69% of the net time saved.** On the two patches, the saving was 1m50s.

[All 325 main calls](../results/glimmer-t2/steps.csv) · [T2 service counters including six auxiliary calls](../results/glimmer-t2/t2-service.csv) · [Full scorecard](../results/glimmer-t2/scorecard.json)

## The 44-second result, with all four settings

Here we can make a cleaner comparison. Both workers came from the same public package. Stock means the native R5.3 worker. T2 means the loop-enabled worker with the released adapter. We ran one at a time on the same Radeon with the official DFlash-2 assistant, greedy generation and no prompt reuse. Times are sums across the set with the worker already loaded.

**Immediate** supplies the final-answer header. That adds three input IDs and leaves Glimmer to produce the answer directly. The ordinary low-effort setting still allows generated reasoning. **xhigh** lets Glimmer generate reasoning before it answers. The second pass is a separate choice. We can turn it on with either answer mode.

| Same 72 fresh questions | Right | Time | Output tokens |
| --- | ---: | ---: | ---: |
| Stock immediate | 67/72 | 165.48 s | 198 |
| **T2 immediate** | **72/72** | **241.60 s** | **198** |
| Stock xhigh | 72/72 | 285.58 s | 13,812 |
| T2 xhigh | 72/72 | 373.46 s | 12,206 |

The 198 tokens in each immediate run are the total for all 72 answers. The limits were 48 new tokens for immediate and 4,096 for xhigh per question. These questions ask for compact results such as an invoice amount, a code or the winning record after a series of changes. We independently reconstructed the expected answer from each rendered input and checked it against the generated key. Both models faced the same key.

**Hold the answer mode fixed.** At immediate, the loop cost 76.12 seconds and corrected five answers, with no losses. Three were invoices, one a precedence decision and one an update sequence. At xhigh, the loop cost 87.87 seconds with no change in score.

**Hold the observed score fixed.** Of the three runs that got all 72 right, T2 immediate finished first. It took 73.47 seconds longer to read the inputs than stock xhigh and saved 117.45 seconds generating the answers. The wall-clock difference was **43.98 seconds**, or **15.4%**. It finished sooner on 63 of 72 questions. The median saving was 410 milliseconds per question. This comparison changes both the number of layer visits and the reasoning setting.

![All four runs on 72 questions ordered by total request time](figures/glimmer-t2-modes.png)

We ran a second fresh set in reverse worker order, immediate only. Stock got 64/72 and T2 got 72/72. Combining both immediate sets gives **131/144 versus 144/144**. T2 corrected 13 questions and preserved all 131 stock successes. Each worker generated 395 tokens. The loop cost an extra 151.70 seconds, or roughly 11.7 seconds per additional correct answer.

The two draws use the same six generators. Their questions are new instances of familiar problems. On a separate archived set the corresponding scores were 60 and 69 out of 72. T2 immediate has no general guarantee of matching xhigh. Only five questions separate the two immediate runs on the first draw. The second draw cannot tell us whether the cross-mode timing win repeated, because we did not run xhigh there.

[All 720 short-answer measurements](https://github.com/LeoStehlik/skeptikal-strata/blob/v2026.12.1/docs/glimmer-t2/ledger.jsonl) · [Paired gains and losses](../results/glimmer-t2/short.json)

## Does that transfer to a different job?

A different set of 42 problems used the same two workers and a direct generation limit per task. The short group used immediate answers. The other three groups allowed reasoning. A programming answer had to finish and pass executable checks.

| Direct worker | Stock | Released T2 |
| --- | ---: | ---: |
| Short answers | 7/12 | 8/12 |
| Written action choices | 8/8 | 8/8 |
| Harder multiple choice | 7/8 | 5/8 |
| Python functions and SQLite queries | 11/14 | 12/14 |
| **Overall** | **33/42** | **33/42** |
| Generated tokens | 31,091 | 26,310 |
| Elapsed time | 555.06 s | 576.97 s |

The equal scores hide four changes. T2 asked for clarification about two depots sharing a name and finished a Unicode deduplication program that stock left incomplete. It ran out of room on the order of field updates and a retry after partial commit. Those last two problems are close to the work asked of it in the repository.

Every completed program passed the original checks. We then added 64 fixtures per programming problem, 896 in total, and regraded the finished submissions. No grade changed. We treat the extra fixtures as additional coverage of 14 problems.

We increased the allowance to 8,192 tokens on the six problems where either worker ran out of room. All 12 generations matched the original token streams up to their earlier stopping points. All 12 finished correctly. The longest unfinished answer needed only 405 more tokens. The original 33/42 scores stand. This was a targeted follow-up on known failures.

[All five checkpoints on the 42 problems](../results/glimmer-t2/direct-42.csv)

## The server changed more results than the adapter

The normal Chat Completions server reserves room for a final answer. We ran the 14 programming tasks and the eight harder questions through it, using the same initial input IDs and output limits as the direct workers.

| Workload | Stock direct | Stock HTTP | T2 direct | T2 HTTP |
| --- | ---: | ---: | ---: | ---: |
| Programming, cap of 2,048 | 11/14 | 14/14 | 12/14 | 14/14 |
| Harder questions, cap of 1,280 | 7/8 | 8/8 | 5/8 | 8/8 |

We traced the first divergence in 12 matched controls. At a 2,048-token output allowance, the server reached its 1,536-token reasoning target after two introductory IDs. It kept the first 1,538 IDs, inserted six control IDs and left 504 for the answer. The first difference was at output position 1,539, counting from one. With the reserve disabled, all 12 generations reproduced the direct output exactly. The context capacity was 131,072 tokens throughout.

A separate check illustrates why we record the actual stop cause. At input lengths of 2,047, 2,048 and 2,049 we kept the same question and varied the padding. One stock run with repeated padding at 2,048 triggered the repetition guard at output token 278. The API reported length. The other eleven combinations answered correctly, including both workers with varied padding at 2,048. Changing the prefill split, restoring the prompt and disabling drafting all retained that failing generation in the specific stock control. We found no universal 2,048-token failure.

[Server measurements](https://github.com/LeoStehlik/skeptikal-strata/blob/v2026.12.1/docs/glimmer-t2/serving.json) · [Boundary controls](https://github.com/LeoStehlik/skeptikal-strata/blob/v2026.12.1/docs/glimmer-t2/boundary.json) · [Stop records](https://github.com/LeoStehlik/skeptikal-strata/blob/v2026.12.1/docs/glimmer-t2/termination.jsonl)

## One more repair in six retries

We tried 24 different Python maintenance tasks. With a hard 2,048-token allowance, the raw stock worker handed back one complete passing repair. The released adapter handed back five. Every missed submission ran out of room. Through the public HTTP server **stock alone reached 17/24** with the same initial prompts. We stopped before completing the equivalent first-attempt HTTP panel for T2.

One apparent pass illustrates our grading rule. A partial solution passed all 60 original checks, then stopped midway through a branch for large inputs. A follow-up with 400 entries worked for 499 and 500 moves and failed at 501. We kept it incomplete. That follow-up was never fed to a retry.

Six stock responses contained visible code and failed a public check. We sent the same task, attempted solution and first failing public check to each worker. We compared the input hashes before counting the results.

| One retry after the same stock attempt | Repaired | Total solved | Time for six retries | API output IDs |
| --- | ---: | ---: | ---: | ---: |
| Stock | 2/6 | 19/24 | 155.44 s | 12,054 |
| Released T2 | 3/6 | 20/24 | 204.54 s | 11,818 |

Both recovered the allocation and credit expiry tasks. T2 also fixed settlement. **One extra solution cost 49.10 seconds** across the six retries before any worker switching. The API total includes inserted control tokens and excludes unused worker output. The corresponding sampled counts were 12,042 and 11,797. A single additional repair is worth trying manually. We have too little evidence to switch models automatically.

[Direct repair records](../results/glimmer-t2/direct-repairs.csv) · [HTTP attempts and matched retry results](../results/glimmer-t2/http-repairs.json)

## What actually runs twice

Glimmer has 52 physical transformer layers. A token passes through layers 0–17, then 18–33, then **18–33 a second time**, and finally 34–51. That gives 68 layer visits in one forward pass. We reuse the frozen weights for the extra visits and give each visit independent attention keys and values. The model generates one answer.

The [released loop adapter](https://github.com/LeoStehlik/skeptikal-strata/blob/v2026.12.1/docs/glimmer-t2/ADAPTER.md) adds 32,077,312 trained FP32 values in 494 tensors. Its 122.42 MiB file contains a learned entry to the second pass, four rank-32 mixers and rank-16 low-rank updates to seven projections in each repeated layer. The [original Meta INT4 weights](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-INT4/tree/a40eef960bfbb0afd41ced4ba1fc168f46d968bf) stay unchanged. Our native worker uses packed 4-bit weights and 8-bit activations for those base projections. The adapter runs alongside them.

Before training we tested a zero adapter that starts the second visit at the original state. The probe compared 125,673,856 FP32 scores across 622 positions with stock and found no differences. This checks the selected execution paths. Once trained, the extra pass is meant to change scores.

DFlash-2 collects features from five points in the model. We used the last visit to each corresponding physical layer, moving the five capture points from 1, 13, 25, 37, 49 to 1, 13, 41, 53, 65. On three shorter reasoning and programming prompts, the released T2 worker generated the same 2,427 IDs with and without drafting. Drafting raised measured decode throughput from 11.31 to 49.89 tokens per second. Stock increased from 15.12 to 64.40 on its own matched outputs.

A [follow-up on the same GPU](https://github.com/LeoStehlik/skeptikal-strata/blob/b31b7f1ac9cb9926c60762b6063ae53a61493a2a/docs/bench-results/2026-12-27-glimmer-t2-tap25/README.md) changed just the DFlash input from physical layer 25. Its first and second visits tied on useful draft length at 285 of 300 fixed positions. The difference in mean wall time across three jobs was 0.103 seconds, smaller than the variation between repeats of either build. We kept the second visit.

For cache tests, compare the ordinary cold run and a second cold run with the same final prefill batch as the restore. In our [100,088-token edit](https://github.com/LeoStehlik/skeptikal-strata/blob/b31b7f1ac9cb9926c60762b6063ae53a61493a2a/docs/bench-results/2026-12-27-glimmer-t2-tap25/README.md#the-first-edited-token), all 17 continuation IDs agreed. Only the matched split also reproduced every measured score and live KV value. In a separate control, splitting the last row changed the scores even with no adapter or cache.

### A long prompt changes the economics

A 100,088-token file contained six codes at fixed positions. Each worker read the file, answered an unrelated question and came back to the file. With drafting on and off, all eight long answers matched the same 18 reference IDs. Here is the draft-on comparison.

| One long input, one return | R5.3 stock | Released T2 |
| --- | ---: | ---: |
| Cold prompt tokens per second | 604.54 | 419.16 |
| First generated ID, cold | 165.57 s | 238.80 s |
| Whole cold request | 166.54 s | 239.93 s |
| Whole return, all input tokens reused | 1.00 s | 1.17 s |
| Worker state at 131,072 context | 874 MiB | 1,106 MiB |
| One parked 100K prompt | 516.23 MiB | 662.41 MiB |

Reading the long input cost an additional 73 seconds. There were only 18 tokens of output to save time on. We would use stock here. The matching return used the existing RAM cache. We added no conversation storage. This is a single controlled retrieval example, with no evidence about the average interactive workload.

[Long-context records](https://github.com/LeoStehlik/skeptikal-strata/blob/v2026.12.1/docs/glimmer-t2/systems.json) · [Worker implementation and verification](https://github.com/LeoStehlik/skeptikal-strata/blob/v2026.12.1/docs/GLIMMER_T2.md)

## Training on the machine that runs it

We trained the public adapter on the Radeon 8060S. Keeping the original projection weights packed and expanding each matrix when needed reduced peak training allocation from 67.36 to 32.60 GiB in a six-update comparison. We compared all 494 exported parameter tensors and their AdamW state at updates 1 and 6. They matched the fully expanded reference bit for bit over that check.

The pilot used 900 programmatically checked examples across ten families, including Python repairs, SQLite queries, counterexamples and decisions about similar records. Each family contributed 90 examples. The median length was 292 tokens. Of 399,576 tokens, 40,837 were supervised. We trained on answers and the end marker with the xhigh chat template. We supplied no synthetic reasoning traces.

Four examples accumulate into one optimiser update. We used seed 12345, AdamW, nominal learning rates of 0.0001 for the loop and 0.00003 for the low-rank updates, and a 0.15 penalty for diverging from the frozen teacher. The development set contained 20 separate exercises drawn from the same families.

| Training run | Examples | Updates | Run time | Peak allocation |
| --- | ---: | ---: | ---: | ---: |
| Radeon, recipe A | 900 | 225 | 1h37m30s | 24.80 GiB |
| H100, recipe A | 900 | 225 | 7m12s | 24.80 GiB |
| H100, rounding-aware C | 900 | 225 | 9m50s | 25.33 GiB |
| H100, wider curriculum B | 3,600 | 900 | 1h03m38s | 31.20 GiB |

These are complete successful runs including loading, validation and saving. The earlier six-update memory comparison used a different workload. A and C replayed the same 900 examples. B changed the curriculum and the number of updates together.

**The public checkpoint is Radeon A at update 150**, after 600 examples. We fixed the selection rule after the first two development checks and before update 100. We compared updates 25, 50, 100, 150 and 225 by whole development sequences correct, then target tokens, loss and earlier update. The winning checkpoint scored 20/20 in the training reference and 19/20 on the deployed arithmetic when each answer token was given the correct prefix. Free generation is a harder test.

The larger H100 run reached 38/42 in 503.10 seconds on the direct test, including all 14 programs. On the separate 24 Python repair tasks it completed four, against five for the local release. Its advantage did not carry over. The H100 experiments are research controls. Only the Radeon checkpoint ships. A separate set of 20 structured tool decisions scored 20/20 for both stock and the released adapter. The inputs included fixed prior tool results. The experiment made no external calls.

## Can training compensate for rounding?

We trained A and C on the same Runpod H100 with the same initial values, data, order and schedule. A used BF16 products. C simulated activation rounding and cache quantisation during training, with a surrogate gradient. We evaluated each at update 225 using both the trainer’s BF16 reference and the unchanged native W4A8 worker on the Radeon. Both paths start with the same INT4 base. The BF16 reference expands those weights. The implementations also differ in kernels, cache representation and evaluation schedule.

| 42 problems at update 225 | A reference | A native | C reference | C native |
| --- | ---: | ---: | ---: | ---: |
| Short answers | 8 | 7 | 8 | 7 |
| Harder questions | 7 | 6 | 8 | 7 |
| Action choices | 8 | 8 | 8 | 8 |
| Programs | 14 | 13 | 14 | 13 |
| **Total** | **37** | **34** | **38** | **35** |

The deployment gap stayed at three answers. C gained one in each implementation. Looking question by question, **C recovered two of the three answers A lost on deployment**. It also lost two answers A had correct. The one net gain came from a queue-order question on which C also improved in the reference implementation.

### Which alternative won?

At each position we supplied the same correct prefix. The signed margin is the score of the target minus that of its strongest alternative. A positive margin favours the target. We also retained the top two token IDs in each implementation.

| First token | A reference | A native | C reference | C native |
| --- | ---: | ---: | ---: | ---: |
| 882 against 881 | +0.139 | −0.880 | +0.275 | +0.722 |
| ZY against Z | +0.414 | +0.463 | +0.304 | −0.015 |

In the first row the target ID was 46801 and the rival was 51863 throughout. C recovered the correct number against the same competitor. The filing question went the other way. Its correct token lost by just 0.015 on C’s native run.

Of 5,130 content positions, the leading token changed between reference and native 250 times for A and 241 for C. Of those changes, 174 and 170 were swaps between the same two leaders. A candidate from outside the first two won 57 and 53 times. In 216 and 203 cases respectively the original leader’s advantage was at most 0.5. These totals include 4,096 language positions and exclude 104 completion markers. A change of winner can occur even when both answers are wrong.

At update 150 the two H100 recipes got exactly the same 67 archived questions right on the native worker. The independently trained Radeon checkpoint got 69. We kept the Radeon run outside the matched H100 comparison. Two teacher-forced predictions in the reference disagreed with the separately generated short answers. The generated answers determine the task scores. The cause remains open.

[Per-question comparisons](../results/glimmer-t2/answers-225.csv) · [Signed margins and rank changes](../results/glimmer-t2/margins-225.csv) · [Update 150 control](../results/glimmer-t2/answers-150.csv)

## What we would run tomorrow

| Job | First choice | Why |
| --- | --- | --- |
| A compact output we can verify | Try T2 immediate alongside stock | It preserved 131 correct answers and recovered 13 in two fresh draws. |
| A large cold document | Stock | The loop pays for every input token before it can save any output. |
| A repository patch | Stock plus executable tests | T2 produced useful batching code but missed repeated writes. The historical comparison cannot establish a coding advantage. |
| A visible failed patch with a test result | Try T2 as a second attempt | One additional recovery across six identical retry prompts. |
| A consequential merge decision | Independent review | Both agents would have stopped this merge. Both missed two deadlocks. |

We checked 434 prepared test inputs against both training sets and both development sets. No full prompt or normalised user instruction matched exactly. That check does not establish independence between related tasks or tell us what the base model saw during pretraining. The short-answer draws share templates. The 42-problem panel had one training seed per recipe. The repository results have no repeated runs. We stopped the larger study with the C retry set incomplete and excluded it from the comparison.

A useful independent replication would run both workers from the same release against one previously unseen ticket, on the same base commit, with the same harness, sampling and output allowance. Keep failures and report what the code did when you ran it. For an upsert, attach the trigger log.

The preview targets Linux x86-64 on gfx1151. Our measurements are from a single Radeon 8060S with ROCm 7.14.1. The binaries contain device code for that target. We make no performance or compatibility claim for another GPU.

The original trainer’s reference suite passed 72 of 73 tests locally. One check expected nonnegative KL divergence for equal logits and encountered a tiny negative FP32 value. A separate calculation using log probabilities on both sides produced zero. We retained the original loss for the timed comparison.

This work builds on [Niko Veit’s Strata](https://github.com/Niko1221/Strata), [Francesco Moca’s Glimmer extension for Gufo](https://github.com/franzmoca/muse-glimmer-gufo-extension/tree/e88cc56961804482520df82a85ec7bebe83a6dea) and [Jesús Gulfo’s Glimmer training work in Basalt](https://github.com/maplepaladin73/basalt/tree/37a5470e2072c924c0f6e16343349915bcbd65a9/training/loop_glimmer). The SQLite patches contain source context from [Simon Willison’s sqlite-utils](https://github.com/simonw/sqlite-utils).

[Download the preview](https://github.com/LeoStehlik/skeptikal-strata/releases/tag/v2026.12.1) · [Check the evidence](./reproduce.md#glimmer-two-pass) · [Share a result](https://github.com/LeoStehlik/skeptikal-strata/discussions)
