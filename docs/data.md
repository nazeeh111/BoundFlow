# Data and replay guide

## Scope and rights

All checked-in quotes, instruments, times and events are generated examples. No exchange history is included. Use only records you can lawfully access and process in your jurisdiction under your agreements. Confirm access, retention, derived-data and redistribution rights with the provider before capture or sharing. Public API access alone gives no assurance of redistribution permission. Keep raw records, normalized files, generated reports and HTML containing them private unless authorized. Local analysis requires no accounts or credentials. The software has no network client or order path.

For the supported profile consult Deribit's [linear USDC contract specifications](https://support.deribit.com/hc/en-us/articles/31424932728093-Linear-USDC-Options), [instrument metadata](https://docs.deribit.com/api-reference/market-data/public-get_instrument), [full order book](https://docs.deribit.com/api-reference/market-data/public-get_order_book) and [fees](https://support.deribit.com/hc/en-us/articles/25944746248989-Fees). Review them for the date of the capture. The profile uses European BTC_USDC and ETH_USDC options on distinct btc_usdc and eth_usdc delivery indices, each with a one-coin multiplier, a common 08:00 UTC expiry and a final 30-minute TWAP. Do not substitute a USD index just because parity is assumed. The economic intrinsic is modeled after immediate settlement of the expiry future, without delivery charges or other positions. Actual fees may be state dependent. The model only covers the stated flat per-coin premium adjustment.

## Normalized input

Start with [withdrawal.json](../examples/withdrawal.json). Its exact schema is checked in [check.py](../boundflow/check.py). Use JSON integers or strings such as `"0.1"` and `"1/10"`. Avoid binary floating point, exponents and duplicate keys. Use milliseconds since Unix epoch for timestamps.

- Set `source` to `local` for your data. Select a single expiry, declare the common two indices, funding discount, upfront fee and maximum quote age in milliseconds. Each claim is immutable. See [model.md](model.md) for units.
- Include the whitelist of instruments that may appear. Each must have positive integer strike, consistent name, supported open state, matching expiry, creation timestamp, index, currencies, multiplier and verified window. The validator checks metadata for consistency. It cannot authenticate the source. Synthetic schedules simplify tick sizes. In a capture use the actual tick ladder with strictly increasing thresholds, applied strictly above the stated threshold. Positive depth is diagnostic, independent of the minimum trade size.
- An event has a strictly increasing integer `seq` starting at one, nondecreasing `at_ms` before expiry and a map `updates`. Never sort events. A quote is `[premium, depth]`. Missing keys leave sides unchanged, explicit null removes a side and a null symbol value removes both. Empty updates advance the clock. Age at least `ttl_ms` expires a side at the next event. A missing sequence number clears the whole prior book. A fresh partial update then supplies only its listed sides. Rebuild an issue for a metadata change or a new symbol. Withdraw instruments that halt or vanish.
- Use a global capture sequence, independent of per-symbol venue change IDs. Archive gaps explicitly. The engine cannot detect unreported gaps or state changes between arrivals. A quote timestamp is the event clock in this model. It is not a guarantee of wall-clock freshness.

## Import an authorized capture

The optional local adapter accepts three JSON files. Keep them in the ignored `private/` directory. The adapter neither downloads nor authenticates data.

1. In `terms.json` put the fixture's config object without `source` or `instruments`. Replace all issue terms. Supply the independently verified window of 1,800,000 ms.
2. In `instruments.json` put an array of selected instrument result objects from an authorized export. Confirm `instrument_type` is `linear`, metadata status is open, and the names, timestamps, index identifiers and ladders are valid for that capture. Inspect the whitelist in [ingest.py](../boundflow/ingest.py). Missing or differently named fields require a documented mapping checked against provider records. The adapter adds the declared settlement window and refuses a conflict.
3. In `captures.json` put an arrival-ordered array of objects with `seq` and `result`. Each result is a full, single-instrument book with `instrument_name`, `timestamp`, `change_id`, `state`, `asks` and `bids`. Each price row must have price and underlying amount. The best level on each side replaces the old level. Empty arrays withdraw it. A non-open state removes the instrument. A regressing change ID or timestamp fails closed. This path assumes monotone exchange timestamps as the replay clock. It does not merge deltas or reconstruct missing historical order books from trades or marks.

```sh
python -m boundflow.ingest private/terms.json private/instruments.json private/captures.json private/stream.json
python -m boundflow replay private/stream.json -o private/proofs.json --workbench private/replay.html
python -I -S boundflow/check.py private/stream.json private/proofs.json
```

Do not publish that directory. Live venue authentication, data quality and exact raw schema compatibility were not verified for this release. Tests use synthetic metadata and full-book envelopes only.
