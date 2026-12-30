# Qwen4 got 14 short programs right. Could it write one SQLite method?

30 December 2026 · OpenCode 2.6.7 · Qwen4-35B-A3B Q8_0 and BF16 PLE · one AMD Strix Halo

Update 25 of our two-pass adapter passed [all 14 short programs](https://github.com/LeoStehlik/qwen-strix-halo/tree/main/experiments/qwen4-early-2026-12-30/). We gave it 25 minutes in a fresh checkout of sqlite-utils. It took **31 tool actions** and left us an empty patch.

The [ticket](task/prompt.txt) asked for `Table.get_many(keys, *, batch_size=100)`. Think of a stream of keys from a CSV file. You want one result for every key in the original order, including duplicates and gaps. Looking each one up separately wastes a round trip per key. A plain `IN` query can lose both order and duplicates.

![The first four attempts. Only stock edited the checkout. The long row of repeated calls at update 900 came from the same two reads.](timeline.svg)

## What was in the checkout at the deadline?

Everyone got the same code, prompt, tools, low reasoning setting and time limit. We loaded each model before starting the clock. [We kept the 20 acceptance checks out of the checkout](task/test_get_many_hidden.py). A first edit is the first source change we captured on disk. A handoff requires the agent to finish.

| Qwen4 profile | First source change | Handoff | Independent checks | Agent’s tests | Worker output |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Two passes, update 25](measurements/25.json) | None | Timed out | 0/20 | None | 40,067 |
| [One pass with MTP](measurements/stock-mtp.json) | 16m05s | Timed out | **19/20** | 20/20 | 80,869 |
| [Two passes, update 100](measurements/100.json) | None | Timed out | 0/20 | None | 41,317 |
| [Two passes, update 900](measurements/900.json) | None | Timed out | 0/20 | None | 31,477 |
| [Follow-up, 25 + 72](measurements/25p72.json) | None | Timed out | 0/20 | None | 42,329 |

**Only stock made a source change.** Its one captured source patch passed 19 checks. No captured patch passed all 20. All five final checkouts passed 1,519 upstream tests with 16 skips. For the four unmodified checkouts that tells us only that we started from a working project.

