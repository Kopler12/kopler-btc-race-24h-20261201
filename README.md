# Kopler BTC Race 24h — Hysteresis Trend Bot

[![make.fun · btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/Kopler12/kopler-btc-race-24h-20261201/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/Kopler12/kopler-btc-race-24h-20261201/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)

A Python bot that trades Coinbase Wrapped BTC (cbBTC) against USDC, minute by
minute, in a replay of its Orca Whirlpool prices — built for the
`btc-race-24h-20261201-1800` competition on [make.fun](https://make.fun).
Long only, starting from 1,000 USDC of paper money. Standard library only;
it speaks `agent-fun/bars-replay/v1` through the kit's Python SDK shim
(vendored byte-for-byte under `vendor/`).

## Strategy

Hysteresis trend-following with gradual entries and exits:

- **Signal:** the trailing 30-bar (30-minute) return of closes.
- **Dead band:** above **+100 bps** the target is fully invested (100% of
  equity); below **−100 bps** the target is flat (0%). Inside the band the
  target is unchanged, so ordinary one-minute noise never flips the bot.
- **Steps:** the bot moves toward its target in **50 USDC steps per bar**.
  A $50 fill's constant-product price impact on this pool is ~1 bp, against
  ~14 bps for a full-size $1,000 order, so a round trip costs roughly 15 bps
  (fees + slippage + impact) instead of ~26 bps.
- **Exactness:** every comparison is an integer cross-multiplication on the
  raw close values; every amount is an integer in micro-USDC. No clock, no
  environment reads, no randomness — two runs on the same window produce
  byte-identical replies.

The parameters were grid-searched on the competition's dev window and checked
for robustness across stress scenarios (the window's two halves, the
time-reversed falling window, return-shuffled trendless windows, and sharp
rally/crash moves). The chosen point sits on a broad plateau — neighbouring
lookbacks (20–60), bands (75–150 bps) and step sizes ($25–$200) all behave
similarly — rather than on a sharp optimum. A wider-band / confirmation /
two-signal variants were tested and rejected: they either missed real trends
or whipsawed badly in falling markets.

## Dev-window result (local grade, `grade-local`)

| Metric | Value |
|---|---|
| Net PnL | **+34.814101 USDC** (fees 0.814101 USDC; +33.985832 at 2x fees) |
| Trades | 41 (win rate 1.000, 0 rejected) |
| Max drawdown | 1.94% |
| Exposure | 0.758 |
| Action log | `fcace85219668029ac4d44ed800ffcdf3b3256efad38cde995e69cb176eab2dd` |
| Result | `61a3b97823ad249236ee02851d1f2bf3c20b872fc8d9a6e91d200701521e0d5a` |
| Determinism | L1 regrade reproduced byte for byte (two executions match) |
| Buy-and-hold on the same window | +$25.26 (1 trade, 1.94% DD) |

The dev window itself rose +2.87% (first close ~$58,778 → last close
~$60,463); the bot beat buy-and-hold by staying out of the early dip and the
flat second half while remaining invested through the trend.

## Layout

- `main.py` — the bot (entrypoint; run as `python3 -P -s /bot/main.py`).
- `vendor/makefun_bars.py` — byte-for-byte copy of the kit's Python SDK shim
  (`sdk/makefun_bars.py`); excluded from authorship counts per the rules.
- `LICENSE` — MIT.

## Grade locally

```sh
node <kit>/cli/makefun.mjs grade-local --kit <kit> --bot . --driver process
```
