"""LP proposals, shared separation and rational recovery. Nothing here is trusted by check.py."""

from dataclasses import dataclass
from fractions import Fraction as F
from functools import lru_cache
from itertools import product

import numpy as np
from scipy.optimize._highspy._core import HighsModelStatus, HighsStatus, _Highs

INF = float("inf")
RAYS = (0, 1)


class Failure(Exception):
    pass


def approx(x):
    return F(float(x)).limit_denominator(10**7)


def payoff(c, p):
    return min(c.cap, max(0, c.a * p[0] + c.b * p[1] - c.strike))


def column(o, p):
    if p in RAYS:
        return int(o.call and p == o.axis)
    return max(0, (p[o.axis] - o.strike) * (1 if o.call else -1))


class Geometry:
    def __init__(self, book):
        self.options = book.options
        self.keys = tuple(product(book.options, ("ask", "bid")))
        self.axes = tuple(
            sorted({F(0)} | {o.strike for o in book.options.values() if o.axis == i})
            for i in RAYS
        )
        self.grid = tuple(product(*self.axes))
        self.lines = {}
        self.rows = {}
        self.surfaces = {}
        self.separate = lru_cache(512)(self._separate)
        self.component = lru_cache(16384)(self._component)

    def line(self, a, b, z):
        if (a, b, z) not in self.lines:
            xs, ys = self.axes
            points = {(x, (z - a * x) / b) for x in xs} | {
                ((z - b * y) / a, y) for y in ys
            }
            self.lines[a, b, z] = {p for p in points if min(p) >= 0}
        return self.lines[a, b, z]

    def points(self, c):
        # Same weights, adjacent strikes/caps can share an entire boundary.
        if c not in self.surfaces:
            cuts = self.line(c.a, c.b, c.strike) | self.line(c.a, c.b, c.strike + c.cap)
            self.surfaces[c] = self.grid + tuple(sorted(cuts.difference(self.grid)))
        return self.surfaces[c]

    def row(self, p):
        if p not in self.rows:
            r = [0 if p in RAYS else 1]
            for o in self.options.values():
                v = float(column(o, p))
                r.extend((v, -v))
            self.rows[p] = r
        return self.rows[p]

    def _separate(self, c, sign, legs):
        return self.minimum(c, sign, legs, self.points(c))

    def _component(self, legs, x):
        return sum(q * column(self.options[s], (x, x)) for s, q in legs)

    def minimum(self, c, sign, legs, points):
        # Cache exact axis values independently across strikes, caps and sides.
        rows = [[], []]
        for (symbol, side), q in legs:
            rows[self.options[symbol].axis].append((symbol, q if side == "ask" else -q))
        left, right = map(tuple, rows)
        return min(
            (
                self.component(left, x)
                + self.component(right, y)
                - sign * payoff(c, (x, y)),
                (x, y),
            )
            for x, y in points
        )


@dataclass(frozen=True)
class Hedge:
    cash: F
    legs: tuple

    def cost(self, book):
        return self.cash * book.df + sum(q * book.cost(k) for k, q in self.legs)

    def encode(self, book):
        return {
            "cash": str(self.cash),
            "legs": [
                dict(
                    symbol=k[0],
                    side=k[1],
                    version=book.levels[k].version,
                    quantity=str(q),
                )
                for k, q in self.legs
            ],
        }


def checked(code):
    if code == HighsStatus.kError:
        raise Failure("HiGHS API error")


