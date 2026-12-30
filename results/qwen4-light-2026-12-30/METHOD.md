# How the SQLite comparison ran

## What changed since the 25-minute test?

In the [earlier run](https://github.com/LeoStehlik/local-llm-coding-bakeoff/tree/e2f2927925a44d59bcb3fd1138c2f57f9351337e/results/qwen4-early-2026-12-30/) the single pass used speculative decoding. When its first source edit appeared it had already generated about 55,000 tokens. The slower two-pass candidates never had that many tokens by the cutoff. We wanted to give each model time to reach that point.

We kept the ticket and the hidden checks. The new comparison removed speculative and suffix decoding on **both** arms. It also replaced the time cutoff with a cumulative 65,536-token output allowance. We kept a separate observation at 25 minutes. The earlier adapter and the new one use different training data and architectures. The old 25-minute trials cannot tell us how those adapters would have done with 65,536 tokens.

## Hosts and inputs

The inference host was an AMD Ryzen AI Max+ 395 with 128 GB unified memory and a Radeon 8060S, running Linux and HIP for gfx1151. Qwen4-35B-A3B uses Q8_0 weights and a BF16 per-layer embedding table. [Goldcrest 2026.12.5](https://github.com/LeoStehlik/goldcrest/tree/b448e7ee97749090d8f13c1dade78a0b9902281a) provided the starting source for the private build. Both runs loaded executable `42d07b712d9a1ef2908b193eeb9f3800be85d4470c9332148d287556489d7679`. The second used adapter `c50b2f5912334db5d1541a98051aa98250530997255ab5b55f3f38a2eae0dbd8`. The single-pass arm loaded no adapter. No published release changed.

OpenCode 2.6.7 ran in a separate clean checkout per arm inside an isolated container on a second Linux host. The task had a model connection and local tools. It had no access to the hidden tests, the earlier solutions or the public internet. For each arm the original title and first coding request matched across profiles before model routing. The source revision was [sqlite-utils 8c3da23ae8](https://github.com/simonw/sqlite-utils/tree/8c3da23ae856055a67bb5325364e52fde8074ec4). The [original task](task/prompt.txt) and [acceptance suite](task/test_get_many_hidden.py) were identical across arms. Their digests are checked against the earlier study in [verify.py](verify.py). The rollout had one worker at a time, first single pass and then two-pass. Each used a fresh process and a fresh cache.

The Goldcrest worker had a 262,144-token context and OpenCode used 131,072. We used the older Qwen4 loop profile for both sides, a 4,096-token prefill batch, the mapped PLE table, INT8 KV cache, six prefix checkpoints, four parked slots and an 8 GiB conversation cache with disk spill disabled. These measurements do not benchmark Goldcrest's 32K wide prefill release profile.

The relay selected low reasoning on every request. The server announces high at startup because it supplies the default. We [verified](measurements/effort.json) that its actual template renders an explicit low request as low. All 20 offline rendering and dialect checks passed. We set temperature 0.2, top k 20, top p 0.95, min p 0, presence penalty 0 and repeat penalty 1. The shared server kept its existing close-retry and thinking-token settings. There was no training reward for ending a turn, no extra stop rule and no manual help during either job. The sampler was unseeded. We compare one attempt per arm.

## Output accounting

The relay serialised requests so that a title or a summary request could not spend part of the same allowance twice. It set each call's limit to the smallest of the client's request, 32,768 and the remaining budget. This includes reasoning. We used the worker's predicted-token counter and cross-checked it against the returned completion count and the server's own finish log. We also reconciled the OpenCode steps with the client session totals. The [verification script](verify.py) identifies any output outside those main steps.

In the first setup attempt the client closed the title stream after receiving the final event but just before the socket closed. The relay rejected it. That attempt stopped after a single metadata call of 18 tokens. No coding request ran. We corrected the relay for both arms. We retained an early close only when the stream had a final event, a finish reason and complete matching usage. The new accounting accepted the complete synthetic receipt, rejected one with a mismatched count and rejected one without the final event. On each profile a simulated three-call budget test returned allowances of 512, 32,768 and 32,256. The next request at that point was rejected in both tests. Both scored runs started with clean state. The relay observed 4 early closes after a complete response for one pass and 6 for two passes.

We started the clock at container launch. The outer limit was 4,200 seconds as a safeguard. We polled changes to `sqlite_utils` about every two seconds and scored each distinct captured patch later. A first changed snapshot can miss an edit between samples or record its time a couple of seconds late. The 25-minute figure includes only responses that had reported usage by that instant. An in-progress response could have generated additional tokens. All run times are in seconds, and all wall times exclude the grading work.

## Acceptance and regression tests

We applied only the library changes to a clean checkout for each hidden test run. Separately, we ran the upstream suite and graded the test files supplied by the agent. A program that ran more tests received no extra credit. The [controls](measurements/grader-controls.json) gave 0/20 to untouched sqlite-utils, 20/20 to a known implementation and 18/20 to one query per row. The original source passed 1,519 upstream tests. The suite skipped 16. A completely empty patch inherits those passes. Its missing method still fails every acceptance check. The row-by-row control reproduced the right values and failed the two query budget checks.

The tools and messages in the receipts have first-occurrence labels. Each repeated number identifies an earlier identical tool and input, tool and response, or message. They reveal repetition without exposing the content. The [tandem counter](../../scripts/count_tandems.py) looks for consecutive copies with periods of at least 64 tokens in each separately recorded reasoning segment. We also counted later matching runs of 256 tokens within each segment. Neither count covers paraphrases, patterns across segment boundaries or hidden states. Retokenising saved segments can differ slightly from the worker's usage counters.

## A separate clock for the same two-pass session

After the first 25 minutes we agreed to let the two-pass session run for up to 45. We left the original output budgets alone and saved the two submissions before any extension. The two-pass attempt hit 65,536 tokens after 37m25s. We resumed the saved OpenCode session in a copy of the checkout with one user message, `Continue.` We checked its session ID, history and original patch. The same worker binary and adapter started with a cold cache. The launch, restart and prompt reload all counted towards the original 45-minute clock.

[Continuation record](measurements/continued.json) and [patch at the stop](patches/continued.patch) are separate from the matched runs. The main table only uses the two original attempts. Stock never received an additional turn. We count only complete HTTP responses in the continuation total.

## A separate check for table names

We wrote [three examples](task/test_names_after.py) after seeing the queries, using a normal table name and both internal names. Each case checks `get`, a duplicate match and a missing key. The internal CTE name takes precedence over an unqualified real table with the same name, even when quoted. A fix could pick a name different from the target under SQLite's case-insensitive identifier matching. These [results](measurements/names-after.json) did not change the original grading.

To verify these observations, use the same commands as below with `continued` as the arm. For the name checks use `--names` on `two`, `continued` and `positive`.

## Replay

The summary check runs with Python 3.10+ and uses only the standard library. Test execution also requires a local git mirror of sqlite-utils with the pinned revision and the [benchmark image](../../environment/) already built. Use the same image for each arm. These commands start from this result directory.

```sh
python3 -ISB verify.py
python3 -B replay/score.py --upstream "$SQLITE_UTILS" base --full
python3 -B replay/score.py --upstream "$SQLITE_UTILS" positive
python3 -B replay/score.py --upstream "$SQLITE_UTILS" per-row
for arm in one two continued; do
  python3 -B replay/score.py --upstream "$SQLITE_UTILS" "$arm" --full
  python3 -B replay/score.py --upstream "$SQLITE_UTILS" "$arm" --author
done
for arm in positive two continued; do
  python3 -B replay/score.py --upstream "$SQLITE_UTILS" "$arm" --names
done
```

The commands recheck the final submissions. They do not regenerate an OpenCode session or its timestamps. The [root project notices](../../THIRD_PARTY_NOTICES.md) cover the included patches.
