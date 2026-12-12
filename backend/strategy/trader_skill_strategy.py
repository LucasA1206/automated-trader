"""
trader_skill_strategy.py — Strategy 1 (`trader_skill_weekly`):
  1. Weekly NASDAQ pre-open scan powered by vendored `jakeschincariol/trader-skill` scripts
     and Gemini (`GEMINI_API_KEY`, free/existing-account tier) with strict JSON ticket parsing.
  2. Automated paper order placement (DAY Limit Buy + native GTC Stop + Take-Profit targets)
     sized against Strategy 1's DB-tracked $50,000 virtual equity.
  3. Restored 5-minute Exit Monitor (`run_exit_monitor_cycle`) scoped strictly to
     `strategy_id == "trader_skill_weekly"` with all 4 legacy caveats fixed:
       (1) `urgency == "next_open"` queues a `PendingExitIntent(scheduled_for_next_open=True)`
           instead of selling immediately intraday.
       (2) 1.5R partial preserves `+0.2%` breakeven cushion (`max(current_stop, entry * 1.002)`).
       (3) `partial_exit` gates on `market_open` and uses marketable limit sell.
       (4) Level 3 flatten invokes `liquidate_strategy_positions` cleanly (shared-ticker safe).
"""

from __future__ import annotations

import json
import logging
import math
import os
import re
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from sqlalchemy.orm import Session

from database import get_setting, log_event, set_setting
from models import PendingExitIntent, Trade
from strategy.alerting import emit_alert
from strategy.exit_engine import (
    check_exit_conditions,
    check_market_linked_exit_trigger,
    compute_partial_target,
)
from strategy.mean_reversion_engine import check_mean_reversion_exit
from strategy.paper_accounts import (
    STRATEGY_TRADER_SKILL,
    cancel_strategy_stop_order,
    compute_virtual_account,
)

logger = logging.getLogger(__name__)

VENDOR_DIR = Path(__file__).resolve().parents[1] / "vendor" / "trader_skill"
WEEKLY_EXEC_KEYS_SETTING = "trader_skill_executed_keys_json"
WEEKLY_SCAN_LOG_SETTING = "trader_skill_scan_log_json"

# Strategy 1 pre-registered setup (per rebuild prompt)
CASH_BUFFER_PCT = 0.15
MAX_POSITION_PCT = 0.15
MAX_POSITIONS = 5
MAX_LOSS_PER_TRADE_PCT = 0.01
BLOCKED_BASE = ("TQQQ", "SQQQ", "SOXL", "SOXS", "UVXY")
EXIT_LIMIT_SLIPPAGE_PCT = 0.5
EXIT_RETRY_STEP_PCT = 0.5
EXIT_MAX_RETRIES = 3


def build_weekly_scan_prompt(
    equity_usd: float,
    current_holdings: list[str],
    extra_blocked: Optional[list[str]] = None,
    skill_outputs: Optional[dict[str, str]] = None,
) -> str:
    """Build the exact Strategy 1 weekly scan prompt with dynamic DB equity & holdings."""
    blocked = sorted(set(BLOCKED_BASE) | set(current_holdings) | set(extra_blocked or []))
    max_loss = round(equity_usd * MAX_LOSS_PER_TRADE_PCT, 2)
    holdings_str = ", ".join(current_holdings) if current_holdings else "None"
    blocked_str = ", ".join(blocked)
    context_block = ""
    if skill_outputs:
        snippets = [f"### {k}\n{v[:2500]}" for k, v in skill_outputs.items() if v]
        if snippets:
            context_block = "\n\nLIVE SKILL SCRIPT OUTPUTS:\n" + "\n\n".join(snippets)

    return f"""Use the trader skills data provided below (trader-copycat, trader-news, trader-pelosi,
trader-analyst, trader-screener, trader-budget, trader-risk, trader-alerts, trader-broker)
to build a shortlist of NASDAQ-listed stocks to buy at the next US market open, with
stop-loss and take-profit levels for each.

MY SETUP
- Budget: ${equity_usd:,.2f} USD. Cash buffer: 15%. Max per position: 15%. Max positions: 5.
- Max loss per trade: 1.0% (${max_loss:,.2f}).
- Horizon: Swing (5-20 trading days).
- Long only. No options, margin, shorting or leverage. NASDAQ-listed tickers only.
- Paper trading mode. Do NOT call any brokerage tool directly; output structured READY tickets.
- Blocked tickers: {blocked_str}, OTC/penny stocks (<$5 or <500k avg volume), SPACs.
- Current holdings: {holdings_str}.

RULES
- Primary selection: pick the top 3-5 NASDAQ stocks from `nasdaq-live-market-data` where `>sma50` is True, 6m/12m momentum is positive, `max_sh_1pct_risk > 0`, and no disqualifying news/earnings catalyst appears in `trader-news-72h`.
- Use `trader-analyst-xbrl`, `trader-copycat-berkshire`, and `trader-pelosi-index` as supporting filters/boosters when present; if any optional script output is unavailable, still select the strongest verified candidates from `nasdaq-live-market-data` and note the unverified source in `thesis`.
- Use the exact `close`, `suggested_stop`, `tp1_1.5R`, `tp2_2R`, `atr14`, and `max_sh_1pct_risk` from `nasdaq-live-market-data` (do not invent prices).
- Output a valid ```json``` block containing {{"tickets": [{{ "ticker": "...", "thesis": "...", "entry_price": 0.0, "shares": 0, "stop_price": 0.0, "take_profit_1": 0.0, "take_profit_2": 0.0, "atr14": 0.0, "risk_check": "PASS", "ticket_status": "READY", "next_earnings_date": "YYYY-MM-DD or null" }}]}} followed by the summary markdown table.
- Return {{"tickets": []}} ONLY if zero candidates in `nasdaq-live-market-data` have `>sma50 == True` and positive momentum.{context_block}
"""


