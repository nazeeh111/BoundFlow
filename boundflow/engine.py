"""Arrival-ordered updates with independent acceptance of all published results."""

from fractions import Fraction as F

from .check import Book, num, portfolio, verify, witness
from .solver import Failure, Geometry, Hedge, Model, recover

METHODS = ("flow", "cold", "warm", "vertices", "cutting", "cache")


def endpoint(b, sign, hedge, law, e):
    price = sign * hedge.cost(b)
    return dict(
        price=str(price),
        hedge=hedge.encode(b),
        law=[list(map(str, p)) for p in law],
        expectation=str(e),
        gap=str(sign * (price - e)),
    )


def consistent_law(b, c, law):
    try:
        return witness(b, c, law)
    except ValueError:
        return None


def crossed(b):
    for symbol in b.options:
        keys = ((symbol, "ask"), (symbol, "bid"))
        if all(k in b.levels for k in keys) and sum(b.cost(k) for k in keys) < 0:
            return Hedge(F(0), tuple((k, F(1)) for k in keys))


class Engine:
    """Create once per fixed issue. Call update for every arrival, including heartbeats."""

    def __init__(self, config, method="flow", tolerance="0"):
        self.book = b = Book(config)
        self.method = method
        self.tolerance = num(tolerance)
        if method not in METHODS or self.tolerance < 0:
            raise ValueError("bad method/tolerance")
        self.geometry = Geometry(b)
        self.models = {}
        self.history = {}
        self.audit = {}

    def cached(self, c, sign):
        b = self.book
        pool = self.history.get((c, sign), [])
        for i, (hedge, law, basis, old_value) in enumerate(pool):
            if any(k not in b.levels for k, q in hedge.legs):
                continue
            cost = hedge.cost(b)
            # An unchanged measure has a fixed target expectation. Reject
            # noncompetitive candidates before scanning all option moments.
            e = (
                consistent_law(b, c, law)
                if 0 <= cost - sign * old_value <= self.tolerance
                else None
            )
            if e is not None and 0 <= cost - sign * e <= self.tolerance:
                self.audit["reused"] += 1
                return endpoint(b, sign, hedge, law, e)
            if self.method == "flow" and basis:
                shifted = basis.transport(b)
                e = consistent_law(b, c, shifted)
                if e is not None and 0 <= cost - sign * e <= self.tolerance:
                    self.audit["transported"] += 1
                    pool[i] = (hedge, shifted, basis, e)
                    return endpoint(b, sign, hedge, shifted, e)
        return None

    def solve(self, c, sign):
        key = c, sign
        b = self.book
        if self.method in ("flow", "cache"):
            candidate = self.cached(c, sign)
            if candidate:
                return candidate
        if self.method == "vertices":
            g = Geometry(b)
        else:
            g = self.geometry
        model = self.models.get(key)
        if model is None:
            model = Model(g, c, sign, cut=self.method == "cutting")
            if self.method in ("flow", "warm", "cache"):
                self.models[key] = model
        self.audit["solves"] += 1
        hedge, dual = model.run(b)
        if dual is None:
            return hedge
        law, basis = recover(b, hedge, dual)
        e = consistent_law(b, c, law)
        if e is None:
            # No probability mass is ever assigned to a recession direction.
            # A bounded auxiliary solve can supply an honest finite witness.
            for size in (10, 1000, 100000):
                self.audit["boxes"] += 1
                alt, dual = Model(g, c, sign, box=size).run(b)
                attempt, support = recover(b, alt, dual)
                value = consistent_law(b, c, attempt)
                if value is not None and (e is None or sign * (value - e) > 0):
                    law, basis, e = attempt, support, value
                    if hedge.cost(b) - sign * e <= self.tolerance:
                        break
        if e is None:
            raise Failure("no exact finite witness recovered")
        if self.method in ("flow", "cache"):
            pool = self.history.setdefault(key, [])
            pool.insert(0, (hedge, law, basis, e))
            del pool[6:]
        return endpoint(b, sign, hedge, law, e)

    def update(self, event):
        b = self.book
        reset, stale = b.apply(event)
        self.audit = dict(
            reset=reset, invalidated=stale, solves=0, reused=0, transported=0, boxes=0
        )
        result = dict(snapshot=b.snapshot, seq=b.seq)
        try:
            proof = crossed(b)
            if not proof:
                results = {}
                for name, c in b.contracts.items():
                    results[name] = {}
                    for side, sign in (("lower", -1), ("upper", 1)):
                        item = self.solve(c, sign)
                        if isinstance(item, Hedge):
                            proof = item
                            break
                        results[name][side] = item
                    if proof:
                        break
            if proof:
                report = dict(
                    result, status="proved_inconsistent", proof=proof.encode(b)
                )
            else:
                report = dict(result, status="theoretical", contracts=results)
            verify(b, report)
            return report
        except (Failure, ArithmeticError, ValueError, RuntimeError) as err:
            self.models.clear()
            self.history.clear()
            return dict(result, status="solver_failure", reason=str(err))


def replay(stream, method="flow", tolerance="0"):
    engine = Engine(stream["config"], method, tolerance)
    for event in stream["events"]:
        yield engine.update(event)


def hypothetical_repair(book, proof):
    """Suggest removing the used sides after checking a strict negative-cost proof."""
    c = next(iter(book.contracts.values()))
    if portfolio(book, c, 0, proof) >= 0:
        raise ValueError("expected a contradiction")
    edits = {}
    for leg in proof["legs"]:
        edits.setdefault(leg["symbol"], {})[leg["side"]] = None
    return {
        "status": "hypothetical_repair",
        "updates": edits,
        "for_snapshot": book.snapshot,
    }
