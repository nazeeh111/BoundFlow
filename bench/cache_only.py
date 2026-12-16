"""Coverage ceiling for a frozen seed cache without any subsequent LP solve."""

import json
from time import perf_counter_ns

from boundflow.check import Book, verify
from boundflow.engine import Engine, crossed

from .streams import SEEDS, stream


def coverage(seed):
    data = stream(seed)
    engine = Engine(data["config"], "cache", "1/100000")
    book = Book(data["config"])
    hits = []
    misses = []
    conflicts = []
    elapsed = 0
    for i, event in enumerate(data["events"]):
        book.apply(event)
        if i == 0:
            verify(book, engine.update(event))
            continue
        start = perf_counter_ns()
        engine.book.apply(event)
        common = dict(snapshot=book.snapshot, seq=book.seq)
        proof = crossed(engine.book)
        if proof:
            verify(
                book,
                dict(
                    common,
                    status="proved_inconsistent",
                    proof=proof.encode(engine.book),
                ),
            )
            conflicts.append(book.seq)
        else:
            results = {
                name: dict(lower=engine.cached(c, -1), upper=engine.cached(c, 1))
                for name, c in book.contracts.items()
            }
            if all(all(v.values()) for v in results.values()):
                verify(book, dict(common, status="theoretical", contracts=results))
                hits.append(book.seq)
            else:
                misses.append(book.seq)
        elapsed += perf_counter_ns() - start
    return dict(
        seed=seed, hits=hits, misses=misses, crosses=conflicts, attempt_ms=elapsed / 1e6
    )


if __name__ == "__main__":
    print(json.dumps([coverage(s) for s in SEEDS], indent=2))
