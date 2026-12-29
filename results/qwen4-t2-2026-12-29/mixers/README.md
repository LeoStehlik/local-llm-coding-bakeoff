# Four mixers did not cure Qwen4’s repetition

29 December 2026 · Skeptikal Strata on AMD Strix Halo · SQLite replay at high reasoning

We suspected our Qwen4 adapter fed too much information back into the second pass. [Titus](../talus/) has four active mixers. Ours has sixteen, plus 56 layer updates. We switched those components off separately and together. **Keep the trained adapter intact for experiments. Keep single pass for daily use.**

Stock Qwen4 behaved differently on either side of the first occurrence. When we started 64 tokens before the passage, neither seed produced a matching 64-token span. When the input already contained the first 1,318 of its 1,382 tokens, both seeds reproduced the following 384 tokens exactly. This distinction matters when diagnosing how a repeat starts and what sustains it.

## What each configuration actually did

Each row covers the same two calls, two starting points per call and two seeds. We separately checked three short tool requests and the same long edit on two seeds.

| Active mixers | Layer LoRA | Copied positions / generated | Reasoning closed | Tool call started | Decode tok/s |
| --- | --- | ---: | ---: | ---: | ---: |
| 16 | On, revised sidecar | 1,848 / 3,072 | 2/8 | 2/8 | 31.38 |
| 4 | On | 1,851 / 3,072 | 0/8 | 0/8 | 31.39 |
| 16 | Off | 1,866 / 3,072 | 2/8 | 2/8 | 31.36 |
| 4 | Off | 1,851 / 2,973 | 1/8 | 1/8 | 31.35 |
| Stock, single pass | No sidecar | 2,176 / 3,072 | 0/8 | 0/8 | 44.36 |

Removing twelve mixers with LoRA still on changed the total by **three tokens**. One four-mixer reply with LoRA off ended early with a valid `grep` call to an existing file at token 285. That accounts for the differing denominator. Throughput divides the summed worker tokens by the summed decode time for just these eight replies. Zeroing the outputs leaves all the two-pass work in place.

All 25 control replies passed the parser and original tool schemas. All ten proposed edits applied once to the intended source and left parseable Python. Both 16-mixer versions reproduced the recorded file twice. Four mixers with LoRA on did so once. The other edits differed at the syntax-tree level. The [original patch](../high/) itself missed some write-order cases, so reproducing it is a consistency check.

### A choice between another copy and a tool call

On call 27, at the same prefix of 88,915 tokens plus 156 new tokens, the full adapter favoured ending reasoning. Removing the layer updates barely moved that decision. Removing twelve mixers reversed it.

| Mixers | Layer LoRA | Estimated chance of ending reasoning at that position |
| --- | --- | ---: |
| 16 | On | 92.57% |
| 16 | Off | 95.94% |
| 4 | On | 0.00013% |
| 4 | Off | 0% after filtering |
| Stock | No sidecar | 0% after filtering |

This is one position we inspected after seeing the branches. [The anonymised top 20](decision.json) let us recompute the choice. Both seeds in both 16-mixer conditions actually closed there. A zero refers to the sampling filters at that prefix. It says nothing about a later opportunity to stop.

The 384-token window cut four edit calls in progress. We separately [replayed those starts](completions.json) with allowances of 1,024 and then 4,096 tokens, verifying every earlier token at each step. The two full-adapter calls finished at **2,087 and 2,036 tokens**. With the 56 layer updates disabled they finished at **2,212 and 2,111 tokens**. All four calls passed the tool schema, replaced a unique source span and left parseable Python. The four syntax trees differed. We did not execute the generated code or grade these single edits as complete solutions. Only replies already inside a tool call got extra time. This follow-up tells us what those starts led to. It cannot rank eventual completion rates across all five configurations.

### Did the next call inherit the problem?

Call 30 carried all 24,576 tokens of the earlier reasoning segment, including five complete copies and part of a sixth. Every configuration matched the recorded first 384 tokens at both starting points on both seeds. That is **20/20 short continuations**, all drawn from one recorded reply. We did not reproduce twenty independent coding failures.

We then kept the full adapter, both seeds, the 2,080-token lead-in on call 30 and every tool call and result. We edited only the earlier assistant reply. We cut **7,521 tokens** in each condition and re-rendered the requests. All three inputs were 92,390 tokens long.

| Complete earlier copies retained | Earlier unrelated tokens removed | Tokens removed from the repeated block | Copied positions, seed 1 | Seed 2 |
| ---: | ---: | ---: | ---: | ---: |
| Five plus a partial copy | 7,521 | 0 | 320 | 320 |
| One | 1,382 | 6,139 | 91 | 91 |
| None | 0 | 7,521 | 91 | 91 |

