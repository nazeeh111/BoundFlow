# BoundFlow 0.1.0 downloads

These files are archived at the release tag. The two JSON inputs for the checker, the checker itself and the wheel match the source and examples in this checkout. The research ZIP is a source-only archive of [the tested implementation](https://github.com/nazeeh111/BoundFlow/commit/dcc384454191d786b64e90fa55b4edd74235acc3), before this download directory was added.

From this directory with Python 3.11 or later, verify the seven payloads and check the synthetic proof stream.

```sh
shasum -a 256 -c SHA256SUMS
python -I -S check.py withdrawal.json proofs.json
```

Open `workbench.html` offline for the quote withdrawal at arrival 5. See the [model](../../docs/model.md), [data recipe](../../docs/data.md) and [performance limits](../../docs/results.md). These are theoretical hedges. No orders are sent.
