# What did high reasoning buy on the same SQLite task?

29 December 2026 · Skeptikal Strata on AMD Strix Halo · OpenCode 2.6.7

**High passed all 14 acceptance checks and left the wrong data in 22 of 104 additional cases.** The problem shows up with just three updates to one row. Low missed a generated-key case but preserved every write in those 104 checks. I would send both patches back.

| Revised Qwen4 two-pass adapter | [Low](../retry/) | [High](receipt.json) |
| --- | ---: | ---: |
| First source edit, OpenCode clock | 9m28s | 35m33s |
| Elapsed from launch | 18m26s, finished | 60m cutoff, no handover |
| Task requests, excluding the title | 43 | 57 |
| Tool actions | 43 | 62 |
| Worker output, excluding the title | 21,464 | 91,904 |
| Positions in long exact copies after the initial occurrence | 0 detected | 26,567 |
| Largest input to one worker step | 62,379 | 121,803 |
| Seconds reading prompts | 343.47 | 585.96 |
| Seconds generating | 679.49 | 2,921.95 |
| Decode tokens per second | 31.59 | 31.45 |
| Context compactions | 0 | 1 |
| Acceptance checks | 13/14 | 14/14 |
| Existing regressions | 157/157 | 157/157 |
| Correct final values | 104/104 | 82/104 |
| Correct sequence of writes | 104/104 | 28/104 |

## What changed by the deadline?

Low had finished by the time we reached 18m26s on high. High had made 29 tool calls and no source changes. At 30 minutes it had taken 31 actions and the source was still untouched.

The first two edits on high recorded which columns each record supplied. Neither used that information in the SQL. We graded an isolated copy. The same 13 acceptance tests failed as on the original checkout. At **45 minutes** the source was byte-for-byte identical to that snapshot.

By 50 minutes, a third edit took the score to 7/14 and broke four existing tests. The final implementation first appeared at 52m44s from launch. It passed 14/14 and 157/157. OpenCode was still working when we stopped it after one hour. We graded the code at cutoff. We cannot say what the model would have fixed with more time.

## The three rows that catch it

For a single ID, start with both `a` and `b` at zero. Send three updates in one batch.

| Input order | Supplied columns | Expected values after the write (a, b) | High's actual write at this position (a, b) |
| --- | --- | --- | --- |
| 1 | a = 1 | (1, 0) | (1, 0) |
| 2 | a = 2, b = 2 | (2, 2) | (3, 0) |
| 3 | a = 3 | (3, 2) | (2, 2) |

High grouped records by the set of fields supplied, so rows 1 and 3 ran together before row 2. That made the 200-row mixed-field probe look efficient, with two statements of 100 rows versus low's 200 individual writes. The [ticket](../../../tasks/upsert/prompt.txt) also requires input order. The [order probe](../../../tasks/upsert/order_probe.py) reproduced the wrong final value with and without a trigger, including when SQLite treated the string and integer forms of the same key as equal.

High added seven test functions. Their 14 cases all passed on the patch, and four failed on the untouched checkout. Its repeated-key test used two separate one-row calls. That cannot exercise the grouping inside one call.

Of the [104 additional cases](../../../tasks/upsert/check_upserts.py), 22 had wrong final values. Another 54 had the right values but the wrong write history. In 55 of the 104 cases there were more writes than expected. That last count overlaps the first two. High passed four of seven revision-count checks, low all seven. These are separate diagnostics outside the frozen score.

## Two replies took 27m43s

The 26th coding request, number 27 including the automatic title, took 830.681 seconds. The worker generated 24,576 tokens before the server closed its thinking phase, then another 224. The server added 18 tokens for the transition. That single request used **24,800 worker tokens**, more than low's entire 21,464-token job.

In the saved reasoning for that request we found a run of five consecutive copies of a 1,382-token passage followed by the first 611 tokens of a sixth copy. That gives 6,139 repeated positions after the first occurrence. The next tool action was another read.

The 29th coding request spent 832.655 seconds producing an edit. It ran through 15 full copies and another 1,080 positions of the **same 1,382-token cycle**. After shifting the starting point by 1,140 tokens we compared the full periods and found every ID equal. For verification we store digests of the two periods before and after alignment. Each digest covers the token IDs encoded as a compact JSON array of integers.

| Coding request | First repeat region starts at index | First occurrence and copies | Positions after the first | Thinking limit |
| --- | ---: | ---: | ---: | ---: |
| 26 | 17,055 | 7,521 | 6,139 | 24,576 |
| 29 | 2,144 | 21,810 | 20,428 | 23,954 |

In both cases the repeat ran right up to the thinking limit. OpenCode continued with a tool action after the server closed that phase. These two responses alone contain **26,567** copied positions. We infer no cause from the shared period. The repeat count explains 37.7% of the 70,440 extra worker tokens by count. Removing the copies would still leave 65,337 tokens on high, over three times low's output. That subtraction cannot predict how a fresh run would behave.

## What we held constant

Both runs started from the [same ticket](../../../tasks/upsert/prompt.txt) on sqlite-utils revision `8c3da23ae856`. We verified the same OpenCode binary, worker `ff1c55aefe5c`, [revised adapter](https://github.com/LeoStehlik/qwen-strix-halo/tree/ace0cd1b20fb071aa81c2af9f24da682b101f662/experiments/qwen4-t2-2026-12-29/continuation) `f950b67f8393`, Q8_0 backbone, BF16 PLE, two passes, no drafting, sampling settings, tool definitions and grading fixtures. The agent's context limit was 131,072 tokens. The worker supported 262,144.

The first task request matched byte for byte after substituting `low` for `high` in the effort field. The next requests differed. No sampling seed was fixed. OpenCode adjusted response limits as context grew. Each row represents one attempt. We cannot infer typical pass rates or attribute the difference to one weight or kernel.

Low had a 25-minute limit. High started with a 45-minute limit. At 34m17s we extended the original attempt to **60 minutes from launch**. Only the timer changed. No restart, extra prompt or grading feedback. Milestones use launch time. First edits use the OpenCode clock, which starts about a second later. The source monitor sampled changes under `sqlite_utils/` every two seconds.

## Check the result

Run `python3 -ISB verify.py` in this directory with Python 3.11 or later. The verifier compares the [high receipt](receipt.json) with the [low receipt](../retry/receipt.json), checks identities and fixture hashes, and recomputes the token totals and milestone counts. [The grading protocol](../retry/#what-the-counters-mean) includes fresh checkouts and separate tests for write order. Only the source changes reach the independent suite.

OpenCode recorded 90,035 generated tokens across 55 completed assistant steps, including 80,951 reasoning tokens. We matched each step in order by prompt, output and reasoning counts. Another overlapping request contributed 1,905 tokens. The last request was interrupted while reading, before generating anything. Subtracting the two 18-token server transitions gives **91,904** generated by the worker. We excluded the 40-token automatic title. The client compacted once. Its effect on elapsed time was not measured separately.

The [repeat counter](../../../scripts/count_tandems.py) looks for adjacent identical passages with periods of at least 64 tokens within each saved reasoning segment. We count the longest match in each segment after its first occurrence, including partial final copies. Shorter cycles and repeated ideas may escape detection. Re-extracting the counts requires the private session. We publish counters and hashes and keep model text, submissions and weights private.
