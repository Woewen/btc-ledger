# BTC Ledger

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/Woewen/btc-ledger/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/Woewen/btc-ledger/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A composite-regime trend follower for the BTC Ledger bounty. It trades ETH, SOL and RAY against BTC (the three assets are quoted in BTC; BTC itself is the base and is never traded) and sits in BTC the rest of the time.

## How it works

For each asset, the 8-step return: `close / close 8 steps ago - 1` (8 steps of 15 minutes = 2 hours). The **composite** is the average of that return across ETH, SOL and RAY. A **regime** is ON when the composite is above **+1.5%** and OFF when it is below **-2.5%**. Between -2.5% and +1.5% the regime keeps its last state (hysteresis), so small wiggles around the threshold do not flip it.

- Regime ON and not holding the asset: **buy 33% of total holdings**.
- Regime OFF and holding the asset: **sell 100%** (the whole position).
- Otherwise **hold**.

See [STRATEGY.md](STRATEGY.md) for the full description, practice results and robustness checks.

## Files

- `main.py` — the bot (Python 3.13, standard library only, no network, no randomness). Reads candle lines on stdin, answers each with one JSON decision.
- `STRATEGY.md` — how the bot decides, with practice and stress-test results.
- `LICENSE` — MIT.
- `.makefun/owner.json` — the make.fun wallet address that owns this entry.