The four one-copy and zero-copy replies were identical across all 384 tokens. The 91 positions they still copied traced to a shorter fragment earlier in the same reply, before the repeating block. With five copies, the two outputs differed. Both covered 320 positions in matching windows. Only one matched the recorded answer for all 384 positions.

That is **71.6% fewer matching positions** at fixed input length. The change in history had a larger effect here than switching off any combination of adapter components. None of the six probes closed reasoning within the window. We still have no evidence of an earlier successful edit on a complete job. This is a follow-up on one thread. Keeping lengths fixed required deleting different content in each condition.

[History measurements](history.json) give the input digests and overlap ranges. In the recorded reply, the repeated block spans the half-open interval `[17055, 24576)`. We retained its full length, its first 1,382 tokens or nothing. Any balancing cut began at offset 1,025. The short matching fragment was at `[9600, 9691)`.

## What we held fixed

We used the [SQLite run at high reasoning](../high/) on Qwen4-35B-A3B, Q8_0 backbone, BF16 per-layer embeddings and INT8 KV cache. The AMD Strix Halo worker on Linux had a 262,144-token context and 4,096-token prefill chunks. All five conditions used the same executable with drafting off. Stock here means single pass without the adapter. The daily profile can use drafting.

We reconstructed the OpenCode 2.6.7 request bodies. All seven used here matched their logged SHA-256 digests, including calls 27 and 30 at 70,542 and 97,831 input tokens. We re-rendered the high prompts and supplied the saved lead-in as input to the native worker. That reproduces the text and token prefix. The original OpenCode run also had a particular cache history and random draws, which these probes do not reproduce.

The [revised sidecar](../retry/) had 900 training updates and 72 further updates. To disable a component we zeroed its output matrix, preserving all other bytes. Removing the layer updates disabled 32 core and 24 coda LoRA outputs. The four retained mixers were at layers 15, 19, 23 and 27. Those are [Titus’s positions](../talus/layout.json). Our rank-32 mixers were trained together. Titus uses a learned entry and rank-128 mixers. This experiment measures the effect of removing trained components. Training a smaller adapter from scratch could produce a different result.

## How to read the counts

* The two saved replies contained the same 1,382-token passage in different rotations. On each reply we branched 64 tokens before the first full occurrence and 64 before its next copy. Those offsets were 16,991 and 18,373 on call 27, then 2,080 and 3,462 on call 30. Both seeds, 1 and 2, used temperature 0.2, top-p 0.95 and top-k 20. Each free continuation at a failure point could emit up to 384 tokens. The receipt uses `full`, `sparse`, `mix`, `sparse_mix` and `stock` in the order of the first table.
* **Copied** counts generated positions in an exact 64-token window found both in the passage and in that branch’s input. We match all rotations and count overlapping windows once. **Cycle overlap** drops the second condition. Matching the recorded answer can include content the model has yet to see, particularly on call 27. A shorter match could simply mean different wording.
* In a separate scoring pass we supplied the next 320 recorded tokens. We report the final 256 after the 64-token approach to each boundary. This asks which tokens the worker favoured when the prior tokens were held fixed. These positions contribute nothing to the free-generation totals.
* Five control replies per configuration came from the first three ordinary tool requests (one seed each, up to 256 tokens) and the edit on call 29 (two seeds, up to 640). We used the shipped parser and the original JSON schemas. For the edit we applied the preceding recorded edit to the source at `8c3da23`, required one unique old string and parsed each proposed replacement as Python. No generated command ran. This checks whether the edit was usable, leaving the correctness of the finished SQLite solution open.

## Evidence and checks

Run from the root of this repository with Python 3.11 or later.

```sh
python3 -ISB results/qwen4-t2-2026-12-29/mixers/verify.py
```

[meta.json](meta.json) holds input and sidecar identities. [design.json](design.json) fixes the branches and caps. [samples.json](samples.json) gives per-response digests, intervals, parser results and worker counters. [summary.json](summary.json) aggregates the primary experiment. The [overlap counter](overlap.py) accepts local token arrays. The [mask checker](masks.py) can independently reconstruct the variant digests in memory from the exact original sidecar.

Each line of [scores.jsonl](scores.jsonl) gives the condition, branch, zero-based position, top-choice match, natural log probability of the supplied token, estimated sampling probability, log-probability margin against its strongest competitor, estimated probability of closing reasoning and whether closing ranked first. We apply the worker’s top-k and top-p filters before temperature. The two sampling probabilities use the logged top 20 and are rounded to ten decimal places.

The verifier links the design to the previous receipts, checks equal forced targets and recomputes counts from the published intervals. We also checked each free reply with the standalone counter before publication. The prompts, generated text, raw token sequences and experimental weights remain private. Public checks cover the numeric evidence. They cannot rerun private inference.
