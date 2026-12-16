from copy import deepcopy

import pytest

from boundflow.check import Book, check_stream, load, portfolio, verify
from boundflow.engine import METHODS, Engine, hypothetical_repair, replay
from examples.generate import EXPIRY, START, config, demo, event, option


@pytest.mark.parametrize("method", METHODS)
def test_withdrawal(method):
    d = demo()
    reports = list(replay(d, method))
    check_stream(d, reports)

    def upper(i):
        return reports[i - 1]["contracts"]["Basket"]["upper"]

    assert upper(4)["price"] == "280" and upper(5)["price"] == "1420/3"
    assert upper(5)["hedge"] == upper(2)["hedge"]
    assert reports[6]["status"] == "proved_inconsistent"
    assert reports[-2]["contracts"]["Basket"]["upper"]["price"] == "1000"
    assert all(
        e["gap"] == "0"
        for r in reports
        for c in r.get("contracts", {}).values()
        for e in c.values()
    )
    b = Book(d["config"])
    for ev in d["events"][:5]:
        b.apply(ev)
    with pytest.raises(ValueError, match="stale"):
        portfolio(b, b.contracts["Basket"], 1, upper(4)["hedge"])


def test_prefix():
    d = demo()
    old = list(replay(d))
    key = next(iter(d["events"][2]["updates"]))
    d["events"][2]["updates"][key]["ask"][0] = 1399
    new = list(replay(d))
    assert all(r["snapshot"] != s["snapshot"] for r, s in zip(new[2:], old[2:]))
    with pytest.raises(ValueError, match="snapshot"):
        check_stream(d, new[:3] + old[3:])
    d = demo()
    d["events"][4]["updates"][key] = None
    with pytest.raises(ValueError, match="snapshot"):
        check_stream(d, old)


def test_exact_lower():
    # X forced to 100000 and Y to 3000 via zero asks for calls and puts.
    options = [
        option(base, k, kind)
        for base, k in [("BTC", 100000), ("ETH", 3000)]
        for kind in ["call", "put"]
    ]
    cfg = config(options)
    cfg["discount"] = "19/20"
    b = Engine(cfg)
    report = b.update(
        event(1, {o["instrument_name"]: {"ask": [0, "3/200"]} for o in options})
    )
    verify(b.book, report)
    for c in report["contracts"].values():
        assert c["lower"]["price"] == c["upper"]["price"] == "950"
        assert c["lower"]["hedge"]["cash"].startswith("-")


def test_cash_and_fees():
    d = demo()
    d["config"].update(discount="9/10", fee="1")
    engine = Engine(d["config"])
    a = engine.update(event(1, {}))
    assert a["contracts"]["Basket"]["upper"]["price"] == "900"
    key = next(iter(engine.book.options))
    b = engine.update(event(2, {key: {"bid": [101, 2], "ask": [100, 1]}}))
    assert b["status"] == "theoretical"
    c = engine.update(event(3, {key: {"bid": [103, 2]}}))
    assert c["status"] == "proved_inconsistent"
    repair = hypothetical_repair(engine.book, c["proof"])
    assert (
        repair["status"] == "hypothetical_repair" and (key, "bid") in engine.book.levels
    )


def test_nonlocal_inconsistency():
    cfg = config([option("BTC", 100), option("BTC", 200)])
    engine = Engine(cfg)
    i, j = engine.book.options
    r = engine.update(event(1, {i: {"ask": [20, 1]}, j: {"bid": [21, 1]}}))
    assert r["status"] == "proved_inconsistent"
    verify(engine.book, r)


@pytest.mark.parametrize(
    "field,value",
    [
        ("price_index", "btc_usd"),
        ("window_ms", 900000),
        ("expiration_timestamp", EXPIRY - 1),
        ("contract_size", 10),
        ("quote_currency", "USD"),
        ("settlement_currency", "BTC"),
        ("instrument_type", "inverse"),
        ("strike", 2),
        ("state", "halted"),
        ("is_active", False),
    ],
)
def test_reject(field, value):
    d = demo()
    d["config"]["instruments"][0][field] = value
    with pytest.raises(ValueError):
        Book(d["config"])


