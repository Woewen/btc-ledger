#!/usr/bin/env python3
"""BTC Ledger bot: composite-regime trend follower (Python 3.13, standard library only).

Idea
----
The three assets (ETH, SOL, RAY) are quoted in BTC, so what matters is each
asset's strength *against BTC*, not its dollar price. The assets move together
most of the time (they share the BTC denominator), so a single broad-based
trend signal is far less noisy than three separate ones.

Signal: the composite 8-step return -- the average over the three assets of
(close / close 8 steps ago - 1), i.e. the mean 2-hour move of the alt/BTC
ratios. A regime is ON when that composite is above +1.5% and OFF when it is
below -2.5% (hysteresis: between -2.5% and +1.5% the regime keeps its last
state).

- Regime ON and not holding an asset: buy 33% of total holdings in it
  (three assets at 33% each = ~fully invested, diversified).
- Regime OFF and holding an asset: sell 100% (the whole position).
- Otherwise hold. No trailing stop, no cooldown, no partial exit: in
  backtests all of them only added whipsaw trades on normal pullbacks.

Why this shape: the 15-minute noise is ~0.3% per candle and slightly
mean-reverting, so fast momentum systems (like the house momentum baseline,
which buys every up candle and sells every down one) churn hundreds of
trades, pay 0.3% per trade and lose ~20%+ to drawdown. A +1.5% composite
move over 8 steps is a real trend, not noise, so this bot trades only a
handful of times per 72-hour window and sits in BTC the rest of the time.
In a downtrend it never buys, so its worst case is about flat.

Why an 8-step window (not 16): the shorter window reacts one step faster
to a new rally, and its 2-hour composite is actually cleaner in chop --
the highest 8-step composite in the practice chop is +1.0%, below the
+1.5% entry bar, so it never fires a false entry there. The wider exit
(-2.5% instead of -2%) makes it patient: it does not exit on small
pullbacks and does not whipsaw back in during a decline. Grid search over
window 6-32, entry +1.2% to +3%, exit -1% to -3.2%, judged on the practice
window plus 21 spliced/shuffled stress windows (not on practice alone),
put this exact setting at the top with no stress window below 1.0000.

Bookkeeping (exact integers, no floats touch money)
--------------------------------------------------
The bot replicates the replay engine's accounting so its own view of total
holdings E matches the engine's:
- BTC balance and each asset's quantity are tracked in integers
  (pBTC and 10^-12 units).
- A buy/sell decided on a line fills at the *next* candle's open for that
  asset. When the asset's next line arrives at exactly t + 15 minutes the
  pending order filled at that line's open; if the next line is later, the
  order was rejected (no candle) and nothing changed.
- E = BTC balance + positions at their latest closes (pending orders do not
  move BTC until they fill).
- A buy's spend is floored to the BTC actually available (balance less other
  waiting buys), never below a 20% trade.

Determinism: no randomness, no wall clock, no network. The composite is
compared with exact rational arithmetic (fractions.Fraction), so two runs
give identical decisions on every line.
"""

import json
import sys
from fractions import Fraction

STEP_MS = 15 * 60_000
UNIVERSE = ("ETH", "SOL", "RAY")
N = 8                       # composite lookback, in 15-minute steps (2 hours)
UP = Fraction(3, 200)       # regime turns ON above +1.5% composite 8-step return
DOWN = Fraction(-1, 40)     # regime turns OFF below -2.5%
BUY_PCT = 33                # buy 33% of total holdings per asset
SELL_PCT = 100              # sell the whole position
PBTC = 10 ** 12
BPS = 10_000
FEE_BPS = 30
START_PBTC = PBTC


def after_fee(x):
    """x less the 0.3% fee, floored, exactly as the engine does it."""
    return (x * (BPS - FEE_BPS)) // BPS


def value(qty, price):
    """pBTC that qty (10^-12 units) is worth at price (pBTC per unit)."""
    return (qty * price) // PBTC


class Bot:
    def __init__(self):
        self.closes = {a: [] for a in UNIVERSE}
        self.qty = {a: 0 for a in UNIVERSE}
        self.latest = {}
        self.btc = START_PBTC
        # asset -> (side, t of the deciding line, amount): buy spend / sell qty
        self.pending = {}
        self.regime = False

    def decide(self, line):
        try:
            c = json.loads(line)
        except ValueError:
            return {"action": "hold"}
        if not isinstance(c, dict):
            return {"action": "hold"}
        asset = c.get("asset")
        t = c.get("t")
        o = c.get("open")
        k = c.get("close")
        if asset not in self.closes:
            return {"action": "hold"}
        if type(t) is not int:
            return {"action": "hold"}
        if not (isinstance(o, str) and o.isdigit() and isinstance(k, str) and k.isdigit()):
            return {"action": "hold"}
        if len(o) > 20 or len(k) > 20:
            return {"action": "hold"}
        op = int(o)
        cl = int(k)

        # Settle this asset's pending order: it filled at this line's open
        # only when this is the very next step after the deciding line.
        pend = self.pending.pop(asset, None)
        if pend is not None:
            side, pt, amount = pend
            if t == pt + STEP_MS:
                if side == "buy":
                    q = (after_fee(amount) * PBTC) // op
                    if q > 0:
                        self.btc -= amount
                        self.qty[asset] += q
                else:  # sell
                    self.btc += after_fee(value(amount, op))
                    self.qty[asset] -= amount
            # else: the order was rejected (no candle next step); nothing changed.

        self.latest[asset] = cl
        self.closes[asset].append(cl)

        # Total holdings E, as the engine sees it at this line.
        E = self.btc + sum(
            value(q, self.latest[a]) for a, q in self.qty.items() if q > 0
        )

        # Composite 8-step return, exact rational arithmetic.
        cs = self.closes
        if all(len(cs[a]) > N for a in UNIVERSE):
            comp = sum(
                (Fraction(cs[a][-1], cs[a][-1 - N]) - 1) for a in UNIVERSE
            ) / 3
            if comp > UP:
                self.regime = True
            elif comp < DOWN:
                self.regime = False

        held = self.qty[asset] > 0
        if held and not self.regime:
            # Sell the whole position.
            want = (E * SELL_PCT) // 100
            q = (want * PBTC) // cl
            amt = q if q < self.qty[asset] else self.qty[asset]
            if amt <= 0:
                return {"action": "hold"}
            self.pending[asset] = ("sell", t, amt)
            return {"action": "sell", "pct": SELL_PCT}
        if not held and self.regime:
            spend = (E * BUY_PCT) // 100
            waiting = sum(p[2] for p in self.pending.values() if p[0] == "buy")
            if spend > self.btc - waiting:
                # Not enough free BTC for a full 33% buy: shrink to what fits,
                # but never below the 20% minimum trade.
                avail = self.btc - waiting
                pct = (avail * 100) // E if E > 0 else 0
                if pct < 20:
                    return {"action": "hold"}
                if pct > 100:
                    pct = 100
                spend = (E * pct) // 100
                self.pending[asset] = ("buy", t, spend)
                return {"action": "buy", "pct": pct}
            self.pending[asset] = ("buy", t, spend)
            return {"action": "buy", "pct": BUY_PCT}
        return {"action": "hold"}


def main():
    bot = Bot()
    out = sys.stdout
    src = sys.stdin.buffer
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(bot.decide(line), separators=(",", ":")) + "\n")
        out.flush()


main()
