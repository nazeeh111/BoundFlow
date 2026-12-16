import pytest

from boundflow.check import check_stream
from boundflow.engine import replay
from boundflow.ingest import normalize
from examples.generate import START, demo


def test_offline_capture():
    terms = demo()["config"]
    opts = terms.pop("instruments")
    terms.pop("source")
    symbol = opts[0]["instrument_name"]
    opts[0]["irrelevant"] = "must stay private"
    raw = dict(
        instrument_name=symbol,
        change_id=30,
        state="open",
        timestamp=START,
        asks=[[50, 2], [10, 1]],
        bids=[],
    )
    items = [
        dict(seq=1, result=raw),
        dict(seq=2, result=dict(raw, change_id=40, timestamp=START + 1, asks=[])),
    ]
    data = normalize(terms, opts, items)
    assert "irrelevant" not in str(data)
    assert data["events"][0]["updates"][symbol] == dict(ask=[10, 1], bid=None)
    b = check_stream(data, list(replay(data)))
    assert not b.levels
    items[1]["result"]["change_id"] = 29
    with pytest.raises(ValueError, match="regressed"):
        normalize(terms, opts, items)
    opts[0]["settlement_currency"] = "BTC"
    with pytest.raises(ValueError, match="multiplier"):
        normalize(terms, opts, items)
