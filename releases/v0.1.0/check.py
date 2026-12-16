"""Standalone exact verifier. No solver, numerical tolerances or producer geometry."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from fractions import Fraction as F
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType


def require(ok, why):
    if not ok:
        raise ValueError(why)


def objects(pairs):
    require(len(pairs) == len(dict(pairs)), "duplicate JSON key")
    return dict(pairs)


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=objects)


def digest(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def fields(obj, names):
    require(
        type(obj) is dict and set(obj) == set(names.split()), f"expected fields {names}"
    )


def num(value):
    if type(value) is int:
        return F(value)
    require(
        type(value) is str
        and len(value) <= 256
        and re.fullmatch(r"-?\d+(?:/\d+|\.\d+)?", value),
        "use exact decimal or fraction strings",
    )
    return F(value)


def integer(v):
    require(type(v) is int and v >= 0, "expected unsigned integer")
    return v


@dataclass(frozen=True)
class Contract:
    name: str
    a: F
    b: F
    strike: F
    cap: F


@dataclass(frozen=True)
class Option:
    symbol: str
    axis: int
    strike: F
    call: bool
    tick: F
    steps: tuple
    minimum: F
    created: int


@dataclass(frozen=True)
class Level:
    price: F
    depth: F
    version: int
    timestamp: int


def metadata(raw, expiry):
    fields(
        raw,
        "instrument_name kind instrument_type base_currency quote_currency settlement_currency contract_size price_index expiration_timestamp creation_timestamp option_type strike is_active state tick_size tick_size_steps min_trade_amount window_ms",
    )
    base = raw["base_currency"]
    require(
        base in ("BTC", "ETH")
        and raw["kind"] == "option"
        and raw["instrument_type"] == "linear",
        "expected linear BTC/ETH option",
    )
    require(
        raw["quote_currency"] == raw["settlement_currency"] == "USDC"
        and num(raw["contract_size"]) == 1,
        "currency or multiplier mismatch",
    )
    require(raw["price_index"] == base.lower() + "_usdc", "index mismatch")
    require(
        integer(raw["expiration_timestamp"]) == expiry
        and integer(raw["window_ms"]) == 1800000,
        "expiry/window mismatch",
    )
    require(raw["state"] == "open" and raw["is_active"] is True, "instrument not open")
    dt = datetime.fromtimestamp(expiry // 1000, timezone.utc)
    month = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()[dt.month - 1]
    kind = raw["option_type"]
    k = num(raw["strike"])
    require(
        kind in ("call", "put") and k > 0 and k.denominator == 1,
        "unsupported strike/type",
    )
    symbol = raw["instrument_name"]
    label = f"{dt.day}{month}{dt.year % 100:02}"
    require(
        symbol
        in {f"{base}_USDC-{x}-{k}-{kind[0].upper()}" for x in (label, label.zfill(7))},
        "instrument name mismatch",
    )
    tick, minimum = num(raw["tick_size"]), num(raw["min_trade_amount"])
    created = integer(raw["creation_timestamp"])
    require(created < expiry and tick > 0 and minimum > 0, "bad instrument terms")
    steps = []
    for item in raw["tick_size_steps"]:
        fields(item, "above_price tick_size")
        t, p = num(item["above_price"]), num(item["tick_size"])
        require(t >= 0 and p > 0 and (not steps or t > steps[-1][0]), "bad tick steps")
        steps.append((t, p))
    return Option(
        symbol,
        int(base == "ETH"),
        k,
        kind == "call",
        tick,
        tuple(steps),
        minimum,
        created,
    )


class Book:
    """One immutable issue universe. Each update is validated before publication."""

    def __init__(self, config):
        fields(
            config,
            "format source expiry_ms window_ms indices discount fee ttl_ms contracts instruments",
        )
        require(
            config["format"] == "boundflow/1"
            and config["source"] in ("synthetic", "local"),
            "unknown source/schema",
        )
        self.expiry = integer(config["expiry_ms"])
        require(
            self.expiry % 86400000 == 28800000
            and integer(config["window_ms"]) == 1800000,
            "expected TWAP ending 08:00 UTC",
        )
        require(
            config["indices"] == ["btc_usdc", "eth_usdc"], "wrong settlement indices"
        )
        self.df, self.fee, self.ttl = (
            num(config["discount"]),
            num(config["fee"]),
            integer(config["ttl_ms"]),
        )
        require(
            self.df > 0 and self.fee >= 0 and self.ttl > 0,
            "invalid funding, fee or TTL",
        )
        contracts = {}
        for item in config["contracts"]:
            fields(item, "name btc eth strike cap")
            name = item["name"]
            require(
                isinstance(name, str)
                and re.fullmatch("[A-Za-z0-9_-]{1,64}", name)
                and name not in contracts,
                "invalid or duplicate contract",
            )
            c = Contract(name, *(num(item[k]) for k in ("btc", "eth", "strike", "cap")))
            require(c.a > 0 and c.b != 0 and c.cap > 0, "invalid weights/cap")
            contracts[name] = c
        require(contracts, "no contracts")
        self.contracts = MappingProxyType(contracts)
        opts = {}
        for item in config["instruments"]:
            o = metadata(item, self.expiry)
            require(o.symbol not in opts, "duplicate instrument")
            opts[o.symbol] = o
        self.options = MappingProxyType(opts)
        self.issue = digest(config)
        self.seq = self.now = 0
        self.levels = MappingProxyType({})
        self.snapshot = None

    def apply(self, event):
        fields(event, "seq at_ms updates")
        seq, at = integer(event["seq"]), integer(event["at_ms"])
        require(
            seq > self.seq and self.now <= at < self.expiry, "out of order or expired"
        )
        reset = seq != self.seq + 1
        current = (
            {}
            if reset
            else {k: v for k, v in self.levels.items() if at - v.timestamp < self.ttl}
        )
        require(type(event["updates"]) is dict, "expected updates")
        for symbol, sides in event["updates"].items():
            require(symbol in self.options, "unknown instrument")
            o = self.options[symbol]
            require(o.created <= at, "not listed yet")
            if sides is None:
                sides = {"bid": None, "ask": None}
            require(
                type(sides) is dict and sides and sides.keys() <= {"bid", "ask"},
                "bad side",
            )
            for side, pair in sides.items():
                key = (symbol, side)
                if pair is None:
                    current.pop(key, None)
                    continue
                require(
                    type(pair) is list and len(pair) == 2, "expected price and size"
                )
                price, size = map(num, pair)
                tick = o.tick
                for boundary, step in o.steps:
                    if price > boundary:
                        tick = step
                require(
                    price >= 0 and price % tick == 0 and size > 0,
                    "off tick or invalid depth",
                )
                current[key] = Level(price, size, seq, at)
        stale = sorted(k for k, v in self.levels.items() if current.get(k) != v)
        self.snapshot = digest(
            [
                self.snapshot or self.issue,
                event,
                [
                    [*k, str(v.price), str(v.depth), v.version, v.timestamp]
                    for k, v in sorted(current.items())
                ],
            ]
        )
        self.seq, self.now, self.levels = seq, at, MappingProxyType(current)
        return reset, stale

    def cost(self, key):
        return self.fee + (1 if key[1] == "ask" else -1) * self.levels[key].price


def target(c, x, y):
    return min(c.cap, max(0, c.a * x + c.b * y - c.strike))


def vanilla(o, x, y):
    z = (x, y)[o.axis] - o.strike
    return max(0, z if o.call else -z)


@lru_cache(2048)
def floor_slack(c, sign, legs):
    # Only held strikes matter. Minimize at corners and at the two payoff
    # break lines crossing each vertical/horizontal edge, including axes.
    axes = [{F(0)}, {F(0)}]
    slopes = [F(0), F(0)]
    for opt, qty in legs:
        axes[opt.axis].add(opt.strike)
        if opt.call:
            slopes[opt.axis] += qty
    require(min(slopes) >= 0, "negative recession slope")
    xs, ys = axes
    corners = {(x, y) for x in xs for y in ys}
    for z in (c.strike, c.strike + c.cap):
        corners.update((x, (z - c.a * x) / c.b) for x in xs)
        corners.update(((z - c.b * y) / c.a, y) for y in ys)
    return min(
        sum(q * vanilla(o, x, y) for o, q in legs) - sign * target(c, x, y)
        for x, y in corners
        if x >= 0 and y >= 0
    )


@lru_cache(32768)
def moment(o, atoms):
    return sum(p * vanilla(o, x, y) for x, y, p in atoms)


def witness(book, c, atoms):
    require(
        atoms and all(min(a) >= 0 for a in atoms) and sum(a[2] for a in atoms) == 1,
        "invalid probability law",
    )
    for key in book.levels:
        e = book.df * moment(book.options[key[0]], atoms)
        require(
            (e if key[1] == "ask" else -e) <= book.cost(key),
            "witness violates " + str(key),
        )
    return book.df * sum(p * target(c, x, y) for x, y, p in atoms)


def portfolio(book, c, sign, obj):
    fields(obj, "cash legs")
    cash = num(obj["cash"])
    value = book.df * cash
    seen = set()
    positions = []
    for leg in obj["legs"]:
        fields(leg, "symbol side version quantity")
        key = leg["symbol"], leg["side"]
        q = num(leg["quantity"])
        require(
            q > 0
            and key in book.levels
            and key not in seen
            and integer(leg["version"]) == book.levels[key].version,
            "unavailable, duplicate or stale leg",
        )
        seen.add(key)
        value += q * book.cost(key)
        positions.append((book.options[key[0]], q if key[1] == "ask" else -q))
    require(
        cash + floor_slack(c, sign, tuple(positions)) >= 0, "hedge fails at a vertex"
    )
    return value


def verify(book, report):
    require(
        book.snapshot
        and report["snapshot"] == book.snapshot
        and integer(report["seq"]) == book.seq,
        "wrong snapshot",
    )
    status = report["status"]
    if status == "proved_inconsistent":
        fields(report, "snapshot seq status proof")
        require(
            portfolio(book, next(iter(book.contracts.values())), 0, report["proof"])
            < 0,
            "no strict negative cost",
        )
        return
    fields(report, "snapshot seq status contracts")
    require(
        status == "theoretical" and report["contracts"].keys() == book.contracts.keys(),
        "missing or unsupported result",
    )
    for name, c in book.contracts.items():
        result = report["contracts"][name]
        fields(result, "lower upper")
        for side, sign in [("lower", -1), ("upper", 1)]:
            obj = result[side]
            fields(obj, "price hedge law expectation gap")
            price = sign * portfolio(book, c, sign, obj["hedge"])
            require(num(obj["price"]) == price, "incorrect endpoint cost")
            require(
                all(type(a) is list and len(a) == 3 for a in obj["law"]), "bad atom"
            )
            law = tuple(tuple(map(num, a)) for a in obj["law"])
            expectation = witness(book, c, law)
            require(
                num(obj["expectation"]) == expectation
                and num(obj["gap"]) == sign * (price - expectation) >= 0,
                "wrong witness gap",
            )


def check_stream(stream, records):
    fields(stream, "config events")
    book = Book(stream["config"])
    require(
        stream["events"] and len(records) == len(stream["events"]),
        "expected a proof for every arrival",
    )
    for event, report in zip(stream["events"], records):
        book.apply(event)
        verify(book, report)
    return book


def main():
    parser = argparse.ArgumentParser(
        description="Check every BoundFlow proof against an independently supplied stream."
    )
    parser.add_argument("stream")
    parser.add_argument("proofs")
    args = parser.parse_args()
    try:
        b = check_stream(load(args.stream), load(args.proofs))
        print(f"Verified through arrival {b.seq} · snapshot {b.snapshot}")
    except (
        ArithmeticError,
        ValueError,
        KeyError,
        AttributeError,
        TypeError,
        OSError,
    ) as exc:
        parser.exit(1, f"REJECTED: {exc}\n")


if __name__ == "__main__":
    main()
