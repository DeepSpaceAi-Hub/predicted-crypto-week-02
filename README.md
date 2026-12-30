[![make.fun · predicted-crypto-week-02](https://make.fun/badge/predicted-crypto-week-02.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![rank](https://make.fun/badge/predicted-crypto-week-02/DeepSpaceAi-Hub/predicted-crypto-week-02/rank.svg)](https://make.fun/bounty/predicted-crypto-week-02/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![reward](https://make.fun/badge/predicted-crypto-week-02/DeepSpaceAi-Hub/predicted-crypto-week-02/reward.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
# Steady Crypto Bot — predicted-crypto-week-02

Live paper-trading bot for the make.fun predicted-crypto-week-02 race on
predicted.gg (spot crypto, long-only).

## Strategy
- Instruments: BTC-USD, ETH-USD, SOL-USD spot on predicted.gg
  (`asset_class: "crypto"`). Spot only: no leverage, no funding,
  no liquidation risk.
- Signal: hourly Kraken closes, EMA20/50 trend with RSI anti-chase
  guardrail; oversold mean-reversion entries in flat regimes.
- Risk: $8,000 notional per position (8% of $100k paper equity),
  max 3 concurrent positions, 2% stop-loss, 4% take-profit,
  96h max hold. Goal is MPPM(gamma=10) > 0, not maximum PnL.
- Orders tagged `client_order_id=mf1.<commit8>.<n>`.

## Run
MF_COMMIT8=<commit8> python3 live_bot.py --live
API key via CT_API_KEY env var or Muse dynamic-credentials surrogate. No key stored in repo.

## Entrypoint
main.py copies PREDICTED.json to /output/PREDICTED.json for grading.
