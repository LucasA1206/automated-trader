"""
tauric_strategy.py — Strategy 2 (`tauric_agents`): Automated TradingAgents / tauric.ai bot.

Uses live Tauric REST API (`https://api.tauric.ai`, Bearer `TAURIC_API_KEY` from backend env only):
  * GET  /v1/account/usage
  * GET  /v1/securities/{symbol}/thesis       (1 data credit)
  * GET  /v1/securities/{symbol}/technicals   (1 data credit)
  * POST /v1/chat/completions                 (model="tauric", 10 cr/1k in, 50 cr/1k out)
  * POST /v1/research/runs                    (optional deep agentic research run)

Hard safeguards:
  * Sliding-window rate limiter capped at 20 req/min (well under 60 req/min API limit).
  * Persisted `TauricCreditLedger` tracking Data credits (3,000 cap) and AI credits (7,000 cap).
  * 90% hard credit circuit breaker: pauses new Tauric analysis calls and emits an alert when
    either pool reaches >= 90%, while NEVER blocking exits/stops on open positions.
  * Fully automated paper execution tagged with `strategy_id="tauric_agents"`, sized against
    Strategy 2's $50,000 USD virtual DB account (15% cash buffer, 15% max position, 2x ATR14 stop).
"""

from __future__ import annotations

import json
import logging
import math
import os
import re
import time
from collections import deque
from datetime import date, datetime, timezone
from typing import Callable, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_setting, log_event, set_setting
from models import TauricCreditLedger, Trade
from strategy.alerting import emit_alert
from strategy.paper_accounts import (
    STRATEGY_TAURIC,
    cancel_strategy_stop_order,
    compute_virtual_account,
)

logger = logging.getLogger(__name__)

TAURIC_BASE_URL = "https://api.tauric.ai"
DATA_CREDIT_CAP = 3_000.0
AI_CREDIT_CAP = 7_000.0
CREDIT_BREAKER_PCT = 0.90  # Hard pause at 90% of either pool
INPUT_CREDITS_PER_1K = 10.0
OUTPUT_CREDITS_PER_1K = 50.0
MAX_REQ_PER_MIN = 20       # Conservative pacing well below 60 req/min limit

DEFAULT_WATCHLIST = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META"]
CASH_BUFFER_PCT = 0.15
MAX_POSITION_PCT = 0.15
MIN_CONFIDENCE = 0.65
TAURIC_EXEC_KEYS_SETTING = "tauric_executed_keys_json"
TAURIC_RUN_LOG_SETTING = "tauric_run_log_json"


def estimate_ai_credits(input_tokens: int, output_tokens: int) -> float:
    return round((input_tokens / 1000.0) * INPUT_CREDITS_PER_1K + (output_tokens / 1000.0) * OUTPUT_CREDITS_PER_1K, 4)


def get_credit_usage(db: Session) -> dict:
    """Return cumulative Tauric Data & AI credit usage from `TauricCreditLedger`."""
    row = db.query(
        func.coalesce(func.sum(TauricCreditLedger.data_credits), 0.0),
        func.coalesce(func.sum(TauricCreditLedger.ai_credits), 0.0),
        func.coalesce(func.sum(TauricCreditLedger.input_tokens), 0),
        func.coalesce(func.sum(TauricCreditLedger.output_tokens), 0),
    ).first()
    data_used = float(row[0] or 0.0)
    ai_used = float(row[1] or 0.0)
    data_pct = round((data_used / DATA_CREDIT_CAP) * 100.0, 2)
    ai_pct = round((ai_used / AI_CREDIT_CAP) * 100.0, 2)
    breaker_tripped = (data_used >= DATA_CREDIT_CAP * CREDIT_BREAKER_PCT) or (ai_used >= AI_CREDIT_CAP * CREDIT_BREAKER_PCT)
    return {
        "data_credits_used": round(data_used, 2),
        "data_credits_cap": DATA_CREDIT_CAP,
        "data_credits_pct": data_pct,
        "ai_credits_used": round(ai_used, 2),
        "ai_credits_cap": AI_CREDIT_CAP,
        "ai_credits_pct": ai_pct,
        "input_tokens_total": int(row[2] or 0),
        "output_tokens_total": int(row[3] or 0),
        "breaker_tripped": breaker_tripped,
    }


def record_credit_usage(
    db: Session,
    endpoint: str,
    symbol: Optional[str] = None,
    data_credits: float = 0.0,
    input_tokens: int = 0,
    output_tokens: int = 0,
    status: str = "ok",
    run_date: Optional[date] = None,
) -> TauricCreditLedger:
    ai_cr = estimate_ai_credits(input_tokens, output_tokens)
    row = TauricCreditLedger(
        run_date=run_date or datetime.now(timezone.utc).date(),
        symbol=symbol,
        endpoint=endpoint,
        data_credits=data_credits,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        ai_credits=ai_cr,
        status=status,
    )
    db.add(row)
    db.commit()
    return row


