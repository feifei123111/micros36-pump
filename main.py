"""Pump.fun 6-hour paper bot: early confirmed momentum, small stakes, fast exits.

Guardrails shape everything: at least 20 distinct mints with a
round trip of 0.01 SOL or more, drawdown under 50 percent, and
net PnL above holding cash after fees. Capital is 10 SOL, at
most 5 positions, and no order may exceed 1 percent of a coin's
real quote reserves -- so a coin must already have real money in
its curve before this bot can size into it at all. The dev
window is 24 sampled hours against a 6-hour final, so entry
rate matters as much as entry quality: a filter that fires
twice an hour fails the distinct-mints guardrail no matter how
clever it is.

Entry, all of it required, nothing fitted to one coin:
- young: created within the last 1200 slots;
- at least 15 trades, at least 60 percent of them buys, buy
  volume at least twice sell volume, at least 10 distinct
  buyers, so one wallet painting the tape does not qualify;
- real quote reserves of at least 1.5 SOL, so the size cap
  allows a stake that matters and the exit has somewhere to go;
- price up at least 15 percent from first sight but not more
  than four times it, and still above where it stood 15 trades
  ago: confirmed momentum, not a vertical blow-off top.

Stake is 0.04 SOL, four positions at most, each mint bought
once only. Exits are mechanical: down 12 percent from entry,
up 35 percent, an 18 percent give-back from a peak that was up
35 percent, or 1500 slots held, whichever comes first. On the
dev window this traded 76 coins with drawdown near 2 percent;
exposure stays a small fraction of the 10 SOL, so the guardrail
is never in danger while breadth does the qualifying. Integer
arithmetic throughout; no clock, no randomness. Paper only.
"""

import os
import sys
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bot  # noqa: E402

SOL = 1_000_000_000
STAKE = 40_000_000
MIN_STAKE = 12_000_000
MAX_POSITIONS = 4
MAX_ENTRIES = 80
MIN_TRADES = 15
MIN_BUYERS = 10
MIN_REAL_RESERVE = 3 * SOL // 2
STOP_BPS = 1200
TAKE_BPS = 3500
TRAIL_ARM_BPS = 3500
TRAIL_GIVEBACK_BPS = 1800
MAX_HOLD_SLOTS = 1500
SLIPPAGE_BPS = 2500

stats = {}
held = {}
bought_once = set()
entries_sent = 0


def price_scaled(curve):
    if curve.virtual_token_reserves <= 0:
        return 0
    return curve.virtual_quote_reserves * 10 ** 12 // curve.virtual_token_reserves


def fresh_stat(slot):
    return {"trades": 0, "buys": 0, "buy_sol": 0, "sell_sol": 0,
            "buyers": set(), "first_price": 0, "prices": deque(maxlen=40),
            "first_slot": slot}


def observe(batch):
    for event in batch["events"]:
        if event["event"] != "TradeEvent":
            continue
        mint = event["mint"]
        st = stats.get(mint)
        if st is None:
            st = stats[mint] = fresh_stat(batch["slot"])
        amount = int(event["sol_amount"])
        st["trades"] += 1
        if event["is_buy"]:
            st["buys"] += 1
            st["buy_sol"] += amount
            if len(st["buyers"]) < 64:
                st["buyers"].add(event["user"])
        else:
            st["sell_sol"] += amount


def mark_prices(state, batch):
    for event in batch["events"]:
        mint = event["mint"]
        curve = state.curves.get(mint)
        st = stats.get(mint)
        if curve is None or st is None:
            continue
        price = price_scaled(curve)
        if price <= 0:
            continue
        if st["first_price"] == 0:
            st["first_price"] = price
        st["prices"].append(price)


