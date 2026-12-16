# BoundFlow

**Which static hedge still works when an option quote disappears?**

BoundFlow is a Python library, CLI and offline workbench for fixed capped BTC and ETH baskets and spreads. It updates price bounds in arrival order from incomplete linear USDC options. You can check the cash, option positions and finite joint distributions with Python alone. No complete marginals, correlation assumptions, API keys or order routing.

[Download v0.1.0](https://github.com/nazeeh111/BoundFlow/releases/tag/v0.1.0) · [Proof and model](docs/model.md) · [Data recipe](docs/data.md) · [Benchmarks](docs/results.md)

## Follow the withdrawal

One synthetic basket pays the positive part of 0.1 BTC plus 1 ETH less 12,000 USDC at the common fixing, capped at 1,000 USDC.

| Arrival | Market change | Lower | Upper | Lower gap | Upper gap |
| --- | --- | ---: | ---: | ---: | ---: |
| 3 | BTC 90,000 call offered at 1,400 | 0 | 310 | 0 | 0 |
| 4 | Ask falls to 1,100 | 0 | 280 | 0 | 0 |
| 5 | Ask withdrawn | 0 | 1,420/3 | 0 | 0 |

The 280 USDC hedge uses 1/10 of the 90,000 BTC call and one 3,000 ETH call. At arrival 5 its BTC leg is unavailable. A hedge first seen at arrival 2 still works. It holds **1/15 of the 85,000 BTC call and 2/3 of the 3,000 ETH call**. Its cost is 5,400/15 + 170 × 2/3 USDC. A verified distribution attains that cost, proving the replacement is optimal under the model.

At arrival 7 a crossed book admits a negative-cost portfolio dominating zero. The workbench withholds the interval, shows the contradiction and labels a proposed withdrawal as hypothetical. At arrival 10 a sequence gap clears earlier quotes.

## Check without a solver

From a checkout with Python 3.11 or newer, the [checker](boundflow/check.py) and the two JSON files suffice. The release also includes a self-contained HTML workbench that opens offline.

```sh
python -I -S boundflow/check.py examples/withdrawal.json examples/proofs.json
```

The checker replays the trusted input, verifies the full arrival chain and reconstructs the exact rational proof for every snapshot. It checks vertices and unbounded directions of the nonnegative quadrant. Altering a quote, a probability or a gap invalidates the affected evidence. A hash does not establish data provenance on its own.

## Recompute and explore

Tested with Python 3.12. Use a virtual environment. The package pins SciPy 1.17.1 for its bundled HiGHS interface. You can also install the wheel from the release.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install .
boundflow replay examples/withdrawal.json -o updated.json --workbench replay.html
boundflow check examples/withdrawal.json updated.json
```

Open `replay.html` locally. Pick an arrival on the stepped chart or use Previous and Next. Select the contract and endpoint to see the exact hedge, distribution, quoted depth and JSON proof. The lower view displays the superhedge of the negated claim. The headline is rounded. The table retains the fractions.

## Use the library

```python
from boundflow.check import load, verify
from boundflow.engine import Engine

stream = load("examples/withdrawal.json")
engine = Engine(stream["config"], tolerance="1/100000")
for event in stream["events"]:
    report = engine.update(event)
    if report["status"] == "solver_failure":
        raise RuntimeError(report["reason"])
    verify(engine.book, report)
    if report["status"] == "theoretical":
        basket = report["contracts"]["Basket"]
        print(report["seq"], [(v["price"], v["gap"]) for v in basket.values()])
    else:
        print(report["seq"], report["status"], report["proof"])
```

Create an engine once per immutable issue. The tolerance controls early reuse and finite witness search. Check the actual gaps separately for a required accuracy. A solver failure carries no bound. [Input rules](docs/data.md) cover sided updates, TTL, lost sequences, contract metadata and local snapshot import.

## Scope and evidence

These are theoretical, fractional positions with deterministic funding and a declared upfront fee. Displayed depth indicates a quoted side. It does not constrain hedge size. Margin, lot sizes, delivery fees and execution are excluded. All public inputs are synthetic. Live venue compatibility and production latency are unverified.

The [reproduction guide](docs/results.md) compares six methods on the same snapshots with exact checks and reports misses from a frozen cache separately. To run the tests, install pytest after the package and run `python -m pytest -q`. The workbench logic test uses `node tests/workbench.mjs replay.html` on the example generated above.

[MIT](LICENSE). Inspired by [Neufeld, Papapantoleon and Xiang](https://arxiv.org/abs/2006.14288) and their [MATLAB reference](https://github.com/qikunxiang/ModelFreePriceBounds). See [attribution](docs/model.md#sources-and-attribution) for implementation and dependency details.
