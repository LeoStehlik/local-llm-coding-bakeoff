# Glimmer text attention on four OpenCode tasks

[Report](../../docs/glimmer-2026122.md) · [Verify and replay](../../docs/reproduce.md#glimmer-2026122) · [Skeptikal Strata v2026.12.2](https://github.com/LeoStehlik/skeptikal-strata/releases/tag/v2026.12.2)

All eight attempts used the **same 150-update two-pass adapter**, Meta INT4 weights, native W4A8, DFlash-2 and xhigh. The older attempts come from the [three original tickets](../glimmer-t2/) and the [picker run](../glimmer-picker/). The four new attempts used the released two-pass executable with `--attention-order whole` explicitly selected. The default without the switch was tested separately in the [runtime release](https://github.com/LeoStehlik/skeptikal-strata/blob/v2026.12.2/docs/GLIMMER_ORDER.md).

## What the records mean

| File | Contents |
| --- | --- |
| [runs.json](runs.json) | Starting revisions, ticket and executable hashes, inference settings, start times in UTC, handovers, compactions, calls, tools and grades. |
| [steps.csv](steps.csv) | OpenCode main-session usage by step. Generated tokens include reasoning. |
| [requests.csv](requests.csv) | Worker counts and elapsed milliseconds for each completed request. `main_step` joins by version, task and step. Zero means the call is outside the foreground step list. |
| [writes.json](writes.json) | Final values, actual write order, revision counters, batch shapes and six-row examples on the new upsert patch. |
| [rebuilds.json](rebuilds.json) | First transform of a line comment, enforcement afterwards and two second-drop checks on the new schema patch. |
| [review-controls.json](review-controls.json) | Rubric digest and paired control results for rename and archive operations on the reviewed and earlier revisions. A passing control means the observation reproduced. |
| [picker.csv](picker.csv) | One row per browser case with the two pass/fail results. The suites overlap. Keep the viewport, behaviour and stress rows separate. |
| [picker-controls.json](picker-controls.json) | Judge hashes, exit codes, lint baseline and separate layout checks, including SHA-256 digests of the published screenshots. Zero means success. The identical lint startup failure leaves lint ungraded. |
| [picker-tools.csv](picker-tools.csv) | Tool actions and times in milliseconds since the new picker launch. The observation column distinguishes browser timeouts, an assertion failure and passes of the new test. A completed shell action can contain a test failure. |

The old worker digest starts with `8e56e600`. The new one starts with `708bf05c`. The adapter starts with `1e30a760`. Full SHA-256 digests are in the run file. Each new job started with an empty agent home and a fresh worker. We compared the ticket, repository revision and OpenCode executable within each pair. The [bulk write](../../tasks/upsert/prompt.txt), [schema](../../tasks/checks/prompt.txt) and [blind review](../../tasks/pr189-review/prompt.txt) runs use OpenCode 2.3.2. The [member picker](../glimmer-picker/ticket.txt) uses 2.6.7.

Each ticket has an independent clock and an earlier matched attempt. Within a single attempt use `all.generated / all.decode_s` for decode throughput. Fresh and cached counts are summed over requests and can count the same prefix many times. A tool call, a model request and a foreground step are different units. First edit is time to the first recorded source edit. Time to handover includes tool work and ends before independent grading. Figures use unrounded timings, except for the picker's recorded whole seconds.

For the earlier picker test times see the [two-pass tool observations](../glimmer-picker/tools.csv). A first pass is the end of the first command that reported success for that test. The browser probes use synthetic data. The separate long-address probe at 1,440 px has its own layout record. The ordinary desktop suite uses shorter addresses.

The [SQLite patches](../../patches/glimmer-2026.12.2/) contain the untouched implementation portions of the submissions. The verifier checks the archived counts and hashes. The separate replay executes these two patches in a fresh Docker environment. Review marks use the [frozen rubric](../../tasks/pr189-review/rubric.md) and require human judgement. The picker archive records the observed browser outcomes. Recomputing those totals does not re-run the browser. Raw conversations, reasoning text, client homes, local access settings and model weights are excluded.