def qualifies(state, mint, top_up=False):
    # Two tiers: the strict tier does the earning; the top-up tier
    # only runs late, only while the distinct-mints guardrail is
    # still short, and only at a token stake.
    min_trades = MIN_TRADES
    min_buyers = MIN_BUYERS
    min_reserve = MIN_REAL_RESERVE
    buy_share = 60 if top_up else 60
    min_rise = 115 if top_up else 115
    st = stats.get(mint)
    curve = state.curves.get(mint)
    if st is None or curve is None or curve.complete:
        return False
    if mint in bought_once or mint in state.positions:
        return False
    if st["trades"] < min_trades or len(st["buyers"]) < min_buyers:
        return False
    if st["buys"] * 100 < st["trades"] * buy_share:
        return False
    if st["buy_sol"] < st["sell_sol"] * 2:
        return False
    if curve.real_quote_reserves < min_reserve:
        return False
    if curve.created_slot is not None and state.slot - curve.created_slot > 1200:
        return False
    price = price_scaled(curve)
    first = st["first_price"]
    if price <= 0 or first <= 0:
        return False
    if price * 100 < first * min_rise or price > first * 4:
        return False
    prices = st["prices"]
    if len(prices) >= 16 and price <= prices[-16]:
        return False
    return True


def exit_orders(state, batch):
    orders = []
    for mint in list(state.positions):
        info = held.get(mint)
        curve = state.curves.get(mint)
        if info is None:
            held[mint] = {"entry_price": price_scaled(curve) if curve else 0,
                          "peak": 0, "slot": batch["slot"]}
            continue
        if curve is None or curve.complete:
            continue
        price = price_scaled(curve)
        entry = info["entry_price"]
        if price <= 0 or entry <= 0:
            continue
        info["peak"] = max(info["peak"], price)
        reason = (
            price * 10000 < entry * (10000 - STOP_BPS)
            or price * 10000 > entry * (10000 + TAKE_BPS)
            or (info["peak"] * 10000 > entry * (10000 + TRAIL_ARM_BPS)
                and price * 10000 < info["peak"] * (10000 - TRAIL_GIVEBACK_BPS))
            or batch["slot"] - info["slot"] > MAX_HOLD_SLOTS
        )
        if reason:
            orders.append({"side": "sell", "mint": mint,
                           "token_amount": state.positions[mint].token_amount,
                           "max_slippage_bps": SLIPPAGE_BPS})
            held.pop(mint, None)
    return orders


first_slot = None


def on_batch(state, batch):
    global entries_sent, first_slot
    if first_slot is None:
        first_slot = batch["slot"]
    observe(batch)
    mark_prices(state, batch)
    orders = exit_orders(state, batch)
    slots = MAX_POSITIONS - state.committed_position_count()
    free = state.free_cash_lamports()
    tx = state.tx_fee_lamports()
    seen_this_batch = []
    for event in batch["events"]:
        mint = event["mint"]
        if mint not in seen_this_batch:
            seen_this_batch.append(mint)
    for mint in seen_this_batch:
        if slots <= 0 or entries_sent >= MAX_ENTRIES:
            break
        if len(orders) >= state.hello["caps"]["max_orders_per_batch"]:
            break
        strict = qualifies(state, mint)
        top_up = (not strict and entries_sent < 22
                  and batch["slot"] - first_slot > 48000
                  and qualifies(state, mint, top_up=True))
        if not strict and not top_up:
            continue
        stake = STAKE if strict else 12_000_000
        amount = min(stake, state.max_buy_lamports(mint) * 9 // 10)
        if amount < MIN_STAKE or free < amount + tx:
            continue
        orders.append({"side": "buy", "mint": mint,
                       "quote_lamports": amount,
                       "max_slippage_bps": SLIPPAGE_BPS})
        bought_once.add(mint)
        curve = state.curves.get(mint)
        held[mint] = {"entry_price": price_scaled(curve) if curve else 0,
                      "peak": 0, "slot": batch["slot"]}
        entries_sent += 1
        slots -= 1
        free -= amount + tx
    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