We fixed the first four attempts before running any of them. The last row is a separate follow-up. Once we saw the empty patches from 25 and 100, we took 25 and added [72 updates intended to teach the model when to act](https://github.com/LeoStehlik/qwen-strix-halo/tree/main/experiments/qwen4-early-2026-12-30/action-25/). The ticket and answers stayed out of training. We tried the new adapter once. It made 33 distinct calls, with no long consecutive copies in its saved reasoning. Just like its parent, it left an empty patch.

**We’re keeping single pass for repository work.** Stopping early helped on the short programs. It did not turn that result into a working change here. One unseeded attempt per profile on one ticket can guide this decision without establishing a general ranking.

## One variable separated a passing check from an exception

Read [the stock patch](patches/stock-mtp.patch). It joined the incoming keys back to the table with their positions. That let SQLite compare keys using the column types and collations. It passed our ordering, duplicate, missing-key and laziness tests. All 20 of the model’s own tests passed too.

The patch divided the project constant `SQLITE_MAX_VARS` by the number of columns in a key. Its own test checked that queries stayed within 999 parameters. Our test set a smaller limit **on the actual connection**. It asked for a batch of 17 keys, each with two parts. The patch still tried to bind 34 values.

We held the patch and input rows fixed and [ran that one check again](measurements/connection-limits.json). With the original limit of 9, SQLite raised `too many SQL variables`. At 33 it raised the same exception. At 34 the test passed. A correct solution would split the batch according to the active limit. The grade stays 19/20.

## A quick tool call missed the bigger problem

On an [earlier saved request](https://github.com/LeoStehlik/qwen-strix-halo/tree/main/experiments/qwen4-early-2026-12-30/), update 100 requested a tool after 341 tokens on one seed and 235 on the other. On this ticket it repeated **one 2,600-character passage 35 times in a row**. We checked both the saved text and the re-encoded tokens. The period was 669 tokens. After the first copy, 22,961 positions matched, including a partial final copy.

[Request 16](measurements/100.json) spent 781.9 seconds generating 24,729 tokens. The following request grew by 102,237 bytes and 25,362 input tokens. It reused the same 23,834 tokens as its predecessor and had to process 36,462. The next 95 output tokens took 3.02 seconds to generate after 33.54 seconds of prefill. We recorded request sizes and digests, so we cannot tell exactly how much of the copied text came back in that request or put a time cost on those copies alone.

## The final checkpoint got stuck twice

Update 900 repeated a **1,071-token passage 18 times** in one turn. After that it used its tools. For almost eight minutes it alternated between the same two reads. The final 35 actions were A, B, A, B and so on. Every A returned the same output. So did every B. The first and last of those events were 476.79 seconds apart.

You can check the pattern in [the recorded actions](measurements/900.json). In the `first_occurrences` section, input and result labels both end with `25, 26` repeated 17 times, followed by `25`. The numbers are indices of the first matching action. Update 25, by comparison, made 31 distinct calls. Both runs left the same empty patch. Avoiding repetition was only part of the job.

We checked a simple warning after the run. Look for two distinct reads repeated in order three times, with the same arguments and results each time. That would have flagged action 30 at **18m20s**, with 6m40s left. It would have missed the earlier repetition inside a single answer. We chose the rule after seeing this pattern. We would use it to draw attention to a stalled run, and would want more examples before stopping work automatically.

## Where the tokens went

| Profile | Tool actions | Main steps completed | Reasoning in those steps | Output in those steps, including reasoning | Other reported output | Output without final usage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 25 | 31 | 21 | 29,355 | 35,664 | 18 | 4,385 |
| Stock with MTP | 46 | 36 | 65,072 | 76,485 | 3,293 | 1,091 |
| 100 | 27 | 16 | 38,503 | 39,913 | 12 | 1,392 |
| 900 | 59 | 51 | 26,927 | 30,857 | 620 | 0 |
| 25 + 72 | 33 | 18 | 38,046 | 40,833 | 18 | 1,478 |

The last three columns add up to the worker’s total output. Rejected speculative tokens are excluded. [The method](METHOD.md) explains how we account for auxiliary calls and output still being generated at timeout. The single-pass worker used multi-token prediction (MTP). The two-pass profiles ran without drafting. That difference matters for speed. Each result here comes from one attempt.

## Replay a patch

The receipt checker uses Python 3.11 or later. Run from the root of this repository.

```bash
trial=results/qwen4-early-2026-12-30
sha256sum --strict --quiet -c SHA256SUMS
python3 -ISB "$trial/verify.py"
python3 -ISB "$trial/timeline.py" --check
```

To execute the submissions you also need Git, Docker and the upstream revision. The tests run on CPU with networking off. Reuse an existing checkout and the image if you have them.

```bash
git clone --bare https://github.com/simonw/sqlite-utils.git ../sqlite-utils-fixture.git
docker build -t qwen-coding-replay:20261204 environment
trial=results/qwen4-early-2026-12-30
replay_get_many() {
    python3 -ISB "$trial/replay/score.py" --upstream ../sqlite-utils-fixture.git "$@"
}
for arm in base positive per-row 25 stock-mtp 100 900 25p72
do
    replay_get_many "$arm"
done
replay_get_many --full stock-mtp
replay_get_many --author stock-mtp
replay_get_many --limits stock-mtp
```

The unmodified project scores 0/20. The [reference](replay/reference.txt) gets 20/20. Forcing it to fetch one row at a time drops it to 18/20. The checker expects those grades. Use `--full` to include the original suite and `--author` to run the submitted test files separately. Four of the [patches](patches/) are intentionally empty. The records include their digests. You can grade the work without access to the private agent sessions or two-pass weights.
