# Time to a checked answer

The release experiment covers **96 synthetic arrivals** across two held-out seeds, with four fixed payoffs per arrival. All six methods produced matching snapshot hashes, statuses and exact rational hedge prices. There were 92 complete intervals per contract, four proved inconsistencies and no solver failures. Every endpoint passed the independent 0.00001 USDC gap target. The largest observed gap was about 0.000000200002 USDC. The mean interval was **59.13% narrower** than [0, discounted cap] over the 368 consistent contract observations.

## Observed performance

The streaming method had the lowest observed p95, 13.1% below warm HiGHS. Warm HiGHS had the fastest median, highest throughput and lowest p99. The results support a p95 reduction on this run. They do not establish a general speedup, live trading suitability or a production latency guarantee.

| Method | p50 ms | p95 ms | p99 ms | Checks¹ ms | Arrivals/s | Peak MiB | p99 lag s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BoundFlow | 780 | 1,807 | 3,712 | 185 | 1.13 | 61.2 | 43.10 |
| Cold HiGHS | 1,097 | 2,167 | 3,496 | 158 | 0.83 | 58.7 | 57.49 |
| Warm HiGHS | 677 | 2,080 | 2,758 | 103 | 1.33 | 66.1 | 39.45 |
| Full vertices and rays | 3,036 | 4,733 | 6,416 | 248 | 0.34 | 60.5 | 149.65 |
| Cutting planes | 1,674 | 2,801 | 3,714 | 145 | 0.61 | 59.4 | 79.34 |
| Recheck cache + warm fallback | 986 | 3,419 | 5,882 | 258 | 0.85 | 62.0 | 62.78 |

¹ Median extra checker time included in the service measurement. This verifier uses a separately loaded module with its own caches. Its timing includes book replay and decoding. It runs in the worker process. The standalone clean-checkout test uses a separate interpreter.

At a simulated 5 ms interarrival spacing **every method reached 47 unfinished earlier arrivals** on at least one 48-arrival stream. None kept up. Lag includes queueing. All methods use each complete input prefix without skipping, batching or looking ahead. Equal freshness here means the same last ingested event and TTL, not equal wall-clock delivery. Results generated while backlogged must not be treated as current prices.

## What was compared

- **BoundFlow** reuses checked portfolios, moves probability mass on existing supports using exact linear maps and falls back to warm simplex. Across 736 endpoints it reused 420 laws, transported 221 and requested 95 primary solves plus 36 auxiliary finite boxes. It handled 59 of 92 consistent arrivals without a primary solve.
- **Cold** rebuilds a full HiGHS model for every endpoint, retaining shared geometry. **Warm** keeps every full model and its available simplex basis, updating costs and availability. Both solve every endpoint. **Vertices** also reconstructs the entire grid and ray data per endpoint.
- **Cutting** starts with both rays and vertices on the axes, separates the proposal on the entire exact arrangement and adds a violating point. An unbounded restricted model gets the remaining rows before any inconsistency test. This simple baseline enumerates candidate points for separation.
- **Recheck cache** tests the same six recent portfolio/law templates without mass transport and uses warm fallback to reach equal accuracy on misses. It solved 309 endpoints and handled 17 complete consistent arrivals without a solve.
- **Frozen cache only** seeds once per stream and never solves again. On the 90 later consistent arrivals it certified just 3 complete updates, missing 87. It also recognized four direct crosses. Its attempts took 5.96 seconds in aggregate excluding seeding and independent book construction. A miss supplies no verified completion time. This is why only the fallback variant appears in the equal-coverage table. [Coverage by sequence](../results/heldout/cache-only.json)

Every numerical solve uses single-threaded HiGHS simplex, presolve off. The same rational recovery, exact checker and per-endpoint gap gate apply. Service time uses a monotonic wall clock and includes initialization at the first event, event handling, all solves and repairs to finite support, in-engine certification, JSON proof serialization and a second complete exact verification. Input generation, imports, file I/O, HTML and statistics are outside the timer. Peak resident set is the worker high-water mark including imports and retained measurements. Throughput is arrivals divided by summed service time. Percentiles use nearest rank, so p99 here is the maximum. Queueing is simulated from service times using a FIFO server empty at each stream start. Tightening is the mean of 1 − (U−L)/(D C), equally weighted over consistent contracts.

## Reproduce

The machine was a managed Darwin arm64 environment with Python 3.12.13, NumPy 2.3.5, SciPy 1.17.1 and bundled HiGHS 1.12.0. The fixture generator uses fixed seeds 271828 and 161803 selected after the development run. They share its event pattern. Repricings and sizes vary, with partial sides, withdrawn instruments, resets, crosses and far-tail bids. These are generated holdouts, not independent market captures. Tests now include a regression drawn from them. One run per method, fixed order and variable host load limit statistical conclusions. No hardware isolation or cross-platform latency replication was performed.

From the checkout in a Python 3.12 virtual environment on macOS or Linux, run the following commands.

```sh
python -m pip install . numpy==2.3.5 pytest
python -m pytest -q
python -m bench.run out/reproduced
python -m bench.cache_only > out/reproduced/cache-only.json
```

The driver aborts on a failed verification, excessive gap or mismatched sequence of snapshots, statuses or prices. Compare [summary and input hashes](../results/heldout/summary.json) and the six [per-arrival CSV files](../results/heldout/). Performance numbers will vary. The first [development measurements](../results/summary.json) are retained with their [original code](https://github.com/nazeeh111/BoundFlow/tree/2b2bd79). They used different seeds and shared caches between the in-engine check and its replay. The zero-gap development trial encountered a positive finite-witness gap. The 0.00001 target was set before the held-out run. Do not pool the two runs.
