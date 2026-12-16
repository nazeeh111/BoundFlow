"""Local-only importer for selected Deribit full order-book snapshots."""

import argparse
import json
from pathlib import Path

from .check import Book, fields, integer, num, objects, require

COLUMNS = """
instrument_name kind instrument_type base_currency quote_currency settlement_currency
contract_size price_index expiration_timestamp creation_timestamp option_type strike
is_active state tick_size tick_size_steps min_trade_amount
""".split()


def read(path):
    return json.loads(
        Path(path).read_text(encoding="utf8"),
        parse_float=str,
        object_pairs_hook=objects,
    )


def normalize(terms, instruments, captures):
    """Project trusted metadata to our whitelist. Fail closed on missing fields."""
    fields(terms, "format expiry_ms window_ms indices discount fee ttl_ms contracts")
    metadata = []
    for obj in instruments:
        require(
            "window_ms" not in obj or obj["window_ms"] == terms["window_ms"],
            "conflicting window",
        )
        metadata.append(
            {**{k: obj[k] for k in COLUMNS}, "window_ms": terms["window_ms"]}
        )
    require(metadata and captures, "empty capture")
    config = dict(terms, instruments=metadata, source="local")
    book = Book(config)
    events = []
    last = {}
    for item in captures:
        fields(item, "seq result")
        data = item["result"]
        symbol = data["instrument_name"]
        when = integer(data["timestamp"])
        require(symbol in book.options, "unrecognized symbol")
        if data["state"] != "open":
            sides = None
        else:
            change = integer(data["change_id"])
            require(change >= last.get(symbol, 0), "change_id regressed")
            last[symbol] = change
            sides = {}
            for key in ("ask", "bid"):
                levels = data[key + "s"]
                require(type(levels) is list, "expected complete snapshot arrays")
                for level in levels:
                    require(
                        type(level) is list
                        and len(level) == 2
                        and num(level[0]) >= 0
                        and num(level[1]) > 0,
                        "invalid book level",
                    )
                best = min if key == "ask" else max
                sides[key] = best(levels, key=lambda v: num(v[0])) if levels else None
        event = dict(seq=item["seq"], at_ms=when, updates={symbol: sides})
        book.apply(event)
        events.append(event)
    return dict(config=config, events=events)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("terms", "instruments", "captures", "output"):
        parser.add_argument(name)
    a = parser.parse_args()
    try:
        data = normalize(read(a.terms), read(a.instruments), read(a.captures))
        with open(a.output, "x", encoding="utf8") as out:
            json.dump(data, out, indent=2)
            out.write("\n")
    except (ArithmeticError, KeyError, ValueError, TypeError, OSError) as exc:
        parser.exit(1, f"REJECTED: {exc}\n")


if __name__ == "__main__":
    main()
