# predicted-forex-week-01

[![make.fun · predicted-forex-week-01](https://make.fun/badge/predicted-forex-week-01.svg)](https://make.fun/bounty/predicted-forex-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)
[![rank](https://make.fun/badge/predicted-forex-week-01/tronolllanj-creator/predicted-forex-week-01/rank.svg)](https://make.fun/bounty/predicted-forex-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)
[![reward](https://make.fun/badge/predicted-forex-week-01/tronolllanj-creator/predicted-forex-week-01/reward.svg)](https://make.fun/bounty/predicted-forex-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)
## Meridian Forex Momentum

Meridian Forex Momentum is a cautious, production-ready live paper-trading bot designed for the `predicted.gg` five-day forex trading race ending Monday, January 4, 2027, at 5:00 PM New York time.

### Strategy Overview

- **Objective & Scoring**: Optimized for annualized MPPM with $\gamma = 10$ over five daily trading splits (260 trading days/year). Variance and drawdown are heavily penalized, and any liquidation results in an immediate score of $-100$.
- **Universe**: Kraken venue (`EUR-USD.KRAKEN`, `GBP-USD.KRAKEN`, `AUD-USD.KRAKEN`, `USD-CAD.KRAKEN`, `USD-CHF.KRAKEN`) under asset class `fx`.
- **Trend & Signals**: Uses a fast EMA (12h) versus slow EMA (48h) rule confirmed by 24h momentum. Strength is normalized by hourly volatility and clamped between 0 and 1. Net USD exposure is damped when contradictory signals occur across pairs.
- **Risk Management**: 
  - Gross notional capped at 120% of equity (per-pair absolute weight capped at 0.35).
  - Tight adverse stops and take-profit checks (`risk_check`).
  - Peak-equity guard that flattens positions and pauses entries if equity drops more than 1.0% below its recorded peak.
  - Automatic phased flattening starting 90 minutes before the deadline.
- **Execution**: Sliced market orders designed to meet the minimum fill requirements and avoid large single-order slippage.

### Repository Structure

- `strategy.py`: Pure logic containing indicators, target weight allocations, slicing plans, and risk checks.
- `bot.py`: Live runner handling Kraken data fetching, predicted.gg order submission, state persistence, risk guards, and the 900-second loop.
- `main.py`: Sandbox entrypoint copying `PREDICTED.json` to the designated output directory.
- `backtest.py`: Offline simulator testing historical 4h Kraken candles against the strategy.

### Usage

Set the required environment variables before running the live bot:

```bash
export CT_API_KEY="your_predicted_api_key"
export RACE_COMMIT8="abcdef01"
python3 bot.py
```

To run a dry run or single execution cycle:

```bash
python3 bot.py --dry-run
python3 bot.py --once
```

To execute the offline backtest:

```bash
python3 backtest.py
```

### License

MIT License

<small>Powered by [make.fun](https://make.fun/bounty/predicted-forex-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)</small>
