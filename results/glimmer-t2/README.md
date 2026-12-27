# Glimmer two-pass evidence

[Read the paper](../../docs/glimmer-two-pass.md) · [Verify the records or replay the four SQLite patches](../../docs/reproduce.md#glimmer-two-pass)

The [release](https://github.com/LeoStehlik/skeptikal-strata/releases/tag/v2026.12.1) contains the stock R5.3 worker, the loop-capable worker and a separate download for the locally trained adapter. The repository tasks compare with historical one-pass runs. The short-answer and repair studies compare with stock R5.3 from the same package.

## Which build?

| Label in the records | Meaning |
| --- | --- |
| preview | Native one-pass preview, 19–20 December. Worker abd2973a5a50 |
| R5 | Historical mixed-precision one-pass control from 22 December. Worker 3f6789f7f641 |
| stock | Native R5.3 one-pass worker 6bd448028c03 |
| T2 or local150 | Released worker 8e56e600fb95 plus the Radeon-trained 150-update adapter 1e30a760d3b4 |
| A150, A225 | H100 BF16 training controls at 150 and 225 updates |
| C150, C225 | H100 rounding-aware training controls at 150 and 225 updates |
| B900 | Separate H100 run with a broader curriculum and longer schedule |

All identifiers above are digest prefixes. Full digests are recorded in [the scorecard](scorecard.json), [direct evaluations](direct-42.csv) and [the public adapter manifest inside the download](https://github.com/LeoStehlik/skeptikal-strata/releases/tag/v2026.12.1). R5 and R5.3 use different prompt arithmetic. A150 and local150 have different adapter bytes.

## OpenCode

- [inputs.json](inputs.json) pins the task text, client, checkout, review helper and T2 serving settings. Context and chunk sizes are tokens. The challenge prompts and compiled OpenCode client were held fixed. This is a match on the user ticket. Wrappers, tools and histories can still produce different input IDs.
- [scorecard.json](scorecard.json) records per-task observations and totals. Times are seconds. The wall clock covers a complete handoff. The first edit is the first code edit on a patch task. Main includes output and reasoning tokens. Reason counts the reasoning subset. Fields starting with all include background requests. Fresh and cached count prompt tokens across requests. Decode rate divides total main tokens by total main decode time. Rest is elapsed time less main prefill and decode. The two patch tasks make up coding. Suite adds the blind review.
- [steps.csv](steps.csv) contains all 325 main-session calls from the preview and T2. Elapsed time is measured to step completion. Output and reasoning are disjoint here. The original OpenCode event times drive the animated timelines. The [R5 records](../glimmer-r6/raw/runs/) are the three files beginning with old5.
- [t2-service.csv](t2-service.csv) lists 148 completed server requests for T2. Match by task and main step. Step zero denotes auxiliary work. Generated includes reasoning. Prompt and decode times are milliseconds. Drafted and accepted count proposed tokens and accepted proposals.
- [writes.json](writes.json) holds statement sizes, ordered trigger comparisons, tiny row-ID logs and revision counters. The field writes within shape counts SQL statements. Within probes and six it counts row-level events. Width includes the ID. The 104 cases deliberately vary batch sizes and binding limits, including several settings on the same input.
- [rebuilds.json](rebuilds.json) preserves the before and after schemas, constraint enforcement check and two extra column-drop diagnostics. The [four submitted production diffs](../../patches/glimmer-t2/) exclude agent-authored tests. Their original changes were never amended for scoring.
- [review-controls.json](review-controls.json) records the behavioural controls on candidate 4ab6c33 and earlier revision 06d6b7c. Replay reconstructs the seven checks from the agent’s edits. Independent uses corrected fixture revisions and timing. H1 covers a creation default, H2–H3 option edits, H4–H6 property or view changes during collection archive, and H7 the rejected-create control. These are additional checks. Their count is independent of the four [rubric items](../../tasks/pr189-review/rubric.md). The full review grade uses the final answer and its test evidence.

## Direct evaluation and HTTP

- [short.csv](short.csv) projects the public [720-record ledger](https://github.com/LeoStehlik/skeptikal-strata/blob/v2026.12.1/docs/glimmer-t2/ledger.jsonl) to hashes, counters, stop status and grades. The ledger digest is in [short.json](short.json). Direct means the final header was supplied. The xhigh prompt differs by those three IDs. Pair by seed, question and mode. Seed 12252026 is the archive. Seeds 2026122701 and 2026122702 are the fresh draws. Only the first fresh draw ran both modes.
- [direct-42.csv](direct-42.csv) records each direct problem on each native worker. The group called fresh contains eight Python functions and six SQLite queries. Quick is short answer, hard is multiple choice and tools is a written choice. Prompt is a count. The answer digest identifies the generated sequence. The programming grade requires completion and executable checks.
- [direct-repairs.csv](direct-repairs.csv) covers the 24 separate Python maintenance tasks with three direct workers. [http-repairs.json](http-repairs.json) gives the HTTP stock first attempts and the four completed retry panels. For each retry the sampled count is first_sampled plus final_sampled. The API count is shared plus inserted plus final_sampled. Unused IDs had already been generated when the server stopped reasoning. A truncated submission can pass all original tests and still fail the completion rule.
- The [public serving evidence](https://github.com/LeoStehlik/skeptikal-strata/tree/v2026.12.1/docs/glimmer-t2) includes the 22-task HTTP comparison, input-boundary controls, actual stop causes and long-context measurements.

## Training and evaluation precision

The [225-update](answers-225.csv) and [150-update](answers-150.csv) tables retain the question, input hash, grade, output hash, finish and token count. The primary panel has 206 responses per cell. The smaller panel has 84 and omits the extended reasoning and programming panels. BF means the trainer’s BF16 reference on the same packed base. Native is W4A8. The primary panel includes both answers to each archived question, which are paired observations.

The [225-update margins](margins-225.csv) and [150-update margins](margins-150.csv) pair 5,234 teacher-forced positions per training recipe. Before means BF16 reference, after means native. They are separate evaluations of the same checkpoint. The two booleans indicate whether the target won. The signed margin subtracts the best alternative score from the target score. Gap is the reference winner’s lead over its runner-up. The other ID names the strongest competitor to the target, even when it wins. Positions are zero-based. EOS identifies completion markers. Scores are rounded to seven decimals.

| Change | Definition |
| --- | --- |
| same | The same token won, even if its runner-up changed. |
| reversed | The first two swapped. |
| promoted | The reference runner-up won and a different token came second. |
| outside | The new leader had been outside the first two. |

For language slices we publish rank changes, margins and correctness only. The ID fields are empty. No raw session transcripts, model reasoning text, credentials, base weights or private infrastructure details are included. The offline checks verify the published observations. Running the SQLite replayer additionally executes the saved patches. Model generation, training and the human assessment of the review are separate from that replay.
