# GPU routing and repeat requests

**NEXUS AI · Technical report 02 · December 2026**<br>
Release candidate 2 / Engineering validation · Not peer reviewed

## Main result

Automatic context selection used 59.8% fewer tokens than expanded context in a paired test on 256 synthetic prompts. The fixed compact route returned the highest number of correct numeric answers. The median time difference between automatic and expanded context was only 2.95 milliseconds. The experiment offers no clear evidence of a large latency improvement on this GPU.

## Experiment 1 · Context size and constrained decoding

We used one SmolLM2-135M-Instruct checkpoint with greedy decoding and 12 output tokens. Each of 128 random station-code questions and 128 additions ran under all five strategies in shuffled order. Inputs included 16 records per query, even for arithmetic. The same city can recur with different records. The cache, review workflow and arithmetic overrides were disabled.

We reused the [CPU study policy](https://github.com/antofallea/nexus-ai/blob/v1.0.0-rc.2/benchmarks/results/policy.json) with a 0.50 score floor and no recalibration. The router chose compact context for every lookup and no context for every addition. These are synthetic data from two templates. Performance on unrelated queries remains unknown.

| Strategy | Numeric / 256 | Exact / 256 | Tokens | Median ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Expanded text | 210 | 0 | 77,869 | 123.71 | 129.75 |
| Compact text | 220 | 0 | 48,319 | 121.26 | 128.01 |
| Automatic text | 214 | 0 | 31,313 | 120.76 | 126.53 |
| Expanded digits | 16 | 16 | 77,044 | 67.53 | 132.23 |
| Automatic digits | 16 | 16 | 30,565 | 66.09 | 132.14 |

**Scoring.** Numeric accuracy follows the original rule. It looks for one matching number, taking the right side after an equals sign for arithmetic. This can miss correct sentences that also repeat the operands. Exact scoring compares the stripped reply to the expected integer. All three text strategies answered 114 of 128 lookups correctly by the numeric rule. Arithmetic accounts for their differences.

**Failure mode.** Restricting generation to decimal tokens with an optional leading minus made every output syntactically valid, yet both constrained strategies failed all 128 additions. Many responses repeated digits until the cap. This experiment is retained under the API setting `integer_grammar`. It is excluded from the console.

<!-- page -->

## Experiment 2 · Extracting a final number

To test a different way of producing strict output, we paired 128 fresh prompts with the same model, the automatic policy and a 24-token limit. One call returned text. A second call used the integer formatter. Both presented the same prompt and context to the model. The formatter accepts complete integer replies, simple equations or a narrow set of sentences with an integer answer. It never uses the reference label or performs arithmetic. Truncated and ambiguous replies are rejected.

| Task | Inputs | Exact raw | Exact formatted | Wrong formatted | Rejected |
| --- | ---: | ---: | ---: | ---: | ---: |
| Lookup | 64 | 0 | 64 | 0 | 0 |
| Addition | 64 | 0 | 46 | 18 | 0 |
| Total | 128 | 0 | 110 | 18 | 0 |

All 128 formatted replies matched replay of the formatter against their paired raw answers. This improves parseability. A wrong calculation remains wrong. The tasks and output limit changed between experiments 1 and 2, so the two accuracy scores cannot measure the isolated effect of switching the method.

## Experiment 3 · Simultaneous duplicates

We sent 16 simultaneous identical HTTP requests per batch to a loopback Uvicorn gateway. Each of 16 distinct addition prompts ran once per mode, alternating which mode went first. The model was warm and the server held a single checkpoint. We measured client wall time over 512 responses including waiting in the generation queue.

| Mode | Requests | Model calls | Tokens | Median ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cache off | 256 | 256 | 13,056 | 1,060.15 | 1,991.07 |
| Exact reuse | 256 | 16 | 816 | 153.60 | 186.60 |

Every group returned the same answer across modes. In exact mode 240 followers shared in-flight work. This reduced model calls by 93.75% for the constructed duplicate traffic. Unique requests cannot obtain this benefit. The gateway reports zero additional model usage for followers.

<!-- page -->

## Environment and interpretation

All three experiments used an NVIDIA GeForce RTX 4050 Laptop GPU with PyTorch 2.10.0+cu126, Transformers 4.57.6 and bfloat16 weights. The Rust selector and CUDA similarity kernel were enabled. The adapter measured prompt and completion tokens using the checkpoint tokenizer. We excluded one warm-up per strategy in the first experiment and a single warm-up in the burst test.

The first run included 1,280 measured generations over 136.463 seconds. PyTorch reported a peak allocation of 288,623,104 bytes, excluding driver context, other processes and allocations outside its allocator. The raw archive includes an NVML energy counter delta. It reflects the shared board, and the implied power differed substantially from spot readings. We exclude this counter from any savings claim.

**Scope.** These studies evaluate one model, one local GPU, short completions, a small vocabulary of synthetic prompts and one serial model worker. Kernel precision and sampling may vary across machines. The benchmark does not establish a quality guarantee, a general speedup, energy savings or cloud billing reductions. The GPU driver libraries were isolated for validation. No system driver was replaced.

## Deployment checks

A GitHub-hosted runner created a disposable Kubernetes cluster with kind. The deployment served a completion, enforced Bearer authentication, exposed metrics and recovered a ChronoWeave record from a persistent volume after replacement of the gateway pod. The workflow destroyed the cluster at the end. There was no production rollout.

A separate runner downloaded a pinned llama.cpp build and a checked Q8 checkpoint. The gateway's cloud HTTP adapter rejected an untrusted TLS certificate, an incorrect API key and a local-only request. It accepted a valid authenticated completion and checked the reported usage against configured test prices. The provider ran on the hosted runner. The test did not call a commercial inference service or validate its bills.

## Reproduction

[BenchLab](https://github.com/antofallea/nexus-ai/tree/v1.0.0-rc.2/benchmarks) contains all generators and raw outputs, with replay instructions for machines without a GPU. The [acceptance workflow](https://github.com/antofallea/nexus-ai/blob/v1.0.0-rc.2/.github/workflows/acceptance.yml) runs the deployment and TLS tests. The original [CPU study](https://github.com/antofallea/nexus-ai/blob/v1.0.0-rc.2/paper/report.md) documents calibration and the related research.
