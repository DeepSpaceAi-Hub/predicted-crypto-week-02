"""Aggressive perp momentum strategy for predicted.gg crypto race.

Goal: reach prize zone (~+11% in remaining window) while keeping
MPPM(gamma=10) > 0. Perps (crypto_perp buying power = 5x equity) allow
long+short. Large notional per position, fast 15m EMA/momentum signals,
tight stop, wider take-profit, gross exposure cap, loss-streak de-risking.
"""
from dataclasses import dataclass
import math

# (predicted.gg perp symbol, kraken OHLC pair, qty_increment)
PAIRS = [
    ("BTC-PERP.HYPERLIQUID", "XBTUSD", 0.00001),
    ("ETH-PERP.HYPERLIQUID", "ETHUSD", 0.0001),
    ("SOL-PERP.HYPERLIQUID", "SOLUSD", 0.01),
    ("XRP-PERP.HYPERLIQUID", "XRPUSD", 1.0),
    ("DOGE-PERP.HYPERLIQUID", "XDGUSD", 1.0),
]
NOTIONAL_FRAC = 1.0        # ~100% of equity notional per position
ORDER_CAP_FRAC = 0.24      # predicted.gg refuses orders >25% of equity;
                           # slice entries/exits into <=24% chunks
MAX_POSITIONS = 3
GROSS_CAP_FRAC = 3.0       # total notional <= 3x equity (BP is 5x)
STOP_PCT = 0.012           # 1.2% adverse -> exit (~1.2% equity per position)
TAKE_PCT = 0.03            # 3% favourable -> exit (2.5:1 reward:risk)
TRAIL_ARM_PCT = 0.018      # after +1.8%, trail stop at +0.6% locked
TRAIL_LOCK_PCT = 0.006
MAX_HOLD_HOURS = 18
MIN_TREND = 0.0015         # EMA9/21 gap at least 0.15%

def ema(values, period):
    if not values:
        return None
    k = 2.0 / (period + 1)
    out = values[0]
    for v in values[1:]:
        out = v * k + out * (1 - k)
    return out

def rsi(values, period=14):
    if len(values) <= period:
        return 50.0
    gains = losses = 0.0
    for i in range(-period, 0):
        d = values[i] - values[i - 1]
        gains += max(d, 0.0)
        losses += max(-d, 0.0)
    if losses == 0:
        return 100.0 if gains > 0 else 50.0
    rs = (gains / period) / (losses / period)
    return 100.0 - 100.0 / (1.0 + rs)

@dataclass
class Signal:
    symbol: str
    side: str        # "buy" (long) | "sell" (short) | "flat"
    strength: float
    reason: str

def signal(symbol, closes):
    """15m closes: EMA9/21 trend + 1h momentum + breakout confirmation."""
    if len(closes) < 60:
        return Signal(symbol, "flat", 0.0, "insufficient history")
    fast, slow = ema(closes[-80:], 9), ema(closes[-80:], 21)
    r = rsi(closes)
    price = closes[-1]
    trend = (fast - slow) / slow
    mom = (price - closes[-5]) / closes[-5]          # last ~1h on 15m bars
    hi, lo = max(closes[-21:-1]), min(closes[-21:-1])
    breakout_up = price >= hi
    breakout_dn = price <= lo
    if trend > MIN_TREND and price > fast and mom > 0 and r < 78:
        s = min(1.0, trend / 0.006 + (0.3 if breakout_up else 0))
        return Signal(symbol, "buy", s,
                      f"long trend={trend:.4f} mom={mom:.4f} rsi={r:.0f}"
                      + (" breakout" if breakout_up else ""))
    if trend < -MIN_TREND and price < fast and mom < 0 and r > 22:
        s = min(1.0, -trend / 0.006 + (0.3 if breakout_dn else 0))
        return Signal(symbol, "sell", s,
                      f"short trend={trend:.4f} mom={mom:.4f} rsi={r:.0f}"
                      + (" breakout" if breakout_dn else ""))
    return Signal(symbol, "flat", 0.0, f"no edge trend={trend:.5f} rsi={r:.0f}")

def exit_reason(entry_price, price, held_hours, side="buy", peak_move=0.0):
    if entry_price <= 0:
        return None
    move = (price - entry_price) / entry_price
    if side == "sell":
        move = -move
    if move <= -STOP_PCT:
        return "stop_loss"
    if move >= TAKE_PCT:
        return "take_profit"
    if peak_move >= TRAIL_ARM_PCT and move <= TRAIL_LOCK_PCT:
        return "trailing_lock"
    if held_hours >= MAX_HOLD_HOURS:
        return "max_hold"
    return None

def move_pct(entry_price, price, side="buy"):
    m = (price - entry_price) / entry_price
    return -m if side == "sell" else m

def notional_for(equity, loss_streak=0):
    """De-risk after consecutive losses: 2 -> 60%, 3+ -> 40% size."""
    frac = NOTIONAL_FRAC
    if loss_streak >= 3:
        frac *= 0.4
    elif loss_streak == 2:
        frac *= 0.6
    return max(equity, 0.0) * frac

def chunk_qtys(price, total_qty, equity, increment=0.00001):
    """Split total_qty into order chunks each <= ORDER_CAP_FRAC of equity
    notional (predicted.gg 422 size_cap above 25%). Returns qty strings
    summing to total_qty (last chunk may be below increment granularity)."""
    total = float(total_qty)
    if price <= 0 or total <= 0 or equity <= 0:
        return []
    max_qty = math.floor((equity * ORDER_CAP_FRAC / price) / increment
                         + 1e-9) * increment
    if max_qty <= 0:
        return []
    chunks, remaining = [], total
    while remaining > max_qty + 1e-12:
        chunks.append(f"{max_qty:.8f}".rstrip("0").rstrip("."))
        remaining -= max_qty
    if remaining > 0:
        chunks.append(f"{remaining:.8f}".rstrip("0").rstrip("."))
    return chunks

def qty_for(price, notional, increment=0.00001):
    if price <= 0 or notional <= 0:
        return "0"
    raw = notional / price
    steps = math.floor(raw / increment + 1e-9)
    qty = steps * increment
    if qty <= 0:
        return "0"
    return f"{qty:.8f}".rstrip("0").rstrip(".")