class Model:
    """One sign of one payoff. Fixed columns keep the simplex basis usable."""

    def __init__(self, g, c, sign, cut=False, box=False):
        self.g, self.c, self.sign, self.cut = g, c, sign, cut
        self.all = g.points(c)
        self.h = h = _Highs()
        for name, value in [
            ("output_flag", False),
            ("threads", 1),
            ("solver", "simplex"),
            ("presolve", "off"),
        ]:
            checked(h.setOptionValue(name, value))
        self.idx = np.arange(len(g.keys) + 1, dtype=np.int32)
        self.lb = np.zeros(len(self.idx))
        self.lb[0] = -INF
        checked(
            h.addCols(
                len(self.idx),
                np.zeros(len(self.idx)),
                self.lb,
                np.full(len(self.idx), INF),
                0,
                [],
                [],
                [],
            )
        )
        self.active = []
        if box:
            m = max(1, max(max(p) for p in self.all)) * box
            extra = [(m, y) for y in g.axes[1]] + [(x, m) for x in g.axes[0]] + [(m, m)]
            for z in (c.strike, c.strike + c.cap):
                extra.extend([(m, (z - c.a * m) / c.b), ((z - c.b * m) / c.a, m)])
            self.add(list(self.all) + [p for p in extra if 0 <= min(p) <= max(p) <= m])
        else:
            self.add(
                list(RAYS)
                + ([p for p in self.all if min(p) == 0] if cut else list(self.all))
            )

    def add(self, ps):
        if not ps:
            return
        self.active.extend(ps)
        a = np.asarray([self.g.row(p) for p in ps])
        i, j = np.nonzero(a)
        rhs = [0 if p in RAYS else float(self.sign * payoff(self.c, p)) for p in ps]
        checked(
            self.h.addRows(
                len(ps),
                rhs,
                np.full(len(ps), INF),
                len(i),
                np.searchsorted(i, np.arange(len(ps))),
                j.astype(np.int32),
                a[i, j],
            )
        )

    def run(self, b):
        keys = self.g.keys
        h = self.h
        cost = [float(b.df)] + [float(b.cost(k)) if k in b.levels else 0 for k in keys]
        ub = [INF] + [INF if k in b.levels else 0 for k in keys]
        checked(h.changeColsCost(len(cost), self.idx, cost))
        checked(h.changeColsBounds(len(cost), self.idx, self.lb, ub))
        while True:
            checked(h.run())
            status = h.getModelStatus()
            if status == HighsModelStatus.kUnbounded:
                if self.cut:
                    rest = sorted(set(self.all).difference(self.active))
                    if rest:
                        self.add(rest)
                        continue
                _, ok, ray = h.getPrimalRay()
                if ok:
                    return self.hedge(ray, 0), None
            if status != HighsModelStatus.kOptimal:
                raise Failure(h.modelStatusToString(status))
            solution = h.getSolution()
            proposal = self.hedge(solution.col_value, self.sign)
            if self.cut:
                # An exact violating vertex is added until globally separated.
                reduced = self.g.minimum(
                    self.c,
                    self.sign,
                    proposal.legs,
                    [p for p in self.active if p not in RAYS],
                )[0]
                if reduced > -proposal.cash:
                    _, point = self.g.separate(self.c, self.sign, proposal.legs)
                    if point not in self.active:
                        self.add([point])
                        continue
            dual = [
                (p, v / float(b.df))
                for p, v in zip(self.active, solution.row_dual)
                if v > 1e-12
            ]
            return proposal, dual

    def hedge(self, primal, sign):
        legs = tuple(
            (k, approx(q))
            for k, q in zip(self.g.keys, primal[1:])
            if q > 1e-10 and approx(q) > 0
        )
        cash = -self.g.separate(self.c, sign, legs)[0]
        return Hedge(cash, legs)


@lru_cache(512)
def inverse_rows(points, options):
    """Precompute the linear map from normalized tight prices to masses.

    In degenerate cases select independent rows. Final feasibility always
    uses the complete book, even for rows excluded by pivoting.
    """
    n = len(points)
    m = len(options) + 1
    rows = [[F(1)] * n] + [[F(column(o, p)) for p in points] for o in options]
    for i, row in enumerate(rows):
        row.extend(F(i == j) for j in range(m))
    for j in range(n):
        i = next((k for k in range(j, m) if rows[k][j]), None)
        if i is None:
            return None
        rows[i], rows[j] = rows[j], rows[i]
        pivot = rows[j][j]
        rows[j] = [x / pivot for x in rows[j]]
        for k, r in enumerate(rows):
            if k != j and r[j]:
                rows[k] = [x - r[j] * y for x, y in zip(r, rows[j])]
    return tuple(tuple((i, x) for i, x in enumerate(row[n:]) if x) for row in rows[:n])


@dataclass(frozen=True)
class Support:
    points: tuple
    binding: tuple

    def transport(self, b):
        if any(k not in b.levels for k in self.binding):
            return ()
        transform = inverse_rows(
            self.points, tuple(b.options[k[0]] for k in self.binding)
        )
        if not transform:
            return ()
        rhs = [F(1)] + [
            b.cost(k) * (1 if k[1] == "ask" else -1) / b.df for k in self.binding
        ]
        atoms = []
        for point, row in zip(self.points, transform):
            mass = sum(v * rhs[i] for i, v in row)
            if mass < 0:
                return ()
            if mass:
                atoms.append((*point, mass))
        return tuple(atoms)


def recover(b, hedge, dual):
    if not dual or any(p in RAYS for p, _ in dual):
        return (), None
    points = tuple(p for p, _ in dual)
    binding = [k for k, q in hedge.legs]
    if len(binding) + 1 < len(points):
        residuals = []
        for k in b.levels:
            v = sum(float(column(b.options[k[0]], p)) * q for p, q in dual)
            if k not in binding:
                residuals.append(
                    (abs(v - float(b.cost(k) / b.df) * (1 if k[1] == "ask" else -1)), k)
                )
        binding.extend(k for delta, k in sorted(residuals) if delta < 1e-3)
    basis = Support(points, tuple(binding))
    exact = basis.transport(b)
    return exact or tuple((*p, approx(q)) for p, q in dual), basis
