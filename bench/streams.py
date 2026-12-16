"""Deterministic additional streams. No venue data or dependency on the engine."""

from copy import deepcopy
from random import Random

from examples.generate import config, event, option

SEEDS = (271828, 161803)


def stream(seed):
    rng = Random(seed)
    opts = (
        [option("BTC", k) for k in [80000, 85000, 90000, 95000, 100000]]
        + [option("ETH", k) for k in [2000, 2500, 3000, 3500, 4000]]
        + [option("ETH", 3000, "put")]
    )
    cfg = config(opts)
    cfg["contracts"] += [
        dict(name="Narrow", btc="1/10", eth=1, strike=12000, cap=500),
        dict(name="Wing", btc="1/10", eth=1, strike=12500, cap=500),
    ]
    names = [o["instrument_name"] for o in opts]
    asks = [10300, 5290, 1400, 650, 230, 1080, 590, 170, 80, 30, 140]
    initial = {n: dict(ask=[p, rng.randrange(1, 8)]) for n, p in zip(names, asks)}
    events = []
    seq = 0
    for i in range(48):
        seq += 2 if i == 30 else 1
        k = rng.choice([2, 7, 10, 3, 8, 2, 7])
        updates = {
            names[k]: dict(
                ask=[
                    asks[k] + rng.randint(-asks[k] // 5, asks[k] // 5),
                    rng.randrange(1, 5),
                ]
            )
        }
        if i in (0, 31):
            updates = deepcopy(initial)
        if i in (8, 24, 39):
            updates = {names[2]: None}
        if i in (10, 25, 40):
            updates = {names[2]: dict(ask=[rng.randrange(1250, 1550), 3])}
        if i in (14, 36):
            updates = {names[7]: dict(bid=[260, 1], ask=[200, 1])}
        if i in (15, 37):
            updates = {names[7]: dict(bid=None, ask=[180, 3])}
        if i in (18, 41):
            updates = {names[7]: {"ask": None}}
        if i in (19, 42):
            updates = {names[7]: {"ask": [170, 1]}}
        if i == 30:
            updates = {names[1]: {"ask": [5300, 1]}}
        if i in (4, 21, 33):
            updates[names[4]] = {"bid": [5, 1]}
        if i in (6, 22, 34):
            updates[names[4]] = {"bid": None}
        events.append(event(seq, updates, ms=5 * i))
    return dict(config=cfg, events=events)