def _run_skill_script(rel_path: str, args: list[str], timeout: int = 25) -> str:
    """Safely invoke a vendored trader-skill Python script; returns stdout or error note."""
    script = VENDOR_DIR / rel_path
    if not script.exists():
        return f"[missing script: {rel_path}]"
    try:
        proc = subprocess.run(
            [sys.executable, str(script), *args],
            capture_output=True, text=True, timeout=timeout, cwd=str(script.parent),
        )
        return (proc.stdout or proc.stderr or "").strip()[:3000]
    except Exception as exc:
        return f"[script error {rel_path}: {type(exc).__name__}]"


NASDAQ_LIQUID_POOL = [
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "AVGO", "COST",
    "NFLX", "AMD", "QCOM", "ADBE", "INTU", "AMAT", "LRCX", "KLAC",
]


def _build_nasdaq_market_snapshot(
    equity_usd: float, excluded: set[str], ibkr_client=None
) -> tuple[str, list[str]]:
    """Fetch live daily OHLCV (IBKR primary to avoid yfinance 429s, yfinance fallback) and compute ATR14/SMA50/swing low."""
    from strategy.data_layer import fetch_ohlcv
    from strategy.exit_engine import _compute_atr

    lines = ["ticker | close | sma50 | >sma50 | atr14 | swing_low_10d | ret_6m | ret_12m | suggested_stop | tp1_1.5R | tp2_2R | max_sh_1pct_risk"]
    passing_syms: list[str] = []
    max_loss = equity_usd * MAX_LOSS_PER_TRADE_PCT
    max_pos = equity_usd * MAX_POSITION_PCT
    ib_connected = bool(ibkr_client and getattr(ibkr_client, "ib", None) and ibkr_client.ib.isConnected())

    for sym in NASDAQ_LIQUID_POOL:
        if sym in excluded or sym in BLOCKED_BASE:
            continue
        try:
            df = None
            if ib_connected:
                df = ibkr_client.get_historical_daily_bars(sym, lookback_days=260)
            if df is None or len(df) < 60:
                df = fetch_ohlcv(sym, period="1y")
            if df is None or len(df) < 60:
                continue
            closes = df["Close"]
            px = float(closes.iloc[-1])
            avg_vol = float(df["Volume"].iloc[-20:].mean()) if "Volume" in df.columns else 1_000_000.0
            if px < 5.0 or (avg_vol > 0 and avg_vol < 500_000):
                continue
            sma50 = float(closes.iloc[-50:].mean())
            atr14 = _compute_atr(df, 14) or round(px * 0.025, 4)
            swing_low = float(df["Low"].iloc[-10:].min())
            r6 = (px / float(closes.iloc[-min(126, len(closes) - 1)]) - 1.0) * 100.0
            r12 = (px / float(closes.iloc[0]) - 1.0) * 100.0
            stop = round(max(px - 2.0 * atr14, swing_low * 0.995), 2)
            if stop >= px or stop <= 0:
                stop = round(px - 2.0 * atr14, 2)
            risk = max(0.01, px - stop)
            tp1 = round(px + 1.5 * risk, 2)
            tp2 = round(px + 2.0 * risk, 2)
            sh = min(int(max_loss // risk), int(max_pos // px))
            above = px > sma50
            if above and sh > 0:
                passing_syms.append(sym)
            lines.append(
                f"{sym} | {px:.2f} | {sma50:.2f} | {above} | {atr14:.2f} | {swing_low:.2f} | "
                f"{r6:+.1f}% | {r12:+.1f}% | {stop:.2f} | {tp1:.2f} | {tp2:.2f} | {sh}"
            )
        except Exception:
            continue
    return "\n".join(lines), passing_syms


SEC_UA = "BlitzTrader research@blitz-trader.com"


def collect_trader_skill_context(
    equity_usd: float = 50_000.0, excluded: Optional[set[str]] = None, ibkr_client=None
) -> dict[str, str]:
    """Run vendored trader-skill scripts (correct subcommands + SEC UA) + live IBKR NASDAQ snapshot."""
    market_table, passing = _build_nasdaq_market_snapshot(equity_usd, excluded or set(), ibkr_client=ibkr_client)
    top_syms = passing[:8]
    ctx = {
        "trader-alerts-clock": _run_skill_script("trader-alerts/alerts.py", ["clock"]),
        "nasdaq-live-market-data": market_table,
        "trader-pelosi-index": _run_skill_script("trader-pelosi/ptr.py", ["index"], timeout=20),
        "trader-copycat-berkshire": _run_skill_script(
            "trader-copycat/edgar13f.py", ["diff", "Berkshire Hathaway", "--user-agent", SEC_UA], timeout=20
        ),
    }
    if top_syms:
        ctx["trader-news-72h"] = _run_skill_script(
            "trader-news/news.py", ["--tickers", *top_syms, "--hours", "72", "--no-sec"], timeout=25
        )
        ctx["trader-analyst-xbrl"] = _run_skill_script(
            "trader-analyst/facts.py", [*top_syms[:5], "--no-filings", "--user-agent", SEC_UA], timeout=25
        )
    return ctx


def call_gemini_weekly_scan(prompt: str, model_name: str = "gemini-2.5-flash") -> str:
    """Invoke Gemini using the existing GEMINI_API_KEY (free/existing tier, no new paid key)."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY not configured for weekly trader-skill scan")
    import requests
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
    resp = requests.post(
        url,
        params={"key": api_key},
        json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.1}},
        timeout=90,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["candidates"][0]["content"]["parts"][0]["text"]


def parse_scan_tickets(raw_text: str) -> list[dict]:
    """Extract validated READY + PASS tickets from the LLM JSON block."""
    if not raw_text:
        return []
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw_text, re.DOTALL)
    blob = m.group(1) if m else raw_text.strip()
    try:
        parsed = json.loads(blob)
    except Exception:
        return []
    raw_tickets = parsed.get("tickets") if isinstance(parsed, dict) else None
    if not isinstance(raw_tickets, list):
        return []

    valid = []
    for t in raw_tickets:
        if not isinstance(t, dict):
            continue
        if str(t.get("risk_check", "")).upper() != "PASS":
            continue
        if str(t.get("ticket_status", "")).upper() != "READY":
            continue
        ticker = str(t.get("ticker", "")).upper().strip()
        entry = float(t.get("entry_price") or 0.0)
        stop = float(t.get("stop_price") or 0.0)
        tp1 = float(t.get("take_profit_1") or 0.0)
        tp2 = float(t.get("take_profit_2") or 0.0)
        shares = int(t.get("shares") or 0)
        if not ticker or ticker in BLOCKED_BASE or entry <= 5.0 or stop <= 0 or stop >= entry or shares <= 0:
            continue
        risk = entry - stop
        if tp2 > 0 and (tp2 - entry) / risk < 1.95:
            continue
        valid.append({
            "ticker": ticker,
            "thesis": str(t.get("thesis") or "trader-skill weekly pick")[:300],
            "entry_price": round(entry, 2),
            "stop_price": round(stop, 2),
            "take_profit_1": round(tp1 if tp1 > entry else compute_partial_target(entry, stop), 2),
            "take_profit_2": round(tp2 if tp2 > entry else round(entry + 2.0 * risk, 2), 2),
            "atr14": float(t.get("atr14") or round(risk / 2.0, 4)),
            "shares": shares,
            "next_earnings_date": t.get("next_earnings_date"),
        })
    return valid


def _load_json(db: Session, key: str, default):
    raw = get_setting(db, key, None)
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _save_json(db: Session, key: str, val) -> None:
    set_setting(db, key, json.dumps(val, default=str))


def execute_weekly_tickets(
    db: Session,
    client,
    tickets: list[dict],
    as_of: date,
) -> dict:
    """
    Size-verify and automatically submit READY/PASS tickets to IBKR paper account under
    `strategy_id="trader_skill_weekly"`. Idempotent per `(strategy_id, ticker, iso_week, BUY)`.
    """
    acct = compute_virtual_account(db, STRATEGY_TRADER_SKILL)
    equity = acct["net_liq_usd"]
    avail_cash = max(0.0, acct["cash_usd"] - equity * CASH_BUFFER_PCT)
    held_tickers = {p["ticker"] for p in acct["positions"]}
    slots_left = max(0, MAX_POSITIONS - len(held_tickers))

    executed_keys: list[str] = _load_json(db, WEEKLY_EXEC_KEYS_SETTING, [])
    week_id = f"{as_of.isocalendar().year}-W{as_of.isocalendar().week:02d}"
    orders = []

    for tk in tickets:
        if slots_left <= 0:
            break
        sym = tk["ticker"]
        if sym in held_tickers:
            continue
        ikey = f"{STRATEGY_TRADER_SKILL}:{sym}:{week_id}:BUY"
        if ikey in executed_keys:
            orders.append({"ticker": sym, "status": "skipped_idempotent", "key": ikey})
            continue

        entry = tk["entry_price"]
        stop = tk["stop_price"]
        risk_per_sh = entry - stop
        if risk_per_sh <= 0:
            continue

        # Enforce hard sizing caps: 1% max loss, 15% max position, available cash above 15% buffer
        max_sh_risk = int(math.floor((equity * MAX_LOSS_PER_TRADE_PCT) / risk_per_sh))
        max_sh_cap = int(math.floor((equity * MAX_POSITION_PCT) / entry))
        max_sh_cash = int(math.floor(avail_cash / entry))
        qty = min(tk["shares"], max_sh_risk, max_sh_cap, max_sh_cash)
        if qty <= 0:
            orders.append({"ticker": sym, "status": "skipped_sizing", "reason": "qty <= 0 after risk/cash caps"})
            continue

        limit_px = round(entry * 1.003, 2)
        res = client.place_limit_buy_with_stop_order(sym, qty, limit_px, stop)
        if res.get("success"):
            executed_keys.append(ikey)
            fill_px = float(res.get("price") or entry)
            fees = float(res.get("fees") or 0.0)
            avail_cash -= fill_px * qty + fees
            held_tickers.add(sym)
            slots_left -= 1
            db.add(Trade(
                ticker=sym,
                strategy_id=STRATEGY_TRADER_SKILL,
                strategy_engine="momentum",
                shares=qty,
                buy_price=fill_px,
                buy_time=datetime.now(timezone.utc),
                status="open",
                mode="paper",
                fees=fees,
                order_id=str(res.get("order_id") or ""),
                stop_price=stop,
                stop_order_id=str(res.get("stop_order_id") or ""),
                partial_target_price=tk["take_profit_1"],
                take_profit_price=tk["take_profit_1"],
                take_profit_2_price=tk["take_profit_2"],
                atr_at_entry=tk["atr14"],
                ai_reason=tk["thesis"],
            ))
            db.commit()
        orders.append({"ticker": sym, "shares": qty, "entry": limit_px, "stop": stop, "tp1": tk["take_profit_1"], "tp2": tk["take_profit_2"], "result": res})

    _save_json(db, WEEKLY_EXEC_KEYS_SETTING, executed_keys[-500:])
    log_entry = {"as_of": as_of.isoformat(), "week": week_id, "equity_usd": equity, "orders": orders}
    hist = _load_json(db, WEEKLY_SCAN_LOG_SETTING, [])
    hist.append(log_entry)
    _save_json(db, WEEKLY_SCAN_LOG_SETTING, hist[-30:])
    log_event(db, "buy", f"[trader_skill_weekly] Weekly scan executed: {len(orders)} ticket(s) processed.")
    return log_entry


def run_weekly_scan_and_execute(
    db: Session,
    client,
    as_of: Optional[date] = None,
    llm_fn: Optional[Callable[[str], str]] = None,
    skill_ctx_fn: Optional[Callable[[], dict[str, str]]] = None,
) -> dict:
    """Orchestrate the Monday pre-open trader-skill scan + automatic paper order submission."""
    as_of = as_of or datetime.now(timezone.utc).date()
    acct = compute_virtual_account(db, STRATEGY_TRADER_SKILL)
    held = [p["ticker"] for p in acct["positions"]]
    if skill_ctx_fn is not None:
        ctx = skill_ctx_fn()
    else:
        ctx = collect_trader_skill_context(equity_usd=acct["net_liq_usd"], excluded=set(held), ibkr_client=client)
    prompt = build_weekly_scan_prompt(acct["net_liq_usd"], held, skill_outputs=ctx)
    raw = (llm_fn or call_gemini_weekly_scan)(prompt)
    tickets = parse_scan_tickets(raw)
    snippet = (raw or "").replace("\n", " ")[:220]
    log_event(
        db,
        "scan",
        f"[trader_skill_weekly] Gemini scan returned {len(tickets)} valid READY/PASS ticket(s) "
        f"(raw {len(raw or '')} chars{': ' + snippet if not tickets else ''}).",
    )
    return execute_weekly_tickets(db, client, tickets, as_of=as_of)


# ---------------------------------------------------------------------------
# Restored 5-Minute Exit Monitor (scoped to `trader_skill_weekly`, 4 caveats fixed)
# ---------------------------------------------------------------------------

def liquidate_strategy_positions(db: Session, client, strategy_id: str, reason: str = "derisk_level_3_flatten") -> list[dict]:
    """Caveat #4 fix: flatten ONLY `strategy_id`'s open paper positions (shared-ticker safe)."""
    open_trades = (
        db.query(Trade)
        .filter(Trade.mode == "paper", Trade.strategy_id == strategy_id, Trade.status.in_(["open", "sold_half"]))
        .all()
    )
    results = []
    for t in open_trades:
        cancel_strategy_stop_order(db, client, t)
        sh = int(round(float(t.shares or 0)))
        if sh <= 0:
            continue
        res = client.place_sell_order(t.ticker, sh)
        if res.get("success"):
            px = float(res.get("price") or t.buy_price or 0.0)
            fees = float(res.get("fees") or 0.0)
            partial = float(t.realised_partial_pnl or 0.0)
            t.sell_price = px
            t.sell_time = datetime.now(timezone.utc)
            t.status = "closed"
            t.pnl = round((px - (t.buy_price or 0.0)) * sh + partial - fees, 2)
            t.fees = round((t.fees or 0.0) + fees, 4)
            db.commit()
        results.append({"ticker": t.ticker, "shares": sh, "reason": reason, "result": res})
    return results


def _queue_pending_exit(
    db: Session, trade: Trade, reason: str, details: str, shares: float, scheduled_for_next_open: bool = False
) -> PendingExitIntent:
    existing = (
        db.query(PendingExitIntent)
        .filter(
            PendingExitIntent.trade_id == trade.id,
            PendingExitIntent.status.in_(["pending", "submitted"]),
        )
        .first()
    )
    if existing:
        return existing
    intent = PendingExitIntent(
        trade_id=trade.id,
        strategy_id=trade.strategy_id,
        ticker=trade.ticker,
        reason=reason[:50],
        details=details,
        shares=shares,
        scheduled_for_next_open=scheduled_for_next_open,
        status="pending",
    )
    db.add(intent)
    db.commit()
    db.refresh(intent)
    return intent


def run_exit_monitor_cycle(
    db: Session,
    client,
    live_prices: dict[str, float],
    spy_df=None,
    market_open: bool = True,
    now_date: Optional[date] = None,
    eval_fn: Optional[Callable] = None,
) -> list[dict]:
    """
    Fixed 5-minute exit monitor for `trader_skill_weekly`:
      - Runs regardless of circuit breakers / De-Risk level (skips only if trader_enabled != 'true').
      - Caveat #1 fixed: `urgency == "next_open"` queues PendingExitIntent(scheduled_for_next_open=True)
        and waits until a subsequent session (`intent.created_at.date() < now_date`) to execute.
      - Caveat #2 fixed: 1.5R partial preserves >= entry * 1.002 stop cushion (handled in exit_engine.py).
      - Caveat #3 fixed: `partial_exit` gates on `market_open` and uses marketable limit sell.
      - Caveat #4 fixed: shared-ticker-safe stop cancel + proper `liquidate_strategy_positions`.
    """
    if get_setting(db, "trader_enabled", "true").lower() != "true":
        return []

    today = now_date or datetime.now(timezone.utc).date()
    open_trades = (
        db.query(Trade)
        .filter(
            Trade.mode == "paper",
            Trade.strategy_id == STRATEGY_TRADER_SKILL,
            Trade.status.in_(["open", "sold_half"]),
        )
        .all()
    )
    if not open_trades:
        return []

    spy_alert, spy_reason = check_market_linked_exit_trigger(spy_df)
    actions = []

    for trade in open_trades:
        db.refresh(trade)
        if trade.status not in ("open", "sold_half"):
            continue
        cur_px = float(live_prices.get(trade.ticker) or 0.0)
        sh = int(round(float(trade.shares or 0)))
        if cur_px <= 0 or sh <= 0:
            continue

        # Check existing PendingExitIntent
        intent = (
            db.query(PendingExitIntent)
            .filter(PendingExitIntent.trade_id == trade.id, PendingExitIntent.status == "pending")
            .first()
        )
        if intent is not None:
            # Caveat #1: if scheduled for next open and still same session day, wait until tomorrow's open
            if intent.scheduled_for_next_open and intent.created_at and intent.created_at.date() >= today:
                actions.append({"ticker": trade.ticker, "action": "deferred_next_open", "reason": intent.reason})
                continue
            if not market_open:
                actions.append({"ticker": trade.ticker, "action": "waiting_market_open", "reason": intent.reason})
                continue
            # Execute queued exit
            res = _execute_full_exit(db, client, trade, sh, cur_px, intent)
            actions.append({"ticker": trade.ticker, "action": "full_exit", "reason": intent.reason, "result": res})
            continue

        # Market-linked stop tightening
        if market_open and spy_alert and trade.atr_at_entry and trade.atr_at_entry > 0:
            proposed = round(cur_px - 1.0 * float(trade.atr_at_entry), 2)
            cur_stop = float(trade.stop_price or 0.0)
            if proposed > cur_stop:
                trade.stop_price = proposed
                if trade.stop_order_id:
                    client.modify_stop_order(trade.ticker, str(trade.stop_order_id), proposed, sh)
                db.commit()
                log_event(db, "risk", f"[ExitMonitor] Market-linked tightening ({spy_reason}): {trade.ticker} stop -> ${proposed:.2f}")

        # Evaluate exit rules
        if eval_fn is not None:
            sig = eval_fn(trade, cur_px, sh)
        elif (trade.strategy_engine or "momentum") == "mean_reversion":
            sig = check_mean_reversion_exit(trade, cur_px, sh)
        else:
            acct_eq = compute_virtual_account(db, STRATEGY_TRADER_SKILL, live_prices=live_prices)["net_liq_usd"]
            sig = check_exit_conditions(trade, cur_px, sh, acct_eq)

        # Dispatch
        if sig.action == "hold":
            if sig.new_stop_price and sig.new_stop_price > float(trade.stop_price or 0.0):
                trade.stop_price = sig.new_stop_price
                if sig.reason == "breakeven_update":
                    trade.breakeven_moved = True
                elif sig.reason == "trail_update":
                    trade.trailing_stop_price = sig.new_stop_price
                if trade.stop_order_id:
                    client.modify_stop_order(trade.ticker, str(trade.stop_order_id), sig.new_stop_price, sh)
                db.commit()
                actions.append({"ticker": trade.ticker, "action": sig.reason, "new_stop": sig.new_stop_price})
            continue

        if sig.action == "partial_exit":
            # Caveat #3 fix: gate on market_open and use marketable limit sell
            if not market_open:
                actions.append({"ticker": trade.ticker, "action": "partial_deferred_closed", "reason": sig.reason})
                continue
            sell_qty = max(1, min(sh - 1, int(sig.shares_to_sell or max(1, sh // 2)))) if sh > 1 else 1
            limit_px = round(cur_px * (1.0 - EXIT_LIMIT_SLIPPAGE_PCT / 100.0), 2)
            res = client.place_sell_order(trade.ticker, sell_qty, limit_price=limit_px)
            if res.get("success"):
                fill_px = float(res.get("price") or cur_px)
                fees = float(res.get("fees") or 0.0)
                trade.realised_partial_pnl = round(
                    float(trade.realised_partial_pnl or 0.0) + (fill_px - (trade.buy_price or 0.0)) * sell_qty - fees, 2
                )
                trade.shares = sh - sell_qty
                trade.partial_sold = True
                trade.status = "sold_half" if trade.shares > 0 else "closed"
                if sig.new_stop_price and sig.new_stop_price > float(trade.stop_price or 0.0):
                    trade.stop_price = sig.new_stop_price
                if trade.shares > 0 and trade.stop_order_id:
                    client.modify_stop_order(trade.ticker, str(trade.stop_order_id), float(trade.stop_price), int(trade.shares))
                db.commit()
            actions.append({"ticker": trade.ticker, "action": "partial_exit", "shares": sell_qty, "limit_price": limit_px, "result": res})
            continue

        if sig.action == "full_exit":
            # Caveat #1 fix: honor urgency == "next_open"
            if sig.urgency == "next_open":
                _queue_pending_exit(db, trade, sig.reason, sig.details, sh, scheduled_for_next_open=True)
                actions.append({"ticker": trade.ticker, "action": "queued_next_open", "reason": sig.reason})
                continue
            if not market_open:
                _queue_pending_exit(db, trade, sig.reason, sig.details, sh, scheduled_for_next_open=False)
                actions.append({"ticker": trade.ticker, "action": "queued_market_closed", "reason": sig.reason})
                continue
            intent = _queue_pending_exit(db, trade, sig.reason, sig.details, sh, scheduled_for_next_open=False)
            res = _execute_full_exit(db, client, trade, sh, cur_px, intent)
            actions.append({"ticker": trade.ticker, "action": "full_exit", "reason": sig.reason, "result": res})

    return actions


def _execute_full_exit(db: Session, client, trade: Trade, shares: int, cur_px: float, intent: PendingExitIntent) -> dict:
    """Idempotent marketable-limit full exit with retry ladder and shared-ticker-safe stop cancel."""
    trade.status = "closing"
    db.commit()
    cancel_strategy_stop_order(db, client, trade)

    cushion = (EXIT_LIMIT_SLIPPAGE_PCT + intent.attempt_count * EXIT_RETRY_STEP_PCT) / 100.0
    limit_px = round(cur_px * (1.0 - cushion), 2)
    intent.attempt_count += 1
    intent.last_attempt_at = datetime.now(timezone.utc)

    res = client.place_sell_order(trade.ticker, shares, limit_price=limit_px)
    if res.get("success"):
        fill_px = float(res.get("price") or cur_px)
        fees = float(res.get("fees") or 0.0)
        partial = float(trade.realised_partial_pnl or 0.0)
        trade.sell_price = fill_px
        trade.sell_time = datetime.now(timezone.utc)
        trade.status = "closed"
        trade.pnl = round((fill_px - (trade.buy_price or 0.0)) * shares + partial - fees, 2)
        if trade.buy_price and shares:
            trade.pnl_pct = round((trade.pnl / (trade.buy_price * shares)) * 100.0, 2)
        trade.fees = round((trade.fees or 0.0) + fees, 4)
        intent.status = "filled"
        intent.order_id = str(res.get("order_id") or "")
        db.commit()
        return res

    # Revert status on rejection; alert after max retries
    trade.status = "sold_half" if trade.partial_sold else "open"
    intent.last_error = str(res.get("error") or "exit order rejected")
    if intent.attempt_count >= EXIT_MAX_RETRIES:
        intent.status = "failed"
        emit_alert(
            db,
            alert_key=f"exit_failed:{trade.id}",
            severity="critical",
            category="risk",
            title=f"Exit failed after {EXIT_MAX_RETRIES} retries: {trade.ticker}",
            message=intent.last_error,
            cooldown_minutes=0,
        )
    db.commit()
    return res
