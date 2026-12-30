#!/usr/bin/env python3
"""Live paper-trading bot for predicted.gg crypto race (perps, long+short).

Auth: CT_API_KEY env var if set; otherwise the Muse dynamic-credentials
surrogate for the connector named by PREDICTED_CONNECTOR
(default custom.predicted-gg-crypto; key never stored in this repo).
Orders are tagged client_order_id=mf1.<commit8>.<n> as the bounty requires.
Dry-run by default; pass --live to actually place paper orders.
State (open positions, order counter, loss streak) persists in state.json.
Designed to run every 15 minutes (15m candles).
"""
import argparse, json, os, sys, time, urllib.error, urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from strategy import (PAIRS, MAX_POSITIONS, GROSS_CAP_FRAC, signal,
                      exit_reason, move_pct, notional_for, qty_for,
                      chunk_qtys)

BASE = "https://predicted.gg"
STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state.json")
COMMIT8 = os.environ.get("MF_COMMIT8", "pending0")[:8]
CONNECTOR = os.environ.get("PREDICTED_CONNECTOR", "custom.predicted-gg-crypto")
INC = {s: inc for s, _, inc in PAIRS}

def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    if data:
        req.add_header("Content-Type", "application/json")
    key = os.environ.get("CT_API_KEY")
    if key:
        req.add_header("Authorization", f"Bearer {key}")
    else:
        sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
        from dynamic_credentials import add_surrogate_to_request
        add_surrogate_to_request(req, CONNECTOR,
                                 allowed_hosts=["predicted.gg", "api.predicted.gg"])
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        raise RuntimeError(f"HTTP {e.code} {method} {path}: {body[:800]}")

def kraken_closes(pair, interval=15):
    url = f"https://api.kraken.com/0/public/OHLC?pair={pair}&interval={interval}"
    with urllib.request.urlopen(url, timeout=30) as r:
        d = json.loads(r.read().decode())
    if d.get("error"):
        raise RuntimeError(d["error"])
    series = next(v for k, v in d["result"].items() if k != "last")
    return [float(c[4]) for c in series]

def load_state():
    if os.path.exists(STATE):
        s = json.load(open(STATE))
        s.setdefault("loss_streak", 0)
        return s
    return {"counter": 0, "positions": {}, "loss_streak": 0}

def save_state(s):
    json.dump(s, open(STATE, "w"), indent=2)

def place(state, symbol, side, qty, live):
    state["counter"] += 1
    oid = f"mf1.{COMMIT8}.{state['counter']}"
    body = {"client_order_id": oid, "symbol": symbol, "asset_class": "crypto",
            "side": side, "qty": str(qty), "type": "market", "time_in_force": "gtc"}
    print(("LIVE " if live else "DRY  ") + json.dumps(body))
    if live:
        resp = api("POST", "/v1/orders", body)
        print(" ->", json.dumps(resp)[:600])
        save_state(state)  # persist counter even if a later chunk fails
        return resp
    return None

def place_sliced(state, symbol, side, total_qty, price, equity, live):
    """Place total_qty in <=24%-of-equity chunks (25% size_cap).
    Stops early on volume_cap (per-symbol per-minute volume limit);
    returns qty actually placed (string)."""
    chunks = chunk_qtys(price, total_qty, equity, INC[symbol])
    if not chunks:
        raise RuntimeError(f"cannot chunk {symbol} qty={total_qty}")
    placed = 0.0
    for q in chunks:
        try:
            place(state, symbol, side, q, live)
        except RuntimeError as e:
            if "volume_cap" in str(e) or "size_cap" in str(e):
                print(symbol, "cap hit, placed", placed, "of", total_qty,
                      str(e)[:300])
                break
            raise
        placed += float(q)
    return f"{placed:.8f}".rstrip("0").rstrip(".") or "0"

def run_once(live):
    state = load_state()
    now = datetime.now(timezone.utc)
    print(f"== {now.isoformat()} live={live} commit8={COMMIT8} "
          f"loss_streak={state['loss_streak']}")
    equity = 100000.0
    if live:
        acct = api("GET", "/v1/account").get("data", {})
        equity = float(acct.get("equity") or equity)
        print("equity", equity, "cash", acct.get("cash"),
              "buying_power", acct.get("buying_power"))
    closes = {}
    for symbol, pair, _ in PAIRS:
        try:
            closes[symbol] = kraken_closes(pair)
        except Exception as e:
            print(symbol, "quote error", e)
    # exits first (stop / take / trailing / max hold / signal flip)
    for symbol, pos in list(state["positions"].items()):
        if symbol not in closes:
            continue
        price = closes[symbol][-1]
        side = pos.get("side", "buy")
        held = (now.timestamp() - pos["opened_at"]) / 3600
        mv = move_pct(pos["entry_price"], price, side)
        pos["peak_move"] = max(pos.get("peak_move", 0.0), mv)
        why = exit_reason(pos["entry_price"], price, held, side,
                          pos["peak_move"])
        if not why:
            s = signal(symbol, closes[symbol])
            if s.side != "flat" and s.side != side and s.strength >= 0.6:
                why = "signal_flip"
        if why:
            close_side = "sell" if side == "buy" else "buy"
            closed = place_sliced(state, symbol, close_side, pos["qty"],
                                  price, equity, live)
            print(symbol, "exit", why, f"move={mv:.4f}",
                  "closed", closed, "of", pos["qty"])
            remaining = float(pos["qty"]) - float(closed)
            if remaining > 0 and live:
                pos["qty"] = f"{remaining:.8f}".rstrip("0").rstrip(".")
                pos["notional"] = remaining * price
            else:
                state["loss_streak"] = (state["loss_streak"] + 1
                                        if mv < 0 else 0)
                del state["positions"][symbol]
    # entries, strongest signal first, gross cap enforced
    ranked = []
    for symbol, _, _ in PAIRS:
        if symbol in closes and symbol not in state["positions"]:
            s = signal(symbol, closes[symbol])
            print(symbol, s.side, round(s.strength, 2), s.reason,
                  "price", closes[symbol][-1])
            if s.side != "flat":
                ranked.append(s)
    ranked.sort(key=lambda s: -s.strength)
    gross = sum(p.get("notional", 0) for p in state["positions"].values())
    for s in ranked:
        if len(state["positions"]) >= MAX_POSITIONS:
            break
        notional = notional_for(equity, state["loss_streak"])
        if gross + notional > equity * GROSS_CAP_FRAC:
            notional = equity * GROSS_CAP_FRAC - gross
        if notional < equity * 0.2:
            print("gross cap reached, skip", s.symbol)
            break
        price = closes[s.symbol][-1]
        qty = qty_for(price, notional, INC[s.symbol])
        if qty == "0":
            continue
        placed = place_sliced(state, s.symbol, s.side, qty, price,
                              equity, live)
        if float(placed) <= 0:
            continue
        actual_notional = float(placed) * price
        state["positions"][s.symbol] = {
            "side": s.side, "qty": placed, "entry_price": price,
            "notional": actual_notional, "peak_move": 0.0,
            "opened_at": now.timestamp(), "reason": s.reason}
        gross += actual_notional
    if live:
        save_state(state)
    print("open positions:", {k: v.get("side") for k, v in
                               state["positions"].items()},
          "gross_notional", round(gross))

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="place paper orders")
    ap.add_argument("--loop", type=int, default=0, help="repeat every N seconds")
    a = ap.parse_args()
    while True:
        run_once(a.live)
        if not a.loop:
            break
        time.sleep(a.loop)
