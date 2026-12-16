# BoundFlow

BoundFlow replays incomplete BTC and ETH linear USDC option quotes and certifies model-independent price intervals for fixed capped baskets and spreads. Every arrival carries exact static hedge and probability evidence or an explicit status. Offline research only. No orders.

## Try the withdrawal

From this checkout with Python 3.12, check the included proofs with the standard library alone.

```sh
python -I -S boundflow/check.py examples/withdrawal.json examples/proofs.json
```

To recompute and explore, install in a virtual environment.

```sh
python -m pip install .
boundflow replay examples/withdrawal.json -o updated.json --workbench replay.html
boundflow check examples/withdrawal.json updated.json
```

Open `replay.html`. At arrival 5 the ask on the 90,000 BTC call disappears. The theoretical upper hedge changes from 1/10 of that call plus one 3,000 ETH call (280 USDC) to 1/15 of the 85,000 BTC call plus 2/3 of the 3,000 ETH call (1,420/3 USDC). Both endpoint gaps are zero. All example quotes are synthetic.

The checker verifies exact rational values and the full nonnegative quadrant including recession directions. An interval assumes frictionless deterministic cash funding, positive top-of-book depth, continuous quantities and the declared per-coin upfront fee. Depth is diagnostic. Margin, lot constraints and delivery fees are excluded.

Inspired by [Neufeld, Papapantoleon and Xiang](https://arxiv.org/abs/2006.14288) and their [MATLAB reference](https://github.com/qikunxiang/ModelFreePriceBounds). This independent implementation uses SciPy's bundled HiGHS solver. MIT licensed.
