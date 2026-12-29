# What a usable second costs

The [aggregate CSV](benchmarks/gpu_costs.csv) describes a historical MiniMax H3 INT8 batch at 960 × 544, grouped by GPU. It records render time and output length, not invoices. The RTX 3090 group is the largest, so the estimates below use it.

## Measured GPU time

| RTX 3090 sample | Value |
|---|---:|
| Renders | 118 |
| Passed technical checks | 109 (92.4%) |
| Total measured rendering | 43,876 seconds |
| Raw runtime | 947.540 seconds |
| Usable runtime recorded | 862.665 seconds |
| Average raw duration per render | 8.03 seconds |
| Render seconds per raw second | 46.31 |
| Render seconds per usable second | 50.86 |

Usable runtime means the batch's recorded usable seconds. The aggregates do not establish final editorial acceptance, how footage was selected or whether retries were fully captured.

## Running on your own GPU

On a local card the marginal cost is electricity. One usable second needs about 51 s of RTX 3090 time. At roughly 350 W that is about 0.0049 kWh per usable second:

| Electricity price | Per usable second | Per usable minute |
|:--|--:|--:|
| USD 0.05/kWh (cheap) | ~USD 0.0002 | ~USD 0.015 |
| USD 0.15/kWh (rough global average) | ~USD 0.0007 | ~USD 0.045 |
| USD 0.35/kWh (expensive) | ~USD 0.0017 | ~USD 0.10 |


These are estimates, not bills. They ignore the card's purchase price, idle power and the rest of the PC. Measure your own wall power for real numbers.

## Reproduce the estimate

```sh
python benchmarks/reproduce.py                       # USD 0.15/kWh, 350 W
python benchmarks/reproduce.py --usd-per-kwh 0.35 --watts 420
python benchmarks/reproduce.py --gpu-usd-per-hour 0.40   # price the same GPU time at your rental rate
```

None of these commands contact a provider.

## Estimate your own scene

If you rent, set `GPU_USD_PER_HOUR` to your provider's rate before rendering. After reviewing the contact sheet and playing the clips, add up the estimated GPU costs in `ledger.jsonl`, including discarded takes. Divide by the seconds of footage you kept, counting each accepted clip once. The local `dry-run` backend produces test patterns and cannot measure MiniMax H3 performance.

## Other cards

| GPU | Renders | Technical passes | Render seconds per raw second |
|---|---:|---:|---:|
| RTX 3090 | 118 | 109 | 46.31 |
| RTX A5000 | 21 | 18 | 43.61 |
| RTX PRO 4000 | 1 | 1 | 43.06 |
| RTX 4090 | 6 | 5 | 29.29 |

Different shot mixes and small samples prevent a reliable cross-GPU ranking. One PRO 4000 render cannot establish a trend.

## What would change the decision?

Track every startup, interruption, retry and idle period, then divide the total by the duration of unique approved footage. Report elapsed time separately. A creator with a deadline may choose a faster card even when it costs more per second.

Model downloads, storage, prompts, references, editing and labor are outside the estimate. The public code and aggregate data cannot prove an all-in episode cost, a comparative savings percentage or the effect of preflight checks.
