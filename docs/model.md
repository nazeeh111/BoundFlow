# What a certificate proves

## Issue terms

For a single expiry let X and Y be nonnegative BTC and ETH delivery indices in USDC per coin. One claim pays

```text
G(X,Y) = min(C, max(0, a X + b Y − K))
```

Here a is positive BTC, b is nonzero ETH, K and C are USDC and C is positive. Negative b gives a spread. Payoff terms, both indices, expiry, averaging window, metadata, funding and fees enter the issue hash. Create a new engine to change any of them. Quote events have no term fields. A map of frozen contracts insulates the book from changes to the input document.

The model has one period. Both borrowing and lending one terminal USDC cost D USDC today, where D is the positive `discount`. The gross funding factor is 1/D for the period. A replay keeps D fixed even as time advances. A BTC or ETH linear option represents one coin. A call pays (index − strike)⁺, a put (strike − index)⁺. No spot or forward constraints, completed marginals, independence, correlation or risk dynamics are imposed.

A level is a premium in USDC per coin today and positive displayed depth in coins. Every long pays ask + fee, every short receives bid − fee. The declared fee is flat USDC per coin paid up front on both sides. The default fixture sets D to 1 and fees to 0. Delivery, margin, funding asymmetry, slippage and liquidation are outside the model. Fractional quantities are continuous. Positive depth indicates availability only. The certificate is theoretical for scalable infinitesimal units. To assess displayed size alone for a hedge, take the minimum of depth divided by absolute leg quantity over its used sides. Lot rounding, simultaneous fills and venue fees can invalidate any execution interpretation.

## Outer interval and inner evidence

For a sign s in {+1, −1}, choose signed terminal cash h and nonnegative quantities q indexed by quoted sides. Let V_i be the intrinsic of a long on an ask or its negative on a bid. Let c_i be ask + fee on an ask or fee − bid on a bid. Missing sides cannot be used. The program minimizes

```text
B_s = D h + Σ q_i c_i
h + Σ q_i V_i(X,Y) ≥ s G(X,Y)     for every X,Y ≥ 0.
```

The published prices are L = −B₋ and U = B₊. The lower record stores a **superhedge of −G**, including its original side costs. Negation of its total cost gives the lower bound. Cash alone gives the conservative interval [0, DC].

For each endpoint a finite probability law P has nonnegative atoms, total mass exactly one and D E_P[V_i] ≤ c_i on every available side. Thus L ≤ D E_P[G] ≤ U by expectation. Each endpoint can use a different law. The two reported gaps are D E_lower[G] − L and U − D E_upper[G]. Neither is the price interval width U − L. A zero gap proves endpoint attainment. A positive gap brackets the remaining optimization error, even when a supremum or infimum is unattained. A feasible law establishes compatibility with the inequalities. It does not prove absence of all forms of weak arbitrage.

## Why a finite check covers infinity

Option strikes and the two axes give a grid. Split its cells at aX+bY = K and aX+bY = K+C. On each resulting polyhedron the slack is affine. The pointed cells have vertices at grid corners or intersections of those two lines with grid edges. No two different payoff boundaries of this one contract intersect. Nonnegative coordinates exclude lineality.

At infinity, puts and the capped target are bounded. Along any nonnegative recession direction (u,v) the hedge slope is u times net BTC calls plus v times net ETH calls. Both coefficients must be nonnegative by testing the two axes. They then cover every direction, including a diagonal along an unbounded spread boundary. Each cell is its vertices' convex hull plus its recession cone. Nonnegative vertex slack and those slopes suffice. There is no artificial upper cutoff for a hedge.

The standalone checker reconstructs the partition from **held** strikes only, including the zero axes. It computes all vertex slacks, slopes, cash, leg costs, law expectations and gaps with Python fractions. It uses no solver imports or producer rows. It ignores no tolerance. It does not use Python assertions for acceptance. Immutable cache keys include all payoff and position inputs to geometry or moment calculations. Cost and version checks run against the current book every time.

## Streaming algorithm

1. Validate the entire arrival, expire old sides and apply a sequence gap reset before installing the updates. Hash the prior digest (initially the issue hash), complete event and sorted live levels with timestamps and versions. A snapshot binds the ordered prefix including redundant withdrawals. A digest is an integrity binding, not an authentication signature. Supply your own trusted stream.
2. For each sign, try up to six recent portfolio and support templates. A prior proof is never relabeled. Missing sides disqualify a template. Reprice remaining legs, bind current versions and check the entire distribution against all live sides, including newly introduced constraints.
3. If the old law misses the target, keep its candidate support points and solve the active moment equalities and normalization for new masses. Cache the exact rational linear transformation by points and ordered options. Reject negative mass, incomplete rank, absent dependencies, failed inequalities or excessive gaps. A binding set is a proposal, even under degeneracy.
4. Fall back to a per-contract and per-sign HiGHS simplex model with fixed columns, changing costs and fixing absent columns to zero. Nearby strikes and caps share the base grid, boundary intersections, option rows and axis evaluations. Reconstruct quantities as rationals and recompute cash from the exact global minimum. HiGHS status and floating-point output alone have no authority.
5. Dual row weights propose probabilities after dividing by D. If a dual uses a recession row, its weight cannot be a probability at infinity. Try auxiliary finite boxes at 10, 1,000 and 100,000 times the largest vertex coordinate (at least one). Only an independently feasible finite distribution supplies a witness. Keep the full-domain hedge. Numerical reconstruction can fail. The CLI tolerance controls reuse and the finite-support search. Always inspect both actual gaps for your target accuracy.
6. Check every report before returning it. A strictly negative-cost portfolio dominating zero proves inconsistency with all admissible laws. This includes genuine fee-adjusted crosses and may include other violations identified via a checked primal ray. The optional hypothetical repair suggests dropping the proof's sides. It is unapplied, may leave other conflicts and makes no minimality claim. An unvalidated solver result, infeasibility status, missing witness or failed reconstruction gives `solver_failure` and no certified interval. This procedure is incomplete for some pathologies at infinity.

A failed record makes a replay exit with status 2. Invalid input exits with status 1. The standalone checker refuses failures, changed snapshots, missing reports, stale versions and malformed claims. Its input is a local JSON document, without adversarial resource limits for large grids or integers.

## Sources and attribution

The approach draws on the one-period model-free duality and separation ideas of Ariel Neufeld, Antonis Papapantoleon and Qikun Xiang, [Model-free bounds for multi-asset options using option-implied information and their exact computation](https://arxiv.org/abs/2006.14288), and the authors’ [MATLAB reference implementation](https://github.com/qikunxiang/ModelFreePriceBounds). This is an independent two-asset implementation. No GPL source, spreadsheets or upstream price data are included. The results here are original synthetic experiments. They do not reproduce the paper's experiments.

[HiGHS](https://github.com/ERGO-Code/HiGHS) supplies numerical LP proposals through the private bindings bundled with [SciPy](https://github.com/scipy/scipy) 1.17.1. That dependency is pinned because the interface may change. NumPy supplies arrays. These dependencies are installed separately. The checker uses the Python standard library.
