# Reproducing the benchmark

## Qwen4 and a new SQLite method · 30 December

The [get_many trial](../results/qwen4-early-2026-12-30/) includes the exact prompt, 20 independent checks, every submitted patch and per-request timing. Run the offline verifier from the repository root with Python 3.11 or later.

```bash
sha256sum --strict --quiet -c SHA256SUMS
python3 -ISB results/qwen4-early-2026-12-30/verify.py
python3 -ISB results/qwen4-early-2026-12-30/timeline.py --check
```

To execute the submissions or check the grader against its three controls, follow [Replay a patch](../results/qwen4-early-2026-12-30/#replay-a-patch). You need Git, Docker and a local sqlite-utils checkout. You can grade the work on a CPU without the experimental model or adapter.

## Qwen4 Q8_0 and BF16 PLE · 29 December

[Two-pass coding study](qwen4-two-pass.md) · [Records and units](../results/qwen4-t2-2026-12-29/)

These commands verify the published counters, conditional sampling calculations and chart with Python 3.11 or later. They do not execute model output. The original OpenCode sessions and experimental weights remain private. The [fresh caption ticket](../results/qwen4-t2-2026-12-29/action/) includes its starter task, input generator and grader. Its verifier regenerates the visible fixture and checks recorded counts.

```bash
sha256sum --strict --quiet -c SHA256SUMS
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

## Glimmer 2026.12.2

[Four coding tasks with the same loop adapter](glimmer-2026122.md) · [Data dictionary](../results/glimmer-2026.12.2/README.md)

From the repository root, check each ticket’s timing, request counts, foreground steps, input and patch hashes, review records, browser outcomes, published screenshots, tables and chart. Python 3.10 or later is sufficient.

```bash
sha256sum --quiet -c SHA256SUMS
python3 -B scripts/verify_glimmer_2026122.py
```

To execute the new SQLite implementation patches too, use the same local git mirror and image as the original two-pass experiment. Run the first two commands only if you still need those prerequisites.

```bash
git clone --bare https://github.com/simonw/sqlite-utils.git ../sqlite-utils-fixture.git
docker build -t qwen-coding-replay:20261204 environment
python3 -B scripts/replay_glimmer_t2.py --ordered --task upsert --upstream ../sqlite-utils-fixture.git --full
python3 -B scripts/replay_glimmer_t2.py --ordered --task checks --upstream ../sqlite-utils-fixture.git --full
```

Each command uses a fresh checkout for the selected ticket. The replay checks expected failures as well as successes. `--ordered` selects the 2026.12.2 submission. Omit it for the original comparison. The [review rubric](../tasks/pr189-review/rubric.md) requires human judgement. The verifier checks the [saved browser cases](../results/glimmer-2026.12.2/picker.csv) without launching Chromium. This replay never starts a model or modifies a running service.

## WrenLore member picker

The [member picker benchmark](glimmer-picker.md) has its own R5.3 baseline. Run `python3 -B scripts/verify_glimmer_picker.py` to check the original ticket digest and recompute the two handovers, timing breakdown and browser scores from the archived data.

## Glimmer two-pass

The [December 27 paper](glimmer-two-pass.md) compares the released adapter with the original native one-pass preview on three historical OpenCode tickets. On the fixed short tasks, its comparison is the native stock worker in the same release. The [data dictionary](../results/glimmer-t2/README.md) distinguishes those baselines.

From the repository root, verify the digests and recompute the results with Python 3.10+ and its standard library.

```bash
sha256sum --quiet -c SHA256SUMS
python3 -B scripts/verify_glimmer_t2.py
```

The check joins 325 main-session records to the scorecard and all 148 two-pass requests to the serving counts. It verifies the 72-question comparisons, the two 144-question immediate totals, the graded repair records, the paired 42 and the H100 recipe controls. The 42-problem direct evaluation and the 22-task HTTP comparison have different delivery policies.

To execute all four SQLite submissions on CPU, use a local checkout with the two upstream revisions and the offline image. Skip the first two commands if you already have them.

```bash
git clone --bare https://github.com/simonw/sqlite-utils.git ../sqlite-utils-fixture.git
docker build -t qwen-coding-replay:20261204 environment
python3 -B scripts/replay_glimmer_t2.py --upstream ../sqlite-utils-fixture.git --full
```

The replay uses disposable snapshots, one patch per snapshot. Containers run without networking. It checks the ordered trigger logs, seven wide-table cases, four statement layouts, the original and repeated schema transformations, acceptance tests and regressions. Add the full original suites with the flag shown. An exit code of zero means the saved observations reproduced, **including** the duplicate writes and the 13/15 schema score.

No weights are needed for either check. Neither command starts an agent, repeats training or reruns a PostgreSQL review. To run your own inference comparison see the [tagged release guide](https://github.com/LeoStehlik/skeptikal-strata/blob/v2026.12.1/docs/GLIMMER_T2.md#run-the-experiment).

## December 26 · Reasoning effort and time to handoff

The [effort comparison](qwen4-effort.md) and [time breakdown](time-to-handoff.md) share `scripts/verify_effort.py`. From the repository root, use Python 3.10+ and the standard library for the saved data.

```sh
sha256sum --quiet -c SHA256SUMS
python3 -B scripts/verify_effort.py
```

For the optional CPU replay, use the same local checkout and container image as the original benchmark below. This applies the recorded low-effort patch to the pinned base, reruns the acceptance, regression and original suites, and tests batching and trigger counts at the SQLite variable boundary.

```sh
python3 -B scripts/verify_effort.py --upstream /path/to/sqlite-utils
```

The [records](../results/qwen4-r2-effort/) include action identities for repeated steps, per-call counters, and the low and off controls. Stopped calls are excluded from completed-token totals. The off run left no patch to replay.

## December 25 · Glimmer R5 and experimental R6

[Reproduce the Glimmer comparison](glimmer-r5-r6.md#check-the-numbers-and-run-the-sql) with the same CPU image and a local sqlite-utils checkout. The offline audit verifies the eight tables. The SQLite runner replays 15 submitted patches and four independent repairs, keeping the original failures in the record.

## Replay the four archived patches on CPU

Use Linux with Git, Docker, Python 3 and `tar`. The two tickets use different source revisions. The replay script selects the right revision for each, creates a disposable directory and runs pytest on the package with its original tests. A GPU, model credentials and OpenCode are only needed if you want to generate a new attempt on a GPU-backed endpoint.

```bash
git clone https://github.com/LeoStehlik/local-llm-coding-bakeoff.git
cd local-llm-coding-bakeoff
sha256sum -c SHA256SUMS
docker build -t qwen-coding-replay:20261204 environment
python3 scripts/replay.py --full --author-tests
```

The acceptance results printed for the four candidates should be **14/14 and 14/14 for upsert**, and **8/15 and 13/15 for schema** in Qwen4, Flash-Next order. The script checks failed case names too. It verifies both original baselines and upstream positive controls, runs the post-hoc probes, and ends with `All requested results match the recorded evidence.` Each available set of model-added tests is also applied to the unmodified base and to the corresponding candidate. [Expected results by case](../results/scorecard.json)

To replay one submission, use its folder name as the arm. For repeated runs or offline use, clone the upstream repository once. An existing complete clone works too.

```bash
git clone --bare https://github.com/simonw/sqlite-utils.git ../sqlite-utils-fixture.git
python3 scripts/replay.py --upstream ../sqlite-utils-fixture.git \
  --task checks --arm flash-next-2p --full --author-tests
```

The first build needs internet access to obtain the base image, Debian packages and pinned Python dependencies. Git needs the upstream commits once. After that, grading runs with container networking disabled. Both recorded upstream controls have acceptance and targeted results. Full original-suite results were recorded for the baselines and model submissions. [Image recipe](../environment/Dockerfile) · [Python dependency versions](../environment/requirements.lock)

**Verification on December 5, 2026.** A clean build and replay of both tickets reproduced the four exact scores, all targeted and recorded full regression counts, every recorded model-authored test outcome and both secondary probes. Python and SQLite were 3.13.5 and 3.46.1 in the original environment. The Dockerfile pins the Debian base image by digest and Python packages by version. Debian package mirrors can move, so a later image build can have a different image ID. To record your version, run the following.

```bash
docker run --rm qwen-coding-replay:20261204 python -c \
  'import sqlite3, sys; print(sys.version); print(sqlite3.sqlite_version)'
```

## Generate an independent submission

This path needs a real OpenCode 2.3.2 Linux binary, the source clone, the replay image and an operator-supplied OpenAI-compatible inference endpoint. Load a single model with the settings from the serving manifest. For Flash-Next, verify the live engine has the specified adapter loaded with two passes and xhigh reasoning. The model ID alone cannot establish the pass count. The original runs used fresh model processes and a separate agent host. [Serving manifest](../environment/serving.json) · [Runtime and controls](method.md)

The example assumes the endpoint is reachable as plain HTTP on the agent host at `127.0.0.1:8000`. Set that host and port to your reachable service or local tunnel. The runner mounts a private Unix socket into a network-isolated container and calls the model through that socket. Supply `BENCH_MODEL_KEY` in the operator shell if your endpoint requires authentication. The runner reads it when preparing its temporary OpenCode configuration.

```bash
relay_dir=$(mktemp -d)
socat UNIX-LISTEN:"$relay_dir/model.sock",fork,mode=0600 TCP4:127.0.0.1:8000 &
relay_pid=$!
trap 'kill "$relay_pid" 2>/dev/null || true' EXIT

python3 scripts/run_attempt.py \
  --arm flash-next-2p --task checks \
  --upstream ../sqlite-utils-fixture.git \
  --opencode "$(command -v opencode)" \
  --socket "$relay_dir/model.sock" \
  --output ../fresh-flash-next-checks
```

Use the path to the executable if `opencode` on your PATH is a wrapper. An endpoint using another model ID can specify `--model-id`. Choose a new output directory for each run. Switch the service to the other model, verify readiness and run `--arm qwen4` with the same task and a different output path. For a full repeat use the four-run order documented in the method. Keep the public benchmark repository outside the mounted checkout so the agent cannot simply inspect the answers.

The runner sends the saved prompt with surrounding whitespace stripped, matching the original invocation. It creates a new, single-commit working tree, uses a disposable agent home, limits execution to an hour and captures the resulting `changes.patch`. Exit code 124 records a timed-out attempt. Look at `stats.json` for the agent outcome and reported token count. The output directory also contains private session and event files. The portable runner's endpoint, socket and result capture were smoke-tested using a mock response. The four measured submissions came from the original live model runs.

Grade the resulting patch under the same independent rules with this command. It prints observed counts and the failed case names for a new attempt.

```bash
python3 scripts/replay.py --upstream ../sqlite-utils-fixture.git \
  --task checks --patch ../fresh-flash-next-checks/changes.patch --full
```

## Inspect the evidence

| Question | File |
|---|---|
| What exactly did the models receive? | [Upsert prompt](../tasks/upsert/prompt.txt), [schema prompt](../tasks/checks/prompt.txt) |
| What did they change? | [Qwen4 patches](../patches/qwen4), [Flash-Next two-pass patches](../patches/flash-next-2p) |
| How are tests run and checked? | [Offline grader](../scripts/grade_checkout.py), [replay and expected-result checks](../scripts/replay.py) |
| Which observations were post-hoc? | [Mixed-batch statement probe](../tasks/upsert/batch_probe.py), [sequence allowance](../tasks/checks/sequence_probe.py) |
| What went into the timeline? | [Aggregate events](../results/progress.csv), [figure source](../analysis/plot_progress.py) |

In the CSV, time is in seconds since session creation. A usage event records cumulative generated tokens through a reported assistant message. The edit events carry elapsed time and can occur between usage reports. Finish and timeout mark the observed endpoint or external deadline. To redraw the figure, install Matplotlib in a separate Python environment and run `python3 analysis/plot_progress.py`. The checked-in PNG lets readers inspect the result without installing plotting dependencies.
