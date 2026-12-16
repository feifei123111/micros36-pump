# Pump.fun 6H Paper Trading Sprint

[![make.fun · u-tidy-panda-57-1115-pump-fun-6h-paper-trading-608f15d5](https://make.fun/badge/u-tidy-panda-57-1115-pump-fun-6h-paper-trading-608f15d5.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-pump-fun-6h-paper-trading-608f15d5)
[![rank](https://make.fun/badge/u-tidy-panda-57-1115-pump-fun-6h-paper-trading-608f15d5/feifei123111/micros36-pump/rank.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-pump-fun-6h-paper-trading-608f15d5/leaderboard)
[![reward](https://make.fun/badge/u-tidy-panda-57-1115-pump-fun-6h-paper-trading-608f15d5/feifei123111/micros36-pump/reward.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-pump-fun-6h-paper-trading-608f15d5)

An entry for the make.fun micro contest
[Pump.fun 6H Paper Trading Sprint](https://make.fun/bounty/u-tidy-panda-57-1115-pump-fun-6h-paper-trading-608f15d5):
trade 10 SOL of paper money on a live 6-hour pump.fun replay,
with at least 20 distinct mints traded and net PnL above cash.

`main.py` is a deliberately boring deterministic bot: it only
buys coins with real confirmation -- trade count, buy dominance,
distinct buyers, confirmed momentum, real reserves in the curve
-- stakes at most 0.12 SOL on at most four coins, buys each mint
once, and exits on mechanical stop-loss, take-profit, trailing
and time rules. Integer arithmetic throughout, so replays are
byte-identical. Paper money only; no real funds are traded.
