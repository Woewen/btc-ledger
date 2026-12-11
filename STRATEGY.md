# BTC Ledger — Strategy

## What the bot does

A composite-regime trend follower. It trades ETH, SOL and RAY against BTC
(the three assets are quoted in BTC; BTC itself is the base and is never
traded) and sits in BTC the rest of the time.

## Signal

For each asset, the 8-step return: `close / close 8 steps ago - 1`
(8 steps of 15 minutes = 2 hours). The **composite** is the average of
that return across ETH, SOL and RAY. The three alt/BTC ratios move
together most of the time, so one broad signal is far less noisy than
three separate ones.

A **regime** is ON when the composite is above **+1.5%** and OFF when it is
below **-2.5%**. Between -2.5% and +1.5% the regime keeps its last state
(hysteresis), so small wiggles around the threshold do not flip it.

## Rules (per candle line)

- Regime ON and not holding the asset: **buy 33% of total holdings**.
  Three assets at 33% each means roughly fully invested, diversified.
- Regime OFF and holding the asset: **sell 100%** (the whole position).
- Otherwise **hold**.

There is no trailing stop, no cooldown, no partial exit, no confirmation
delay and no entry cutoff. Backtests showed each of those only added
whipsaw trades on normal pullbacks (see "What was tried and rejected").

## Why this shape

- 15-minute noise is ~0.3% per candle and slightly mean-reverting, so a
  fast momentum system (buy every up candle, sell every down one) churns
  hundreds of trades and pays 0.3% per trade. A +1.5% composite move over
  8 steps is a real trend, not noise, so this bot trades only a handful
  of times per 72-hour window.
- The 8-step window reacts one step faster to a new rally than a 16-step
  window, and its 2-hour composite is actually cleaner in chop: the
  highest 8-step composite in the practice chop is +1.0%, below the +1.5%
  entry bar, so it never fires a false entry there.
- The wider exit (-2.5% instead of -2%) makes it patient: it does not
  exit on small pullbacks and does not whipsaw back in during a decline.
- In a downtrend or chop it never buys, so its worst case is about flat
  (score ~1.0) instead of a deep drawdown.
- Fees are tiny: 3 trades on the practice window, 0.0062 BTC in fees.

## Bookkeeping

The bot replicates the replay engine's accounting exactly, in integers
(no floats touch money): BTC balance and each asset's quantity in pBTC /
10^-12 units. A buy/sell decided on a line fills at the *next* candle's
open for that asset, so the bot treats a pending order as filled only when
the asset's next line arrives exactly 15 minutes later; otherwise the
order was rejected and nothing changed. A buy's spend is floored to the
BTC actually available (balance less other waiting buys), never below the
20% minimum trade. The composite is compared with exact rational
arithmetic, so two runs give identical decisions on every line.

## Practice results (kit `grade-local`, official harness)

| | this bot | momentum baseline |
|---|---|---|
| Score | **1.0539 BTC** | 0.6209 BTC |
| Final BTC | 1.0748 | 0.7880 |
| Worst drawdown | 1.95% | 21.20% |
| Trades | 3 | 440 |
| Rejected orders | 0 | 3 |

## Robustness (same bot, same parameters, on 22 windows)

The practice window is a single 72-hour sample (228 steps of chop, then
one rally), so parameters were selected on 22 windows — the practice
window plus 21 spliced/shuffled variants — not on practice alone. Score
is final BTC x (1 - worst drawdown).

| window | score | | window | score |
|---|---|---|---|---|
| practice | 1.0539 | | noise (shuffle seed 7) | 1.0165 |
| reversed | 1.0000 | | noise (seed 21) | 1.0040 |
| flipped (uptrend mirrored) | 1.0000 | | noise (seed 99) | 1.0378 |
| rally then chop | 1.0293 | | noise (seed 101) | 1.0168 |
| rally then crash | 1.0101 | | noise (seed 202) | 1.0307 |
| decline then recovery | 1.0428 | | noise (seed 303) | 1.0554 |
| chop, rally, chop | 1.0384 | | noise (seed 404) | 1.0286 |
| rally repeated | 1.4791 | | decline, rally, decline | 1.0107 |
| decline repeated | 1.0000 | | chop then rally | 1.0539 |
| chop repeated | 1.0000 | | half-rally twice | 1.0088 |
| | | | decline then rally | 1.0412 |
| | | | rally in the middle | 1.0384 |

Mean 1.0453, minimum 1.0000 — the bot never loses money on any of the
22 windows. By contrast buy-and-hold ETH scores 1.0689 on practice but
0.815 on the reversed/flipped windows and 0.414 on the repeated decline,
so it is not robust. The bot is deterministic: identical decisions on
every line across repeated runs (L1 reproduced).

## What was tried and rejected

All measured on the same 22 windows, selected by worst-case then mean:

- 16-step window, +2%/-2% (first version): practice 1.0412, mean 1.0305,
  minimum 0.9646 — lost money on shuffled-noise windows. The 8-step
  window is better on both practice and robustness.
- Lower entry (+1.2%): practice 1.0586 but minimum 0.9743 — false
  entries on noise. Higher entry (+2%) or longer windows (12-32 steps):
  slower rally entry and worse minimum.
- Narrower exit (-2.0% instead of -2.5%): minimum 0.9454 on one noise
  window — exits too early and whipsaws.
- Trailing stops (1.5%-4%), cooldowns after exit (12-48 steps),
  confirmation (2 consecutive closes), partial exits (sell 50% on a
  fast warning, with or without rebuy), concentrating in the top-1 or
  top-2 assets, and an equity drawdown guard: all lowered the mean
  and/or the minimum. The drawdown guard was the worst — it sold on
  pullbacks and immediately rebought, churning fees. The simple
  all-in/all-out regime rule is what survives.
- A dynamic-programming optimal schedule scores 1.4295 on the practice
  window, but it uses future knowledge of the practice candles and does
  not transfer to the unseen final window, so it was not pursued. This
  bot is fully causal: it only ever sees past candles.

## Limits

The bot is Python 3.13 standard library only, no network, no randomness,
no wall clock. It answers each line immediately (full 864-line feed in
0.08 s, budget 300 s) and exits cleanly on EOF.
