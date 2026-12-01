"""Kopler BTC Race 24h — hysteresis trend bot for cbBTC/USDC.

Strategy (long only, one asset, CBBTC):
  * Keep a trailing 30-bar (30-minute) return of closes. A wide dead band of
    +/-100 bps separates the two target weights: above +100 bps the target is
    fully invested (100% of equity), below -100 bps the target is flat (0%).
    Inside the band the target is unchanged (hysteresis), so ordinary
    one-minute noise never flips the bot.
  * Move toward the target in small steps of 50 USDC per bar. Small steps keep
    each fill's constant-product price impact near ~1 bp on this pool, instead
    of ~14 bps for a full-size $1,000 order, so a round trip costs roughly
    15 bps (fees + slippage + impact) rather than ~26 bps.
  * All comparisons are exact integer cross-multiplications on the raw close
    values (no floats, no division rounding); all amounts are integers in
    micro-USDC. No clock, no environment, no randomness: two runs on the same
    window produce byte-identical replies.

Robustness notes:
  * A missing bar for the symbol leaves the last close in place (the shim
    keeps the latest bar), so the lookback simply spans one more minute; the
    bot never orders without a close.
  * Warm-up batches (if any) are never traded on.
  * Orders carry max_slippage_bps 10000 (wide open): the modelled slippage and
    the pool impact of a $50 step are far below it, so a fill is refused only
    if the next open gaps absurdly far from the close just seen.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL_FALLBACK = "CBBTC"

# --- strategy parameters (grid-searched on the dev window; see README) ---
LOOKBACK_BARS = 30        # trailing-return window, in bars (minutes)
BAND_BPS = 100            # dead band: enter above +100 bps, exit below -100 bps
STEP_QUOTE_UNITS = 50_000_000  # 50 USDC per bar toward the target weight
TARGET_FULL_BPS = 10_000  # fully invested
TARGET_FLAT_BPS = 0       # flat
MAX_SLIPPAGE_BPS = 10_000


class TrendBot:
    """Hysteresis trend state for one symbol."""

    def __init__(self, state):
        hello = state.hello
        self.symbol = hello["symbols"][0]["symbol"] if hello["symbols"] else SYMBOL_FALLBACK
        sym = state.symbols[self.symbol]
        self.qty_scale = sym["qty_scale"]
        self.price_scale = sym["price_scale"]
        self.quote_scale = hello["capital"]["quote_scale"]
        self.min_notional = int(hello["fees"]["min_notional_quote_units"])
        # Closes seen so far, oldest first; a missing bar repeats the last close
        # (BarsState keeps the latest bar), so indices stay aligned with batches.
        self.closes = []
        self.target_bps = TARGET_FLAT_BPS

    def on_batch(self, state, batch):
        if state.warming_up:
            return []
        close = state.close(self.symbol)
        if close is None:
            return []
        self.closes.append(close)
        if len(self.closes) <= LOOKBACK_BARS:
            return []
        now = self.closes[-1]
        then = self.closes[-1 - LOOKBACK_BARS]
        # Exact integer comparisons: now/then > 1 + BAND/10000  <=>  now*10000 > then*(10000+BAND)
        if now * 10_000 > then * (10_000 + BAND_BPS):
            self.target_bps = TARGET_FULL_BPS
        elif now * 10_000 < then * (10_000 - BAND_BPS):
            self.target_bps = TARGET_FLAT_BPS

        holding = state.positions.get(self.symbol)
        qty = holding.qty if holding is not None else 0
        pos_value = state.value(self.symbol, qty, now)
        target_value = self.target_bps * state.equity // 10_000
        if target_value > pos_value:
            amount = min(STEP_QUOTE_UNITS, target_value - pos_value, state.cash)
            if amount < self.min_notional:
                return []
            return [{"side": "buy", "symbol": self.symbol,
                     "notional_quote_units": amount,
                     "max_slippage_bps": MAX_SLIPPAGE_BPS}]
        if target_value < pos_value:
            excess = pos_value - target_value
            sell_value = min(STEP_QUOTE_UNITS, excess)
            if sell_value >= pos_value:
                return [{"side": "sell", "symbol": self.symbol, "qty": qty,
                         "max_slippage_bps": MAX_SLIPPAGE_BPS}]
            sell_qty = (sell_value * 10 ** (self.qty_scale + self.price_scale)
                        // (now * 10 ** self.quote_scale))
            if sell_qty <= 0 or sell_qty > qty:
                return []
            if state.value(self.symbol, sell_qty, now) < self.min_notional:
                # A too-small remainder is not worth a separate fill: empty it.
                return [{"side": "sell", "symbol": self.symbol, "qty": qty,
                         "max_slippage_bps": MAX_SLIPPAGE_BPS}]
            return [{"side": "sell", "symbol": self.symbol, "qty": sell_qty,
                     "max_slippage_bps": MAX_SLIPPAGE_BPS}]
        return []


_BOT = None


def on_hello(state):
    global _BOT
    _BOT = TrendBot(state)


def on_batch(state, batch):
    return _BOT.on_batch(state, batch)


makefun_bars.run(on_batch, on_hello=on_hello)
