"""Run from the repository root with python -m bench.run."""

import csv
import json
import math
import platform
import resource
import runpy
import statistics
import subprocess
import sys
from pathlib import Path
from time import perf_counter_ns

import numpy
import scipy

from boundflow.check import digest, num
from boundflow.engine import METHODS, Engine
from boundflow.solver import _Highs

from .streams import SEEDS, stream


def worker(method):
    checker = runpy.run_path("boundflow/check.py")
    rows = []
    for seed in SEEDS:
        data = stream(seed)
        prior = []
        for i, event in enumerate(data["events"]):
            start = perf_counter_ns()
            if i == 0:
                engine = Engine(data["config"], method=method, tolerance="1/100000")
                independent = checker["Book"](data["config"])
            report = engine.update(event)
            encoded = json.dumps(report, sort_keys=True, separators=(",", ":"))
            # Charge every method for a second, independent input replay and check.
            before = perf_counter_ns()
            independent.apply(event)
            checker["verify"](independent, json.loads(encoded))
            end = perf_counter_ns()
            widths = []
            prices = []
            for name, entry in report.get("contracts", {}).items():
                for side in ["lower", "upper"]:
                    if num(entry[side]["gap"]) > num("1/100000"):
                        raise RuntimeError(
                            f"{method} {seed} {i} missed gap target: {entry}"
                        )
                    prices.append(entry[side]["price"])
                widths.append(
                    (num(entry["upper"]["price"]) - num(entry["lower"]["price"]))
                    / (independent.contracts[name].cap * independent.df)
                )
            service = (end - start) / 1e6
            arrival = event["at_ms"] - data["events"][0]["at_ms"]
            unfinished = [f for f in prior if f > arrival]
            finish = max(arrival, prior[-1] if prior else 0) + service
            prior.append(finish)
            rows.append(
                dict(
                    method=method,
                    seed=seed,
                    seq=event["seq"],
                    snapshot=independent.snapshot,
                    status=report["status"],
                    max_gap=max(
                        (
                            float(num(e["gap"]))
                            for c in report.get("contracts", {}).values()
                            for e in c.values()
                        ),
                        default=0,
                    ),
                    endpoints="|".join(prices),
                    ms=service,
                    checker_ms=(end - before) / 1e6,
                    lag_ms=finish - arrival,
                    backlog=len(unfinished),
                    tightening=float(1 - sum(widths) / len(widths)) if widths else "",
                    **{
                        k: engine.audit[k]
                        for k in ("solves", "transported", "reused", "boxes")
                    },
                )
            )
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (
        1048576 if sys.platform == "darwin" else 1024
    )
    print(json.dumps([rows, peak]))


def quantile(data, q):
    return sorted(data)[math.ceil(len(data) * q) - 1]


def summary(rows, peak):
    durations = [r["ms"] for r in rows]
    return dict(
        arrivals=len(rows),
        complete_without_solve=sum(
            r["solves"] == 0 and r["status"] == "theoretical" for r in rows
        ),
        max_gap=max(r["max_gap"] for r in rows),
        verified=sum(r["status"] == "theoretical" for r in rows),
        inconsistent=sum(r["status"] == "proved_inconsistent" for r in rows),
        p50_ms=quantile(durations, 0.5),
        p95_ms=quantile(durations, 0.95),
        p99_ms=quantile(durations, 0.99),
        max_ms=max(durations),
        checker_p50_ms=quantile([r["checker_ms"] for r in rows], 0.5),
        per_second=1000 / statistics.mean(durations),
        peak_rss_MiB=peak,
        backlog_max=max(r["backlog"] for r in rows),
        lag_p99_ms=quantile([r["lag_ms"] for r in rows], 0.99),
        mean_tightening=statistics.mean(
            r["tightening"] for r in rows if r["tightening"] != ""
        ),
        **{
            k: sum(r[k] for r in rows)
            for k in ("solves", "transported", "reused", "boxes")
        },
    )


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "out/bench")
    out.mkdir(parents=True, exist_ok=True)
    ref = None
    info = dict(
        python=platform.python_version(),
        system=platform.system(),
        arch=platform.machine(),
        numpy=numpy.__version__,
        scipy=scipy.__version__,
        highs=_Highs().version(),
        inputs={s: digest(stream(s)) for s in SEEDS},
        metrics={},
    )
    for method in METHODS:
        rows, peak = json.loads(
            subprocess.check_output(
                [sys.executable, "-m", "bench.run", "--worker", method]
            )
        )
        results = [(r["snapshot"], r["status"], r["endpoints"]) for r in rows]
        if ref is None:
            ref = results
        if results != ref:
            raise RuntimeError(f"{method} disagrees with flow")
        with (out / (method + ".csv")).open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        info["metrics"][method] = summary(rows, peak)
        print(method, info["metrics"][method], flush=True)
    (out / "summary.json").write_text(json.dumps(info, indent=2) + "\n")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        worker(sys.argv[2])
    else:
        main()
