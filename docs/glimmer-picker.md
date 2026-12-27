# Glimmer took longer to start coding and finished four minutes earlier

**27 December 2026 · WrenLore member picker · Skeptikal Strata on AMD Strix Halo**

Imagine selecting a user called North Mill and a group called North Mill. You close the dropdown. Which one are you about to give access to? That was the [ticket](../results/glimmer-picker/ticket.txt).

**I’d take the two-pass patch into review.** It put “User” or “Group” beside the name and the remove button, kept both records across separate searches and passed its browser test on the first attempt. On a phone it cut off the email address. I’d fix that before merging.

## Same ticket, same reasoning setting

Only the [released two-pass adapter](https://github.com/LeoStehlik/skeptikal-strata/releases/tag/v2026.12.1) ran on 27 December. We reused the [native R5.3](https://github.com/LeoStehlik/skeptikal-strata/releases/tag/skeptikal-techie-v0.2.34-glimmer-1.5-gfx1151-r5.3) run from the 26th. Both used xhigh. The first client edit came later with the loop, yet its own regression test passed 5m20s sooner.

| Measurement | R5.3 one pass | 2026.12.1 two passes |
| --- | ---: | ---: |
| First edit in the checkout | 11m40s | 14m13s |
| First observed pass of the new browser test | 21m44s | 16m24s |
| Handover | 23m33s | 19m34s |
| Generated tokens across all calls | 38,309 | 26,743 |
| Main session reasoning | 19,856 | 12,482 |
| Main session output including tool calls | 15,867 | 12,239 |
| Auxiliary output | 2,586 | 2,022 |
| Decode tokens per second | 44.42 | 36.47 |
| Model calls | 86 | 64 |
| Tool actions | 106 | 76 |
| Context compactions | 0 | 0 |

**The loop finished 3m59s sooner using 11,566 fewer tokens.** That’s 16.9% less elapsed time and 30.2% less output. The archived run hit six 30-second browser timeouts while getting its test to work. Those commands occupied 200 seconds including their setup. Two-pass avoided them.

| Where the time went | One pass | Two passes | Seconds saved |
| --- | ---: | ---: | ---: |
| Reading fresh input | 226.35 s | 335.22 s | −108.86 |
| Generating output | 862.40 s | 733.33 s | 129.08 |
| Everything else by subtraction | 324.24 s | 105.46 s | 218.79 |
| Wall clock | 1,413 s | 1,174 s | 239 |

Input processing and generation together saved only **20.22 seconds**. Tool time outside any active model request fell from 254.48 to 64.90 seconds. That 189.58-second difference is part of the third row. We measured the union of intervals so overlapping calls count once. The browser timeouts sit inside those timings. Deltas use the original measurements before rounding.

## What the administrator could see

| Held-out checks on the untouched submissions | One pass | Two passes |
| --- | ---: | ---: |
| Ordinary behaviour with numeric counts | 12/12 | 12/12 |
| Readable at 1,440 px | 12/12 | 12/12 |
| Readable at 375 px | 12/12 | 10/12 |
| Additional identity and selection cases | 5/5 | 5/5 |
| Role, search and narrow layout | 4/5 | 3/5 |
| IDs and full records across two searches | 4/4 | 4/4 |
| Original client UI scenarios | 3/3 | 3/3 |
| Full client type-check | Pass | Pass |

The rows overlap. The original component left two identical names in the input. One pass kept those tags and added a second set of labelled rows underneath. Two passes put the identifying text directly on each tag. Both kept the raw names and typed IDs available to consumers even when the first record disappeared from the latest search. The two-pass option cache holds every result seen while mounted. I’d narrow it to selected records before a long-lived deployment.

At 375 px, the two-pass tags clearly distinguished the user from the group. The address was clipped in both search modes. In the space dialog the whole domain disappeared. Its own test located the full string in the page, which still works when the screen shows an ellipsis.

| Submitted at 375 px | Separate layout check at 375 px |
| --- | --- |
| ![Email cut off in the submitted user tag](figures/picker-submitted.png) | ![Full email visible on a second line](figures/picker-wrapped.png) |

We changed four pill styles in disposable copies. They gave each tag a full row, automatic height and wrapping even within long words. Mobile reached 12/12, desktop stayed at 12/12 and the five role, search and layout checks reached 5/5. The official mobile score remains **10/12**.

```tsx
styles={{ pill: { flex: "1 1 100%", height: "auto", whiteSpace: "normal", overflowWrap: "anywhere" } }}
```

Both patches handled numeric one, zero and an absent count. A compatibility probe sent the string `"1"`. One pass omitted the count and two passes printed “1 members”. Both scored 11/12 on that variant. Each submission’s own test passed on its submission and failed on the untouched base. The ESLint configuration failed to initialise identically on the base and both submissions.

## How to read this result

We gave each run a fresh offline copy of [WrenLore before the fix](https://github.com/wrenlore/wrenlore/tree/61117305d7287e52180112c6e8fa280025c0752a), the same ticket and a one-hour deadline. The agent saw one commit, no remote, no reference solution, no extra UI skill and no independent grader. We froze each patch before grading. The independent Chromium checks used synthetic data. No changes were made to WrenLore itself.

Both used OpenCode 2.6.7, native W4A8, the same INT4 weights, DFlash-2, one slot, 131,072 context tokens, a 32,768-token main output limit, temperature 0.2, top-p 0.95 and top-k 20. Both servers had the same prompt renderer and xhigh setting. The two-pass run used a dedicated relay and a 32 GiB free-memory floor. The earlier run used the shared picker and a 16 GiB floor. The first main prompts were 7,470 and 7,468 tokens respectively. One sampled run each can show how the jobs finished. It cannot establish an expected speedup.

This ticket has its own single-pass baseline. We keep it separate from the [three earlier repository tasks](glimmer-two-pass.md).

## Check the records

Run `python3 -B scripts/verify_glimmer_picker.py` from the repository root. It recomputes the numbers from [run metadata](../results/glimmer-picker/run.json), [150 requests](../results/glimmer-picker/requests.csv), [182 tool actions](../results/glimmer-picker/tools.csv) and [individual checks](../results/glimmer-picker/checks.csv). These are saved measurements. The verifier needs neither weights nor a browser.

Time starts at OpenCode launch and stops at handover. Client timestamps have millisecond resolution inside whole-second run boundaries. The first edit excludes a 12-byte scratch file outside the checkout. Decode rate is total output divided by total generation time. The request counts include two auxiliary calls per run. In the checks file, a blank control cell means the separate layout check did not run that case. The original chip-only grader (`score`) overlooked the extra rows in the one-pass patch. The `behavior` suite accepts either presentation. The `numeric` suite also supplies one as a number, and the two viewport suites check clipping.
