"""All commands read local files only."""

import argparse
import json
from importlib.resources import files
from pathlib import Path

from .check import check_stream, load


def main():
    p = argparse.ArgumentParser(
        prog="boundflow",
        description="Replay and verify theoretical bounds offline. Never routes orders.",
    )
    cmd = p.add_subparsers(dest="action", required=True)
    check = cmd.add_parser("check", help="verify independently with exact arithmetic")
    check.add_argument("stream")
    check.add_argument("proofs")
    replay = cmd.add_parser(
        "replay", help="write a JSON array of snapshot-bound proofs"
    )
    replay.add_argument("stream")
    replay.add_argument("-o", "--output")
    replay.add_argument(
        "--method",
        default="flow",
        choices=["flow", "warm", "vertices", "cold", "cutting", "cache"],
    )
    replay.add_argument(
        "--tolerance",
        default="0",
        help="maximum per-endpoint gap for early reuse, USDC",
    )
    replay.add_argument(
        "--workbench", help="also write an offline interactive HTML workbench"
    )
    args = p.parse_args()
    try:
        stream = load(args.stream)
        if args.action == "check":
            b = check_stream(stream, load(args.proofs))
            print(f"Verified through arrival {b.seq} · snapshot {b.snapshot}")
            return
        outputs = [
            Path(path).resolve() for path in (args.output, args.workbench) if path
        ]
        if Path(args.stream).resolve() in outputs or len(set(outputs)) != len(outputs):
            raise ValueError("use distinct stream, proof and workbench files")
        from .check import fields

        fields(stream, "config events")
        from .engine import Engine, hypothetical_repair

        engine = Engine(stream["config"], args.method, args.tolerance)
        records = []
        trace = []
        if not stream["events"]:
            raise ValueError("empty stream")
        for event in stream["events"]:
            report = engine.update(event)
            records.append(report)
            if args.workbench:
                trace.append(
                    dict(
                        engine.audit,
                        levels=[
                            [
                                symbol,
                                side,
                                str(level.price),
                                str(level.depth),
                                level.version,
                            ]
                            for (symbol, side), level in sorted(
                                engine.book.levels.items()
                            )
                        ],
                    )
                )
                if report["status"] == "proved_inconsistent":
                    trace[-1]["repair"] = hypothetical_repair(
                        engine.book, report["proof"]
                    )
        data = json.dumps(records, indent=2) + "\n"
        if args.output:
            Path(args.output).write_text(data, encoding="utf-8")
        else:
            print(data, end="")
        if args.workbench:
            template = (
                files("boundflow")
                .joinpath("workbench.html")
                .read_text(encoding="utf-8")
            )
            payload = json.dumps([stream, records, trace]).replace("<", "\\u003c")
            Path(args.workbench).write_text(
                template.replace("/*DATA*/", payload), encoding="utf-8"
            )
        failures = [i["seq"] for i in records if i["status"] == "solver_failure"]
        if failures:
            p.exit(2, f"Uncertified arrivals {failures}\n")
    except (
        ValueError,
        ArithmeticError,
        KeyError,
        TypeError,
        AttributeError,
        OSError,
    ) as exc:
        p.exit(1, f"REJECTED: {exc}\n")


if __name__ == "__main__":
    main()