def test_mutation_atomicity_ttl():
    d = demo()
    cfg = d["config"]
    b = Book(cfg)
    cfg["contracts"][0]["cap"] = 1
    assert b.contracts["Basket"].cap == 1000
    with pytest.raises(AttributeError):
        b.contracts["Basket"].cap = 2
    key = next(iter(b.options))
    b.apply(event(1, {key: {"bid": [10, 1]}}))
    before = b.snapshot
    for ev in (
        event(1, {}),
        event(2, {key: {"ask": ["1/3", 1]}}),
        event(2, {key: {"ask": [20, 0]}}),
        event(2, {}, 0),
        event(3, {}, EXPIRY - START),
    ):
        with pytest.raises(ValueError):
            b.apply(ev)
    assert before == b.snapshot
    b.apply(event(2, {}, 61000))
    assert not b.levels


def test_checker_forgery():
    d = demo()
    b = Book(d["config"])
    for ev in d["events"][:4]:
        b.apply(ev)
    report = list(replay(d))[3]
    for field, value in [
        ("law", [["0", "0", "1"]]),
        ("gap", "1/999999999999999999"),
        ("price", "279"),
    ]:
        r = deepcopy(report)
        r["contracts"]["Basket"]["upper"][field] = value
        with pytest.raises(ValueError):
            verify(b, r)
    fake = deepcopy(report["contracts"]["Basket"]["upper"]["hedge"])
    fake["cash"] = "-1/100000000000000000"
    with pytest.raises(ValueError, match="vertex"):
        portfolio(b, b.contracts["Basket"], 1, fake)
    key = next(iter(b.options))
    b.apply(event(5, {key: {"bid": [5, 1]}}))
    with pytest.raises(ValueError, match="slope"):
        portfolio(
            b,
            b.contracts["Basket"],
            1,
            dict(
                cash=10**20,
                legs=[
                    dict(
                        symbol=key,
                        side="bid",
                        version=5,
                        quantity="1/100000000000000000",
                    )
                ],
            ),
        )


def test_failure(monkeypatch):
    from boundflow.solver import Failure, Model

    def fail(*args):
        raise Failure("forced")

    monkeypatch.setattr(Model, "run", fail)
    d = demo()
    e = Engine(d["config"])
    r = e.update(d["events"][0])
    assert r["status"] == "solver_failure"
    with pytest.raises(ValueError):
        verify(e.book, r)


def test_shipped():
    check_stream(load("examples/withdrawal.json"), load("examples/proofs.json"))


def test_finite_box_and_positive_gap():
    # The tiny bid on the higher strike needs a finite tail witness.
    from bench.streams import SEEDS, stream

    d = stream(SEEDS[0])
    e = Engine(d["config"], tolerance="1/100000")
    for ev in d["events"][:5]:
        r = e.update(ev)
        verify(e.book, r)
    assert e.audit["boxes"] > 0
    from fractions import Fraction

    gaps = [Fraction(x["gap"]) for c in r["contracts"].values() for x in c.values()]
    assert 0 < max(gaps) <= Fraction(1, 100000)


def test_tick_and_fee_units():
    d = demo()
    d["config"]["fee"] = "5/2"
    d["config"]["instruments"][0]["tick_size_steps"] = [
        {"above_price": 3000, "tick_size": 20}
    ]
    engine = Engine(d["config"])
    sym = next(iter(engine.book.options))
    with pytest.raises(ValueError):
        engine.update(event(1, {sym: {"ask": [3005, 1]}}))
    for ev in d["events"][:4]:
        report = engine.update(ev)
    verify(engine.book, report)
    assert report["contracts"]["Basket"]["upper"]["price"] == "1131/4"


def test_laws_reprice():
    d = demo()
    engine = Engine(d["config"])
    results = []
    for ev in d["events"][:4]:
        results.append(engine.update(ev))
    assert engine.audit["transported"] > 0
    a, b = [r["contracts"]["Basket"]["upper"] for r in results[-2:]]
    assert (
        a["law"] != b["law"]
        and a["hedge"]["legs"][0]["version"] != b["hedge"]["legs"][0]["version"]
    )
