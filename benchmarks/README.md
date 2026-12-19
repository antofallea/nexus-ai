# BenchLab

[Technical report](../paper/report.md) · [PDF](../paper/nexus-ai.pdf) · [Initial raw data](results/raw.json) · [Fresh raw data](replication/raw.json)

## Replay without model weights

From the repository root with the gateway installed, run the following. Both scripts only use the recorded output when given `--replay`. CI checks the summaries against the committed reference.

```bash
python benchmarks/study.py --replay benchmarks/results/raw.json --out build/report
diff benchmarks/results/summary.json build/report/summary.json
python benchmarks/replicate.py --replay benchmarks/replication/raw.json --out build/fresh
diff benchmarks/replication/summary.json build/fresh/summary.json
```

The generated policy in `build/report/policy.json` is loadable via `NEXUS_CONFIG`. It applies to this experiment alone. Try a floor of 0.50 on the two synthetic tasks. At the default 0.75 the fitted policy rejects all 32 initial test items. Unseen tasks get zero. The operator priors in `configs/forge.toml` are separate illustrative values.

## Repeat inference

This uses a local model. Git, a Python virtual environment and sufficient disk space for PyTorch and a 269 MB checkpoint are required. The commands below target Linux CPU. The model fetcher checks the pinned revision and six file hashes. No Hugging Face login is needed for the public checkpoint.

```bash
python -m pip install --index-url https://download.pytorch.org/whl/cpu 'torch==2.10.0+cpu'
python -m pip install -c constraints.txt -e '.[forge]' 'transformers==4.57.6'
export NEXUS_MODELS="$PWD/models" NEXUS_DEVICE=cpu OMP_NUM_THREADS=4 MKL_NUM_THREADS=4
python scripts/fetch_smol.py
export HF_HUB_OFFLINE=1
# Optional, used for the published CPU run
scripts/native.sh
export NEXUS_SELECTOR="$PWD/build/libselect.so" NEXUS_SIMILARITY="$PWD/build/libsim.so"
python benchmarks/study.py --out build/new-study
python benchmarks/replicate.py --out build/new-replication
```

The study measures 64 prompts on three routes plus a warm-up. It fits on the calibration split, then replays selected rows from the other split for five quality floors. The replication uses the **committed** policy in `results/policy.json` and makes 96 fresh calls plus a warm-up. Neither run trains model weights. Numeric scoring and strict scoring are defined by `score` in [study.py](study.py). The case generators include the ground truth and all excerpts. Latencies depend on the machine, load and software. Allow for differences in generations across runtimes.

## Fit your own scores

Collect labeled trials on a separate calibration set for every candidate. Each row needs `task`, `route`, `correct` and elapsed `ms`. Use a representative sample and your own correctness criterion.

```python
from pathlib import Path
from nexus_ai.calibrate import Trial, fit
from nexus_ai.schema import Policy

trials = [Trial.model_validate_json(line) for line in Path("trials.jsonl").read_text().splitlines()]
policy = fit(Policy.load("configs/hybrid.toml"), trials)
Path("build").mkdir(exist_ok=True)
Path("build/fitted.json").write_text(policy.model_dump_json(indent=2))
```

Review the generated JSON, run held-out tests and restart with the new policy. The gateway never changes its own policy from production traffic.

To regenerate the paper, install `markdown` and `playwright`, run `python -m playwright install chromium --only-shell`, then `python paper/render.py`. The source text is editorial. Changes to benchmark outputs require updating the report separately.

## GPU validation in rc.2

[Technical report 02](../paper/validation.md) · [PDF](../paper/validation.pdf)

The scripts contain only synthetic tasks. Replay computes the summaries from stored outputs with no model or external requests. Use the repository root with the Python gateway installed.

```bash
python benchmarks/scale.py --replay benchmarks/gpu/raw.json --out build/gpu
python benchmarks/bursts.py --replay benchmarks/gpu-bursts/raw.json --out build/bursts
python benchmarks/formatting.py --replay benchmarks/gpu-formatting/raw.json --out build/formatting
```

For actual generation, start with a clean Python environment on Linux with a compatible NVIDIA driver, CUDA toolkit, C++17 compiler and Rust. The recorded run used PyTorch 2.10.0+cu126, Transformers 4.57.6, driver libraries 595.84 and a CUDA 13.2 build of the independent similarity kernel. Only the scale study requires the NVML temperature and cumulative energy counters. It aborts at 85 °C. These measurements include other processes using the GPU. The energy reading in the raw data is unvalidated and unsuitable for comparing routes.

```bash
python -m pip install --index-url https://download.pytorch.org/whl/cu126 'torch==2.10.0+cu126'
python -m pip install -c constraints.txt -e '.[forge]' 'transformers==4.57.6' nvidia-ml-py
export NEXUS_MODELS="$PWD/models" NEXUS_DEVICE=cuda OMP_NUM_THREADS=4 MKL_NUM_THREADS=4
python scripts/fetch_smol.py
export HF_HUB_OFFLINE=1
CUDA=1 scripts/native.sh
export NEXUS_SELECTOR="$PWD/build/libselect.so" NEXUS_SIMILARITY="$PWD/build/libsim_cuda.so"
python benchmarks/scale.py --out build/live-gpu
python benchmarks/bursts.py --out build/live-bursts
python benchmarks/formatting.py --out build/live-formatting
```

- [Scale](gpu/summary.json) runs 256 questions across five strategies, plus warm-ups. The stored labels ending in `_integer` refer to the early grammar-only experiment, now named `integer_grammar`. Numeric success uses the original scoring rule.
- [Bursts](gpu-bursts/summary.json) starts its own loopback server and compares 16 batches of 16 simultaneous identical prompts in two modes. Every response includes an independent ID, measured time and incremental usage. This is intentionally a duplicate-heavy workload.
- [Formatting](gpu-formatting/summary.json) makes 256 calls using 128 new cases. A trial aborts if the two routes or token counts differ, or if formatted output disagrees with deterministic extraction. We corrected the ordering of retrieval and instruction insertion after an initial run triggered the input consistency check. Both sides of the reported comparison receive identical model inputs.
