"""Generate the public example from scratch. No venue data."""

import json
from datetime import datetime, timezone
from pathlib import Path

EXPIRY = int(datetime(2027, 3, 26, 8, tzinfo=timezone.utc).timestamp() * 1000)
START = EXPIRY - 86400000


def option(base, k, side="call"):
    return dict(
        instrument_name=f"{base}_USDC-26MAR27-{k}-{side[0].upper()}",
        kind="option",
        instrument_type="linear",
        base_currency=base,
        quote_currency="USDC",
        settlement_currency="USDC",
        contract_size=1,
        price_index=base.lower() + "_usdc",
        expiration_timestamp=EXPIRY,
        creation_timestamp=START - 86400000,
        option_type=side,
        strike=k,
        is_active=True,
        state="open",
        tick_size="1",
        tick_size_steps=[],
        min_trade_amount="1/100",
        window_ms=1800000,
    )


def config(opts, contracts=None):
    return dict(
        format="boundflow/1",
        source="synthetic",
        expiry_ms=EXPIRY,
        window_ms=1800000,
        indices=["btc_usdc", "eth_usdc"],
        discount="1",
        fee=0,
        ttl_ms=60000,
        contracts=contracts
        or [
            dict(name="Basket", btc="1/10", eth=1, strike=12000, cap=1000),
            dict(name="Spread", btc="1/10", eth=-1, strike=6000, cap=1000),
        ],
        instruments=opts,
    )


def event(seq, updates, ms=None):
    return dict(
        seq=seq, at_ms=START + (seq * 1000 if ms is None else ms), updates=updates
    )


def demo():
    opts = (
        [option("BTC", k) for k in (85000, 90000, 100000)]
        + [option("ETH", k) for k in (2500, 3000, 4000)]
        + [option("ETH", 3000, "put")]
    )
    a, b, c, d, e, f, g = [o["instrument_name"] for o in opts]
    events = [
        event(1, {a: {"ask": [5400, 3]}, d: {"ask": [570, 10]}, g: {"ask": [140, 5]}}),
        event(2, {e: {"ask": [170, 7]}}),
        event(3, {b: {"ask": [1400, 3]}}),
        event(4, {b: {"ask": [1100, 3]}}),
        event(5, {b: {"ask": None}}),
        event(
            6,
            {
                b: {"ask": [1600, 4], "bid": [1300, 2]},
                c: {"ask": [200, 1]},
                f: {"ask": [40, 3]},
            },
        ),
        event(7, {b: {"bid": [1700, 2]}}),
        event(8, {b: {"bid": None}}),
        event(10, {e: {"ask": [180, 6]}}),
        event(11, {b: {"ask": [1200, 3]}, g: {"ask": [140, 5]}}),
    ]
    return dict(config=config(opts), events=events)


if __name__ == "__main__":
    Path(__file__).with_name("withdrawal.json").write_text(
        json.dumps(demo(), indent=2) + "\n"
    )
