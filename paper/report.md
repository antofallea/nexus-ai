# When does a smaller context pay off?

**NEXUS AI · Technical report 01 · December 2026**  
Antonio Fallea / Engineering study · Release candidate · Not peer reviewed

## Abstract

A routing decision can spend computation on irrelevant text or discard a useful fact. We studied this trade-off with one small instruction model, three context budgets and a fixed set of arithmetic and lookup tasks. We fitted task-specific scores on 32 calibration prompts and repeated the experiment on 32 fresh prompts after freezing the policy. Adaptive routing consumed 3,909 tokens versus 9,712 with expanded context. It returned the correct number on 26 of 32 items versus 28 of 32. No strategy reliably followed the requested output format. These results support reporting resource use alongside task success and coverage.

## Decision rule

Each route specifies a model, a context budget, a maximum number of memories, a window, two token prices and a latency estimate. We classify the last message using a deterministic rule or accept a caller-supplied task. The gateway preserves the conversation, ranks unique excerpts by hashed feature similarity and optionally merges ChronoWeave hits by their evidence-aware score. It inserts whole excerpts that fit. Retrieval itself can incur work even if no excerpt is included.

We exclude candidates violating the model choice, locality, estimated window, estimated spend, estimated latency or requested quality floor. For the remaining candidates we minimize the following objective, breaking ties in file order.

```text
estimated USD = (input price × estimated input + output price × cap) / 1,000,000
loss          = estimated USD + latency price per second × estimated seconds
```

With a positive latency price and zero API prices, this selects the fastest feasible route by calibrated median. No candidate means explicit rejection. The predictive scores are population summaries. They cannot guarantee the outcome of an individual request.

## Calibration

For each route and task, let p be observed numeric accuracy over n trials. We use the lower endpoint of the Wilson interval with z = 1.96 and assign zero to unseen tasks. Median latency is pooled across tasks per route. The synthetic templates are correlated, so the bound is a conservative heuristic with no proven coverage after model selection or distribution shift.

```text
lower = (p + z²/(2n) − z √((p(1−p) + z²/(4n))/n)) / (1 + z²/n)
```

<!-- page -->

## Experimental protocol

The checkpoint was [SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct/tree/12fd25f77366fa6b3b4b768ec3050bf629380bac). We used CPU float32, greedy decoding, 12 new tokens, four threads and one warm-up outside measurement. Requests ran serially on an Intel Core i7-13620H. The experiment used PyTorch 2.10.0+cpu, Transformers 4.57.6 and Python 3.14.10. The optional selector and similarity library used Rust and C++ on CPU. No GPU inference, external API, cache, persistent memory, review or calculator contributed to these measurements.

Each pair of prompts shares 16 synthetic station records with randomized codes. A lookup needs one record. An addition problem can ignore all of them. The generator rotates the position of the target record, then randomizes route execution order per item. The three retrieval budgets are 0, 128 and 2,048 estimated tokens. Actual counts below come from the model tokenizer and include generation. The same checkpoint serves all routes.

**Scoring.** We initially misclassified the phrase “station code” and penalized equations containing multiple integers. After inspecting trial outputs we corrected both issues. Numeric success requires a single matching number in the answer, or on the right of the first equals sign for arithmetic. Strict success requires the stripped text to equal the answer. The numeric rule can reward verbose, truncated or otherwise flawed answers. We preserved raw generations and froze the revised method and fitted policy in [commit fa81cca](https://github.com/antofallea/nexus-ai/commit/fa81cca) before the fresh run.

## Exploratory results

We gathered 192 responses across 64 inputs. Half the inputs trained the policy. We replayed the other half using stored responses and timings. Row counts include every attempted item. At higher floors abstention accounts for the complete drop in coverage.

| Strategy | Served | Numeric | Strict | Tokens | Median ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| No context | 32 | 15 | 0 | 1,781 | 218.30 |
| Compact | 32 | 31 | 0 | 6,034 | 312.44 |
| Expanded | 32 | 27 | 0 | 9,746 | 399.70 |
| Auto, floor 0.50 | 32 | 31 | 0 | 3,911 | 262.80 |
| Auto, floor 0.75 | 0 | 0 | 0 | 0 | — |

The default gateway floor of 0.75 rejects every trial with these fitted scores. The replication uses 0.50. This choice follows inspection of the exploratory data. Replay times exclude the extra work of comparing all routes.

<!-- page -->

## Fresh replication

We generated 16 new lookups and 16 new additions using seed 910, new station assignments and larger operands. We called each of three strategies live on every input, in shuffled order, for 96 responses. The inference timings include gateway planning and model generation, excluding network overhead. Every strategy served all 32 items.

| Strategy | Lookup / 16 | Math / 16 | Numeric / 32 | Tokens | Median ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Expanded | 14 | 14 | 28 | 9,712 | 370.63 |
| Compact | 14 | 13 | 27 | 6,032 | 292.35 |
| Auto, floor 0.50 | 14 | 12 | 26 | 3,909 | 268.71 |

**Trade-off.** Relative to expanded context, adaptive routing used 59.8% fewer tokens and median elapsed time was 27.5% lower. Numeric accuracy decreased from 87.5% to 81.25%, a loss of 6.25 percentage points. Against compact context it saved 35.2% of tokens and lost one correct answer. The router chose compact for all lookups and no context for all additions. All strategies scored 0/32 under the strict criterion. Two lookup failures in each condition ended with incomplete three-digit codes. The 12-token cap may have affected the result.

## Interpretation and limitations

These prompts make the value of context unusually predictable. The calibration and replication sets share templates and the study uses one small checkpoint on one machine. Sampling variability, system load and decoding limits can dominate small differences. The results do not establish non-inferiority, cloud savings, energy savings, a general speedup or an optimal policy. A larger evaluation should vary checkpoints, workloads, output limits, deadlines and irrelevant context independently, record power and repeat trials with uncertainty estimates.

## Related research

[FrugalGPT](https://arxiv.org/abs/2305.05176) explores cost-aware cascades. [RouteLLM](https://arxiv.org/abs/2406.18665) learns routing from preference comparisons. [Adaptive-RAG](https://aclanthology.org/2024.naacl-long.389/) varies retrieval with question complexity. [LLMLingua](https://arxiv.org/abs/2310.05736) investigates compression at token level. [Adaptive-k](https://aclanthology.org/2025.emnlp-main.1017/) studies adaptive passage selection. NEXUS combines explicit constraints, inspectable scores and reproducible policy replay. We make no priority claim for these techniques.

The [experiment archive](https://github.com/antofallea/nexus-ai/tree/v1.0.0-rc.1/benchmarks) contains generators, raw responses, measurements and the fitted configuration. The [software](https://github.com/antofallea/nexus-ai) is available under the MIT license. Checkpoint terms remain with the model publisher.