class TauricClient:
    """Rate-limited, credit-aware REST client for https://api.tauric.ai."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        http_fn: Optional[Callable] = None,
        max_req_per_min: int = MAX_REQ_PER_MIN,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], None] = time.sleep,
    ):
        self._api_key = api_key if api_key is not None else os.getenv("TAURIC_API_KEY", "")
        self._http_fn = http_fn or self._default_http
        self._max_rpm = max_req_per_min
        self._clock = clock
        self._sleeper = sleeper
        self._timestamps: deque[float] = deque()

    def is_configured(self) -> bool:
        return bool(self._api_key)

    def _pace(self) -> None:
        now = self._clock()
        while self._timestamps and now - self._timestamps[0] >= 60.0:
            self._timestamps.popleft()
        if len(self._timestamps) >= self._max_rpm:
            wait = max(0.05, 60.0 - (now - self._timestamps[0]))
            self._sleeper(wait)
        self._timestamps.append(self._clock())

    @staticmethod
    def _default_http(method: str, url: str, headers: dict, json_body: Optional[dict] = None) -> tuple[int, dict]:
        import requests
        r = requests.request(method, url, headers=headers, json=json_body, timeout=45)
        try:
            body = r.json()
        except Exception:
            body = {"raw": r.text[:500]}
        return r.status_code, body

    def _request(self, method: str, path: str, json_body: Optional[dict] = None) -> tuple[int, dict]:
        if not self._api_key:
            raise RuntimeError("TAURIC_API_KEY is not configured")
        self._pace()
        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}
        status, body = self._http_fn(method, f"{TAURIC_BASE_URL}{path}", headers, json_body)
        if status == 429:
            self._sleeper(2.0)
            self._pace()
            status, body = self._http_fn(method, f"{TAURIC_BASE_URL}{path}", headers, json_body)
        return status, body

    def get_account_usage(self) -> Optional[dict]:
        status, body = self._request("GET", "/v1/account/usage")
        return body if 200 <= status < 300 else None

    def get_thesis(self, db: Session, symbol: str) -> Optional[dict]:
        status, body = self._request("GET", f"/v1/securities/{symbol}/thesis")
        if 200 <= status < 300:
            record_credit_usage(db, f"/v1/securities/{symbol}/thesis", symbol=symbol, data_credits=1.0)
            return body
        return None

    def get_technicals(self, db: Session, symbol: str) -> Optional[dict]:
        status, body = self._request("GET", f"/v1/securities/{symbol}/technicals")
        if 200 <= status < 300:
            record_credit_usage(db, f"/v1/securities/{symbol}/technicals", symbol=symbol, data_credits=1.0)
            return body
        return None

    def decide_trade(
        self,
        db: Session,
        symbol: str,
        thesis: Optional[dict],
        technicals: Optional[dict],
        currently_held: bool,
        local_tech: Optional[dict] = None,
    ) -> Optional[dict]:
        """Run a concise Tauric TradingAgents synthesis call (`model='tauric'`, max_tokens=280)."""
        prompt = (
            f"You are an active swing-trading committee (fundamentals, technicals, risk) managing a $50k paper portfolio. "
            f"Evaluate {symbol}. Currently held: {currently_held}. "
            f"Live IBKR technicals: {json.dumps(local_tech or {})}. "
            f"Tauric thesis: {json.dumps(thesis or {})[:1200]}. "
            f"Tauric technicals: {json.dumps(technicals or {})[:800]}. "
            "Decision rule: Output BUY (confidence 0.65-0.95) if trend/momentum (price > sma50 or positive 20d/60d trend) "
            "and thesis are constructive; SELL if held and trend/thesis deteriorated; HOLD only if clearly mixed or bearish while flat. "
            "Respond ONLY with valid JSON: "
            '{"action":"BUY|SELL|HOLD","confidence":0.0,"atr14":0.0,"price":0.0,"reasoning":"<=2 sentences"}'
        )
        payload = {
            "model": "tauric",
            "max_tokens": 280,
            "temperature": 0.1,
            "messages": [{"role": "user", "content": prompt}],
        }
        status, body = self._request("POST", "/v1/chat/completions", json_body=payload)
        if not (200 <= status < 300):
            logger.warning("[Tauric] chat/completions failed for %s: HTTP %s", symbol, status)
            return None
        usage = body.get("usage") or {}
        record_credit_usage(
            db,
            "/v1/chat/completions",
            symbol=symbol,
            input_tokens=int(usage.get("prompt_tokens") or 400),
            output_tokens=int(usage.get("completion_tokens") or 120),
        )
        content = ""
        choices = body.get("choices") or []
        if choices:
            content = str((choices[0].get("message") or {}).get("content") or "")
        return parse_tauric_decision(content)


def parse_tauric_decision(raw_text: str) -> Optional[dict]:
    if not raw_text:
        return None
    m = re.search(r"\{.*?\}", raw_text, re.DOTALL)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except Exception:
        return None
    action = str(d.get("action") or "HOLD").upper().strip()
    if action not in ("BUY", "SELL", "HOLD"):
        return None
    return {
        "action": action,
        "confidence": float(d.get("confidence") or 0.0),
        "atr14": float(d.get("atr14") or 0.0),
        "price": float(d.get("price") or 0.0),
        "reasoning": str(d.get("reasoning") or "Tauric multi-agent decision")[:300],
    }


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


def run_tauric_cycle(
    db: Session,
    ibkr_client,
    tauric_client: Optional[TauricClient] = None,
    watchlist: Optional[list[str]] = None,
    live_prices: Optional[dict[str, float]] = None,
    as_of: Optional[date] = None,
) -> dict:
    """
    Fully automated Strategy 2 (`tauric_agents`) cycle on paper IBKR:
      - Checks 90% credit circuit breaker before calling Tauric API.
      - Evaluates watchlist via Tauric thesis + technicals + `tauric` model decision.
      - Automatically places SELLs (shared-ticker safe) and BUYs (2x ATR14 GTC stop, 15% cap/buffer).
    """
    as_of = as_of or datetime.now(timezone.utc).date()
    tclient = tauric_client or TauricClient()
    if not tclient.is_configured():
        return {"status": "skipped", "reason": "TAURIC_API_KEY not configured"}

    usage = get_credit_usage(db)
    if usage["breaker_tripped"]:
        emit_alert(
            db,
            alert_key=f"tauric:credit_breaker:{as_of.isoformat()}",
            severity="critical",
            category="system",
            title="Tauric API credit circuit breaker tripped (>=90% used)",
            message=f"Data {usage['data_credits_pct']}% ({usage['data_credits_used']}/{DATA_CREDIT_CAP}), AI {usage['ai_credits_pct']}% ({usage['ai_credits_used']}/{AI_CREDIT_CAP}). New analyses paused.",
            details=usage,
            cooldown_minutes=1440,
        )
        return {"status": "paused_credit_limit", "usage": usage}

    acct = compute_virtual_account(db, STRATEGY_TAURIC, live_prices=live_prices)
    equity = acct["net_liq_usd"]
    avail_cash = max(0.0, acct["cash_usd"] - equity * CASH_BUFFER_PCT)
    held_map = {p["ticker"]: p for p in acct["positions"]}
    executed_keys: list[str] = _load_json(db, TAURIC_EXEC_KEYS_SETTING, [])
    symbols = list(watchlist or DEFAULT_WATCHLIST)
    orders = []
    decisions_log = []

    # Pre-populate live prices, SMA50, 20d/60d return, and ATR14 (IBKR primary to avoid yfinance 429s)
    resolved_prices: dict[str, float] = dict(live_prices or {})
    resolved_atr: dict[str, float] = {}
    local_tech_map: dict[str, dict] = {}
    ib_connected = bool(ibkr_client and getattr(ibkr_client, "ib", None) and ibkr_client.ib.isConnected())
    from strategy.data_layer import fetch_ohlcv
    from strategy.exit_engine import _compute_atr
    for s in symbols:
        df = None
        if ib_connected:
            try:
                df = ibkr_client.get_historical_daily_bars(s, lookback_days=120)
            except Exception:
                df = None
        if df is None and not resolved_prices.get(s):
            try:
                df = fetch_ohlcv(s, period="3mo")
            except Exception:
                df = None
        if df is not None and len(df) >= 20:
            closes = df["Close"]
            px_s = float(closes.iloc[-1])
            resolved_prices.setdefault(s, px_s)
            a = _compute_atr(df, 14)
            if a:
                resolved_atr[s] = a
            sma50 = float(closes.iloc[-50:].mean()) if len(closes) >= 50 else float(closes.mean())
            r20 = round((px_s / float(closes.iloc[-20]) - 1.0) * 100.0, 2)
            r60 = round((px_s / float(closes.iloc[-min(60, len(closes) - 1)]) - 1.0) * 100.0, 2)
            local_tech_map[s] = {"close": round(px_s, 2), "sma50": round(sma50, 2), "above_sma50": px_s > sma50, "ret_20d_pct": r20, "ret_60d_pct": r60, "atr14": round(a or 0.0, 2)}

    for sym in symbols:
        # Re-check 90% breaker before every symbol
        if get_credit_usage(db)["breaker_tripped"]:
            orders.append({"ticker": sym, "status": "paused_credit_limit"})
            break

        thesis = tclient.get_thesis(db, sym)
        technicals = tclient.get_technicals(db, sym)
        decision = tclient.decide_trade(
            db, sym, thesis, technicals, currently_held=(sym in held_map), local_tech=local_tech_map.get(sym)
        )
        if not decision:
            decisions_log.append(f"{sym}: NO_DECISION")
            continue
        decisions_log.append(f"{sym}: {decision['action']} (conf={decision['confidence']:.2f} — {decision['reasoning'][:70]})")
        if decision["action"] == "HOLD":
            continue

        px = float(resolved_prices.get(sym) or decision.get("price") or 0.0)
        if decision["action"] == "SELL" and sym in held_map:
            ikey = f"{STRATEGY_TAURIC}:{sym}:{as_of.isoformat()}:SELL"
            if ikey in executed_keys:
                continue
            trade = (
                db.query(Trade)
                .filter(Trade.mode == "paper", Trade.strategy_id == STRATEGY_TAURIC, Trade.ticker == sym, Trade.status.in_(["open", "sold_half"]))
                .first()
            )
            if not trade:
                continue
            cancel_strategy_stop_order(db, ibkr_client, trade)
            sh = int(round(float(trade.shares or 0)))
            res = ibkr_client.place_sell_order(sym, sh)
            if res.get("success"):
                executed_keys.append(ikey)
                fill_px = float(res.get("price") or px or trade.buy_price or 0.0)
                fees = float(res.get("fees") or 0.0)
                trade.sell_price = fill_px
                trade.sell_time = datetime.now(timezone.utc)
                trade.status = "closed"
                trade.pnl = round((fill_px - (trade.buy_price or 0.0)) * sh - fees, 2)
                trade.fees = round((trade.fees or 0.0) + fees, 4)
                db.commit()
                avail_cash += fill_px * sh - fees
                held_map.pop(sym, None)
            orders.append({"ticker": sym, "side": "SELL", "shares": sh, "reasoning": decision["reasoning"], "result": res})

        elif decision["action"] == "BUY" and sym not in held_map and decision["confidence"] >= MIN_CONFIDENCE:
            if px <= 0:
                continue
            ikey = f"{STRATEGY_TAURIC}:{sym}:{as_of.isoformat()}:BUY"
            if ikey in executed_keys:
                continue
            atr14 = float(decision.get("atr14") or resolved_atr.get(sym) or round(px * 0.025, 4))
            stop = round(max(px * 0.85, px - 2.0 * atr14), 2)
            qty = int(math.floor(min(equity * MAX_POSITION_PCT, avail_cash) / px))
            if qty <= 0:
                continue
            limit_px = round(px * 1.003, 2)
            res = ibkr_client.place_limit_buy_with_stop_order(sym, qty, limit_px, stop)
            if res.get("success"):
                executed_keys.append(ikey)
                fill_px = float(res.get("price") or px)
                fees = float(res.get("fees") or 0.0)
                avail_cash -= fill_px * qty + fees
                db.add(Trade(
                    ticker=sym,
                    strategy_id=STRATEGY_TAURIC,
                    strategy_engine="tauric_agents",
                    shares=qty,
                    buy_price=fill_px,
                    buy_time=datetime.now(timezone.utc),
                    status="open",
                    mode="paper",
                    fees=fees,
                    order_id=str(res.get("order_id") or ""),
                    stop_price=stop,
                    stop_order_id=str(res.get("stop_order_id") or ""),
                    atr_at_entry=atr14,
                    ai_reason=f"[conf={decision['confidence']:.2f}] {decision['reasoning']}",
                ))
                db.commit()
                held_map[sym] = {"ticker": sym, "shares": qty}
            orders.append({"ticker": sym, "side": "BUY", "shares": qty, "stop": stop, "reasoning": decision["reasoning"], "result": res})

    _save_json(db, TAURIC_EXEC_KEYS_SETTING, executed_keys[-500:])
    final_usage = get_credit_usage(db)
    entry = {"as_of": as_of.isoformat(), "equity_usd": equity, "decisions": decisions_log, "orders": orders, "usage": final_usage}
    hist = _load_json(db, TAURIC_RUN_LOG_SETTING, [])
    hist.append(entry)
    _save_json(db, TAURIC_RUN_LOG_SETTING, hist[-30:])
    log_event(
        db,
        "buy",
        f"[tauric_agents] Cycle complete: {len(orders)} order(s), AI credits {final_usage['ai_credits_pct']}%. "
        f"Decisions: {', '.join(decisions_log)}",
    )
    return {"status": "executed", **entry}
