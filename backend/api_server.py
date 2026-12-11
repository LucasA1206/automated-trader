import os
import logging
import logging.config
import threading
import requests
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import FastAPI, Depends, HTTPException, BackgroundTasks, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import get_db, init_db, get_setting, set_setting, SessionLocal
from models import (
    Trade, SystemLog, Setting, AIPick, AccountSnapshot,
    ScanResult, TradeJournalEntry, WeeklyReport,
)
from scheduler import create_scheduler, get_next_job_times
from trader import IBKRClient
from auth import require_auth, require_admin, validate_credentials, resolve_login_mode, create_access_token, set_auth_cookie, clear_auth_cookie
from security import SecurityHeadersMiddleware, rate_limit_endpoint, get_client_ip
from pydantic import Field, validator
from jobs import start_persistent_keepalive, stop_persistent_keepalive

# ─── Logging ───────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

MARGIN_UPGRADE_THRESHOLD = 25_000.0

# ─── USD/AUD Exchange Rate Cache ───────────────────────────────────────────
_fx_lock = threading.Lock()
_fx_rate: float = 1.55          # sensible fallback (approx AUD/USD mid-2025)
_fx_fetched_at: datetime | None = None
_fx_stale: bool = True
_FX_CACHE_TTL = timedelta(hours=1)
_FX_API_URL = "https://api.frankfurter.app/latest?from=USD&to=AUD"


def _refresh_fx_rate() -> None:
    """
    Fetch the latest USD→AUD rate from Frankfurter (free, no API key).
    Updates the module-level cache in place. Thread-safe.
    Falls back gracefully — the last successful rate is kept if the fetch fails.
    """
    global _fx_rate, _fx_fetched_at, _fx_stale
    try:
        resp = requests.get(_FX_API_URL, timeout=8)
        resp.raise_for_status()
        data = resp.json()
        rate = float(data["rates"]["AUD"])
        with _fx_lock:
            _fx_rate = rate
            _fx_fetched_at = datetime.now(timezone.utc)
            _fx_stale = False
        logger.info(f"USD/AUD exchange rate updated: {rate:.4f}")
    except Exception as e:
        with _fx_lock:
            _fx_stale = True
        logger.warning(f"Failed to fetch USD/AUD rate: {e}. Using last cached value {_fx_rate:.4f}.")


def get_fx_rate() -> dict:
    """
    Return the current exchange rate info, refreshing if the cache is > 1 hour old.
    Returns { rate, fetched_at (ISO string or None), stale, age_minutes }.
    """
    global _fx_rate, _fx_fetched_at, _fx_stale

    with _fx_lock:
        needs_refresh = (
            _fx_fetched_at is None
            or (datetime.now(timezone.utc) - _fx_fetched_at) > _FX_CACHE_TTL
        )

    if needs_refresh:
        _refresh_fx_rate()

    with _fx_lock:
        rate = _fx_rate
        fetched_at = _fx_fetched_at
        stale = _fx_stale

    age_minutes: float | None = None
    if fetched_at:
        age_seconds = (datetime.now(timezone.utc) - fetched_at).total_seconds()
        age_minutes = round(age_seconds / 60, 1)

    return {
        "rate": round(rate, 4),
        "fetched_at": fetched_at.isoformat() if fetched_at else None,
        "stale": stale,
        "age_minutes": age_minutes,
    }


# ─── Scheduler (global) ───────────────────────────────────────────────────
scheduler = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global scheduler
    logger.info("🚀 Blitz Trader API starting up...")
    init_db()
    scheduler = create_scheduler()
    scheduler.start()
    logger.info("✅ Scheduler started.")

    # Warm up the exchange rate cache at startup
    import threading as _threading
    _threading.Thread(target=_refresh_fx_rate, daemon=True, name="fx-warmup").start()

    # Start a persistent IBKR connection that keeps the gateway alive between jobs.
    db = SessionLocal()
    trading_mode = get_setting(db, "trading_mode", "paper")
    db.close()
    import threading
    threading.Thread(
        target=start_persistent_keepalive,
        args=(trading_mode,),
        daemon=True,
        name="ibkr-startup-keepalive",
    ).start()

    yield

    stop_persistent_keepalive()
    if scheduler and scheduler.running:
        scheduler.shutdown(wait=False)
    logger.info("🛑 Blitz Trader API shut down.")


# ─── App ───────────────────────────────────────────────────────────────────
app = FastAPI(
    title="Blitz Trader API",
    version="2.0.0",
    lifespan=lifespan,
)

# ── CORS ── Read ALLOWED_ORIGINS from env var for production security.
# Set ALLOWED_ORIGINS=https://your-frontend.vercel.app in Railway env vars.
# Falls back to wildcard "*" in dev/local when the env var is not set.
_raw_origins = os.getenv("ALLOWED_ORIGINS", "")
ALLOWED_ORIGINS: list[str] = (
    [o.strip() for o in _raw_origins.split(",") if o.strip()]
    if _raw_origins else ["*"]
)

# Add defense-in-depth Security Headers
app.add_middleware(SecurityHeadersMiddleware)

# Strict CORS: never permit wildcard with credentials
is_production = os.getenv("ENVIRONMENT", "production").lower() == "production"
if "*" in ALLOWED_ORIGINS:
    if is_production:
        logger.warning("[Security] Wildcard '*' in ALLOWED_ORIGINS with credentials is invalid/unsafe in production. Restricting.")
        effective_origins = ["https://www.blitz-trader.com"]
    else:
        effective_origins = ["http://localhost:3000", "http://127.0.0.1:3000"]
else:
    effective_origins = ALLOWED_ORIGINS

app.add_middleware(
    CORSMiddleware,
    allow_origins=effective_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "Origin", "X-Requested-With"],
)


# ─── Pydantic schemas ──────────────────────────────────────────────────────
class LoginRequest(BaseModel):
    username: str
    password: str


class SettingUpdate(BaseModel):
    value: str


class SettingsBulkUpdate(BaseModel):
    trading_mode: Optional[str] = None
    paper_strategy: Optional[str] = None
    daily_budget_pct: Optional[str] = None
    max_positions: Optional[str] = None
    scan_enabled: Optional[str] = None
    account_type: Optional[str] = None
    trader_enabled: Optional[str] = None
    entry_macd_check: Optional[str] = None
    entry_min_rel_vol: Optional[str] = None
    entry_rsi_min: Optional[str] = None
    entry_rsi_max: Optional[str] = None
    entry_pullback_max_pct: Optional[str] = None
    entry_vwap_required: Optional[str] = None
    entry_adx_min: Optional[str] = None
    enable_mean_reversion: Optional[str] = None
    mean_reversion_allocation_pct: Optional[str] = None
    breakeven_r_multiple: Optional[str] = None
    gate_intraday_confirmation: Optional[str] = None
    gate_gap_down_veto: Optional[str] = None
    gate_exposure_tiers: Optional[str] = None
    gate_market_breadth: Optional[str] = None
    gate_sector_leadership: Optional[str] = None
    sizing_beta_aware: Optional[str] = None
    exit_market_linked: Optional[str] = None
    gate_earnings_density: Optional[str] = None
    active_strategy: Optional[str] = None
    live_trading_enabled: Optional[str] = None
    rebalance_auto_execute: Optional[str] = None


def _sync_strategy_settings(db: Session, account_type: str) -> None:
    """Keep derived strategy settings aligned with the selected strategy preset."""
    set_setting(db, "daily_budget_pct", "100")
    set_setting(db, "max_positions", "8")


def _normalize_account_type(value: str | None) -> str:
    if value in ("trading_cash", "investment_cash"):
        return value
    return "trading_cash"


def _normalize_paper_strategy(value: str | None, legacy_account_type: str | None = None) -> str:
    if value in ("cash", "margin"):
        return value
    if legacy_account_type == "margin":
        return "margin"
    return "cash"


def _build_margin_upgrade_alert(db: Session, trading_mode: str, account_type: str, net_liq: float) -> dict | None:
    """Return a one-time alert when a live cash account crosses $25k."""
    if trading_mode != "live" or account_type not in ("trading_cash", "investment_cash") or net_liq < MARGIN_UPGRADE_THRESHOLD:
        return None

    alerted = get_setting(db, "margin_upgrade_alerted", "false").lower() == "true"
    if alerted:
        return None

    set_setting(db, "margin_upgrade_alerted", "true")
    return {
        "type": "margin_upgrade",
        "threshold": MARGIN_UPGRADE_THRESHOLD,
        "message": (
            f"Net liquidation is now ${net_liq:,.2f}. "
            f"This IBKR account is cash-only, so the live bot stays on the Cash strategy. "
            f"Use Paper Mode to compare Cash vs Margin setups."
        ),
    }


# ─── Auth ─────────────────────────────────────────────────────────────────
@app.post(
    "/api/auth/login",
    dependencies=[Depends(rate_limit_endpoint(max_requests=5, window_seconds=60))],
)
def login(body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    """Validates admin credentials, issues HttpOnly cookie and Bearer access token."""
    client_ip = get_client_ip(request)
    is_valid, login_mode = resolve_login_mode(body.username, body.password)
    if not is_valid:
        # Audit log failed authentication attempt
        logger.warning("[SecurityAudit] Failed login attempt for user '%s' from IP %s", body.username, client_ip)
        try:
            db.add(SystemLog(
                timestamp=datetime.now(timezone.utc),
                level="WARNING",
                category="auth",
                message=f"🚨 Failed login attempt for user '{body.username}' from IP {client_ip}",
            ))
            db.commit()
        except Exception:
            pass

        raise HTTPException(
            status_code=401,
            detail="Invalid username or password",
        )

    current_mode = get_setting(db, "trading_mode", "paper")
    if login_mode in ("paper", "live") and login_mode != current_mode:
        set_setting(db, "trading_mode", login_mode)
        current_mode = login_mode
        try:
            db.add(SystemLog(
                timestamp=datetime.now(timezone.utc),
                level="INFO",
                category="auth",
                message=f"🔄 Dual-login switched trading mode to {login_mode.upper()} for user '{body.username}'.",
            ))
            db.commit()
        except Exception:
            pass
        import threading
        stop_persistent_keepalive()
        threading.Thread(
            target=start_persistent_keepalive,
            args=(login_mode,),
            daemon=True,
            name="ibkr-login-mode-keepalive",
        ).start()

    # Issue token and set hardened cookie
    token = create_access_token(body.username, role="admin")
    set_auth_cookie(response, token)

    logger.info("[SecurityAudit] Successful login for admin '%s' from IP %s", body.username, client_ip)
    try:
        db.add(SystemLog(
            timestamp=datetime.now(timezone.utc),
            level="INFO",
            category="auth",
            message=f"🔑 Admin user '{body.username}' logged in successfully from IP {client_ip}",
        ))
        db.commit()
    except Exception:
        pass

    return {
        "access_token": token,
        "token_type": "bearer",
        "role": "admin",
        "trading_mode": current_mode,
    }


@app.post("/api/auth/logout")
def logout(response: Response):
    """Clears session authentication cookie."""
    clear_auth_cookie(response)
    return {"status": "ok", "message": "Logged out successfully"}


# ─── Health (public — Railway health checks) ────────────────────────────────
@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "time": datetime.now(timezone.utc).isoformat(),
        "scheduler_running": scheduler.running if scheduler else False,
        "scheduled_jobs": get_next_job_times(scheduler) if scheduler else [],
    }


# ─── Exchange Rate ──────────────────────────────────────────────────────────
@app.get("/api/exchange-rate", dependencies=[Depends(require_auth)])
def exchange_rate():
    """
    Returns the current USD→AUD exchange rate.
    Fetches from Frankfurter API (free, no API key) and caches for up to 1 hour.
    If the API call fails, returns the last successful rate with stale=true.
    """
    return get_fx_rate()


# ─── Portfolio ─────────────────────────────────────────────────────────────
@app.get("/api/portfolio", dependencies=[Depends(require_auth)])
def get_portfolio(db: Session = Depends(get_db)):
    """Returns IBKR account summary + open positions + partial P&L data."""
    trading_mode = get_setting(db, "trading_mode", "paper")
    try:
        client = IBKRClient(trading_mode=trading_mode)
        connected = client.connect(retries=2, delay=3)
        if not connected:
            return {
                "connected": False,
                "mode": trading_mode,
                "positions": [],
                "account": {},
                "error": (
                    "Could not connect to IB Gateway. "
                    "If backend logs show 'error 2110', the IB Gateway container has lost "
                    "its upstream connection to IB servers — restart the ib-gateway service on Railway."
                ),
            }
        positions = client.get_positions()
        account = client.get_account_summary()
        raw_account_type = get_setting(db, "account_type", "trading_cash")
        account_type = _normalize_account_type(raw_account_type)
        paper_strategy = _normalize_paper_strategy(get_setting(db, "paper_strategy", None), raw_account_type)
        net_liq = account.get("NetLiquidation", 0)
        strategy_alert = _build_margin_upgrade_alert(db, trading_mode, account_type, net_liq)
        client.disconnect()

        # Enrich positions with realised_partial_pnl from the DB
        open_trades = db.query(Trade).filter(
            Trade.status.in_(["open", "sold_half"]),
            Trade.mode == trading_mode
        ).all()
        partial_by_ticker = {t.ticker: t.realised_partial_pnl or 0.0 for t in open_trades}
        status_by_ticker  = {t.ticker: t.status for t in open_trades}
        engine_by_ticker  = {t.ticker: getattr(t, "strategy_engine", "momentum") or "momentum" for t in open_trades}
        be_by_ticker      = {t.ticker: bool(getattr(t, "breakeven_moved", False)) for t in open_trades}

        for pos in positions:
            ticker = pos["ticker"]
            pos["realised_partial_pnl"] = round(partial_by_ticker.get(ticker, 0.0), 2)
            pos["trade_status"] = status_by_ticker.get(ticker, "open")
            pos["strategy_engine"] = engine_by_ticker.get(ticker, "momentum")
            pos["breakeven_moved"] = be_by_ticker.get(ticker, False)

        return {
            "connected": True,
            "mode": trading_mode,
            "account_type": account_type,
            "paper_strategy": paper_strategy,
            "positions": positions,
            "account": account,
            "strategy_alert": strategy_alert,
        }
    except Exception as e:
        logger.error(f"Portfolio fetch error: {e}")
        return {"connected": False, "mode": trading_mode, "positions": [], "account": {}, "error": str(e)}


# ─── Trades ────────────────────────────────────────────────────────────────
@app.get("/api/trades", dependencies=[Depends(require_auth)])
def get_trades(
    status: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    """Returns trade history, optionally filtered by status (open/closed/sold_half/error)."""
    trading_mode = get_setting(db, "trading_mode", "paper")
    query = db.query(Trade).filter(Trade.mode == trading_mode).order_by(Trade.buy_time.desc())
    if status:
        query = query.filter(Trade.status == status)
    total = query.count()
    trades = query.offset(offset).limit(limit).all()

    return {
        "total": total,
        "trades": [
            {
                "id": t.id,
                "ticker": t.ticker,
                "shares": t.shares,
                "buy_price": t.buy_price,
                "sell_price": t.sell_price,
                "buy_time": t.buy_time.isoformat() if t.buy_time else None,
                "sell_time": t.sell_time.isoformat() if t.sell_time else None,
                "status": t.status,
                "pnl": t.pnl,
                "pnl_pct": t.pnl_pct,
                "realised_partial_pnl": t.realised_partial_pnl or 0.0,
                "fees": t.fees or 0.0,
                "ai_reason": t.ai_reason,
                # Phase 5 Alpha & Confirmation Logging fields
                "spy_price_at_entry": t.spy_price_at_entry,
                "spy_price_at_exit": t.spy_price_at_exit,
                "beta_at_entry": t.beta_at_entry,
                "market_tier_at_entry": t.market_tier_at_entry or "A",
                "intraday_confirmed_at_entry": t.intraday_confirmed_at_entry,
                "breadth_at_entry": t.breadth_at_entry,
                "sector_rank_at_entry": t.sector_rank_at_entry,
                "spy_return_pct": t.spy_return_pct,
                "expected_return_pct": t.expected_return_pct,
                "alpha_pct": t.alpha_pct,
                "strategy_engine": getattr(t, "strategy_engine", "momentum") or "momentum",
                "breakeven_moved": bool(getattr(t, "breakeven_moved", False)),
            }
            for t in trades
        ],
    }


# (Legacy /api/ai-picks, /api/scan-history, /api/ai-analysis removed in V2 rebuild)

# ─── System Logs ───────────────────────────────────────────────────────────
@app.get("/api/logs", dependencies=[Depends(require_auth)])
def get_logs(
    category: Optional[str] = None,
    level: Optional[str] = None,
    limit: int = 200,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    """Returns system logs, newest first."""
    query = db.query(SystemLog).order_by(SystemLog.timestamp.desc())
    if category:
        query = query.filter(SystemLog.category == category)
    if level:
        query = query.filter(SystemLog.level == level)
    total = query.count()
    logs = query.offset(offset).limit(limit).all()

    return {
        "total": total,
        "logs": [
            {
                "id": l.id,
                "timestamp": l.timestamp.isoformat(),
                "level": l.level,
                "category": l.category,
                "message": l.message,
            }
            for l in logs
        ],
    }


# ─── Settings ──────────────────────────────────────────────────────────────
@app.get("/api/settings", dependencies=[Depends(require_auth)])
def get_settings(db: Session = Depends(get_db)):
    """Returns all operational settings."""
    settings = {s.key: s.value for s in db.query(Setting).all()}
    settings["account_type"] = _normalize_account_type(settings.get("account_type"))
    settings["paper_strategy"] = _normalize_paper_strategy(settings.get("paper_strategy"), settings.get("account_type"))
    if "live_trading_enabled" not in settings:
        settings["live_trading_enabled"] = "false"
    if "trading_mode" not in settings:
        settings["trading_mode"] = "paper"
    return settings


@app.put("/api/settings", dependencies=[Depends(require_admin)])
def update_settings(body: SettingsBulkUpdate, db: Session = Depends(get_db)):
    """Updates one or more settings."""
    updates = body.dict(exclude_none=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No settings provided")

    if "trading_mode" in updates and updates["trading_mode"] not in ("paper", "live"):
        raise HTTPException(status_code=400, detail="trading_mode must be 'paper' or 'live'")
    if "daily_budget_pct" in updates:
        pct = float(updates["daily_budget_pct"])
        if not (1 <= pct <= 100):
            raise HTTPException(status_code=400, detail="daily_budget_pct must be 1-100")
    if "account_type" in updates and updates["account_type"] not in ("trading_cash", "investment_cash", "cash"):
        raise HTTPException(status_code=400, detail="account_type must be 'trading_cash' or 'investment_cash'")
    if "paper_strategy" in updates and updates["paper_strategy"] not in ("cash", "margin"):
        raise HTTPException(status_code=400, detail="paper_strategy must be 'cash' or 'margin'")

    for key, value in updates.items():
        set_setting(db, key, str(value))

    if "paper_strategy" in updates:
        _sync_strategy_settings(db, updates["paper_strategy"])

    if "account_type" in updates:
        account_type = _normalize_account_type(updates["account_type"])
        if account_type == "trading_cash":
            set_setting(db, "margin_upgrade_alerted", "false")

    if "trading_mode" in updates:
        new_mode = updates["trading_mode"]
        db.add(SystemLog(
            timestamp=datetime.now(timezone.utc),
            level="INFO",
            category="system",
            message=f"Trading mode changed to: {new_mode.upper()} — restarting IBKR keepalive.",
        ))
        db.commit()

        import threading
        stop_persistent_keepalive()
        threading.Thread(
            target=start_persistent_keepalive,
            args=(new_mode,),
            daemon=True,
            name="ibkr-mode-switch-keepalive",
        ).start()
        logger.info("IBKR keepalive restarted for mode: %s", new_mode)

    return {"status": "updated", "settings": updates}


# ─── Kill Switch (Flatten & Halt) ─────────────────────────────────────────
class KillSwitchRequest(BaseModel):
    reason: str = "Manual emergency kill switch"


@app.post("/api/kill-switch", dependencies=[Depends(require_admin)])
def activate_kill_switch(body: KillSwitchRequest = KillSwitchRequest(), db: Session = Depends(get_db)):
    """Immediately cancel all open orders, liquidate all broker positions, and halt the bot."""
    from services.broker_actions import trigger_kill_switch
    trading_mode = get_setting(db, "trading_mode", "paper")
    client = IBKRClient(trading_mode=trading_mode)
    connected = client.connect(retries=2, delay=2)
    try:
        return trigger_kill_switch(db, client if connected else None, actor="admin", reason=body.reason)
    finally:
        if connected:
            client.disconnect()


@app.post("/api/kill-switch/reset", dependencies=[Depends(require_admin)])
def reset_kill_switch(db: Session = Depends(get_db)):
    """Re-enable automated trading after operator review of a kill switch or reconciliation halt."""
    from strategy.reconciliation import RECON_HALT_KEY
    set_setting(db, "kill_switch_halted", "false")
    set_setting(db, RECON_HALT_KEY, "false")
    set_setting(db, "trader_enabled", "true")
    db.add(SystemLog(
        timestamp=datetime.now(timezone.utc),
        level="WARNING",
        category="risk",
        message="Kill switch and reconciliation halt cleared by admin; automated trading re-enabled.",
    ))
    db.commit()
    return {"status": "ok", "trader_enabled": True, "kill_switch_halted": False}


# ─── P&L History ───────────────────────────────────────────────────────────

# Starting capital in AUD (A$7,900 deposited at account open)
STARTING_CAPITAL_AUD = 7_900.0


@app.get("/api/pnl-history", dependencies=[Depends(require_auth)])
def get_pnl_history(db: Session = Depends(get_db)):
    """
    Returns daily and cumulative P&L from either:
      1. AccountSnapshot records (preferred) — computes P&L from actual daily
         NetLiquidation movements, so the chart truly reflects account performance.
      2. DB closed-trade records (fallback) — used for days before snapshots
         started being collected.

    Cumulative P&L is always relative to the A$7,900 starting capital.
    The 'daily_pnl' field is that day's gain/loss only (not running total).
    The 'cumulative_pnl' field is the running sum from starting capital.
    """
    trading_mode = get_setting(db, "trading_mode", "paper")

    # ── 1. Snapshot-based data (preferred) ────────────────────────────────────
    snapshots = (
        db.query(AccountSnapshot)
        .order_by(AccountSnapshot.date.asc())
        .all()
    )

    # ── 2. Fallback: trade-based data for days without snapshots ───────────────
    closed_trades = (
        db.query(Trade)
        .filter(
            Trade.status == "closed",
            Trade.sell_time.isnot(None),
            Trade.pnl.isnot(None),
            Trade.mode == trading_mode,
        )
        .order_by(Trade.sell_time.asc())
        .all()
    )

    from collections import defaultdict
    daily_trade: dict[str, float] = defaultdict(float)
    daily_trade_cost: dict[str, float] = defaultdict(float)
    daily_trade_fees: dict[str, float] = defaultdict(float)
    for t in closed_trades:
        day = t.sell_time.strftime("%Y-%m-%d")
        daily_trade[day] += t.pnl
        daily_trade_fees[day] += (t.fees or 0.0)
        if t.buy_price is not None and t.shares is not None:
            daily_trade_cost[day] += (t.buy_price * t.shares)

    # Days covered by snapshots
    snapshot_dates = {str(s.date) for s in snapshots}

    # ── Build the chart data ───────────────────────────────────────────────────
    chart_data = []

    # --- Snapshot-based segment ---
    if snapshots:
        # The first snapshot IS the baseline — it represents the account value
        # at the start of tracking. Day-1 daily_pnl = 0 (no change yet).
        # Subsequent days show the delta vs the previous day's snapshot.
        # This avoids the phantom loss/gain from the AUD→USD conversion.
        first_net_liq = snapshots[0].net_liq_usd
        starting_capital_usd = first_net_liq  # Actual account value at tracking start

        prev_net_liq = first_net_liq
        cumulative = 0.0

        for snap in snapshots:
            day = str(snap.date)
            daily_pnl = snap.net_liq_usd - prev_net_liq
            cumulative += daily_pnl

            # Percentage calculations
            daily_pct = (daily_pnl / prev_net_liq * 100) if prev_net_liq > 0 else 0.0
            cumulative_pct = (cumulative / starting_capital_usd * 100) if starting_capital_usd > 0 else 0.0

            # Include fees from trade records for this day (if any)
            day_fees = daily_trade_fees.get(day, 0.0)

            chart_data.append({
                "date": day,
                "daily_pnl": round(daily_pnl, 2),
                "cumulative_pnl": round(cumulative, 2),
                "net_liq_usd": round(snap.net_liq_usd, 2),
                "daily_pct": round(daily_pct, 2),
                "cumulative_pct": round(cumulative_pct, 2),
                "daily_fees": round(day_fees, 2),
                "cumulative_fees": 0.0,  # not tracked cumulatively in snapshot mode
                "source": "snapshot",
            })

            prev_net_liq = snap.net_liq_usd

    # --- Trade-based fallback for days NOT covered by snapshots ---
    fallback_days = sorted(d for d in daily_trade.keys() if d not in snapshot_dates)
    if fallback_days:
        # Cumulative offset: if we have snapshot data, the fallback days are
        # all in the past (before snapshots started), so prepend them.
        # Compute their own running cumulative from zero (relative to position cost).
        fallback_cumulative = 0.0
        fallback_cumulative_cost = 0.0
        fallback_points = []
        for day in fallback_days:
            day_pnl = daily_trade[day]
            day_fees = daily_trade_fees[day]
            day_cost = daily_trade_cost[day]
            fallback_cumulative += day_pnl
            fallback_cumulative_cost += day_cost
            daily_pct = (day_pnl / day_cost * 100) if day_cost > 0 else 0.0
            cumulative_pct = (fallback_cumulative / fallback_cumulative_cost * 100) if fallback_cumulative_cost > 0 else 0.0
            fallback_points.append({
                "date": day,
                "daily_pnl": round(day_pnl, 2),
                "cumulative_pnl": round(fallback_cumulative, 2),
                "net_liq_usd": None,
                "daily_pct": round(daily_pct, 2),
                "cumulative_pct": round(cumulative_pct, 2),
                "daily_fees": round(day_fees, 2),
                "cumulative_fees": round(sum(daily_trade_fees[d] for d in fallback_days if d <= day), 2),
                "source": "trades",
            })

        # Prepend fallback points before snapshot points (they're older dates)
        chart_data = fallback_points + chart_data

    all_time_realized = round(sum(t.pnl for t in closed_trades), 2)
    all_time_fees = round(sum((t.fees or 0.0) for t in closed_trades), 2)

    winners = sum(1 for t in closed_trades if t.pnl and t.pnl > 0)
    losers  = sum(1 for t in closed_trades if t.pnl and t.pnl < 0)
    total_closed = len(closed_trades)

    return {
        "chart_data": chart_data,
        "all_time_realized_pnl": all_time_realized,
        "total_closed_trades": total_closed,
        "winning_trades": winners,
        "losing_trades": losers,
        "all_time_fees": all_time_fees,
        "has_snapshots": len(snapshots) > 0,
    }


@app.post("/api/trigger-snapshot", dependencies=[Depends(require_admin)])
def trigger_snapshot(background_tasks: BackgroundTasks):
    """Manually triggers a NetLiquidation snapshot (useful for testing or if the
    scheduled job was missed). Runs in the background."""
    from jobs import job_snapshot_net_liq
    background_tasks.add_task(job_snapshot_net_liq)
    return {"status": "triggered", "message": "NetLiq snapshot job started in background."}


@app.post("/api/reset-pnl-history", dependencies=[Depends(require_admin)])
def reset_pnl_history(db: Session = Depends(get_db), confirm: bool = False):
    """
    Deletes ALL AccountSnapshot records so the P&L chart can start fresh.

    Requires ?confirm=true as a query parameter to prevent accidental deletions.

    Use this when the existing snapshot history is incorrect or stale.
    After calling this endpoint, trigger a new snapshot via /api/trigger-snapshot
    to start tracking from the current account value.

    WARNING: This is irreversible. Old chart data will be lost.
    """
    if not confirm:
        raise HTTPException(
            status_code=400,
            detail="Pass ?confirm=true to confirm deletion of all P&L history. This is irreversible."
        )
    try:
        deleted_count = db.query(AccountSnapshot).delete()
        db.commit()
        db.add(SystemLog(
            timestamp=datetime.now(timezone.utc),
            level="INFO",
            category="system",
            message=f"🗑️ P&L history reset: deleted {deleted_count} account snapshot(s). "
                    f"Chart will start fresh from the next snapshot.",
        ))
        db.commit()
        logger.info("P&L history reset: deleted %d snapshots.", deleted_count)
        return {
            "status": "ok",
            "deleted_snapshots": deleted_count,
            "message": (
                f"Deleted {deleted_count} snapshot(s). "
                "Trigger a new snapshot via /api/trigger-snapshot to begin fresh tracking."
            ),
        }
    except Exception as e:
        logger.error("reset-pnl-history error: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


# ─── Alpha & Shadow Reporting Endpoints (Phase 5) ─────────────────────────

@app.get("/api/performance/alpha-analysis", dependencies=[Depends(require_auth)])
def get_alpha_analysis(db: Session = Depends(get_db)):
    """
    Returns strategy performance compared to broader market (SPY):
      - Strategy cumulative & average return
      - SPY benchmark return over the same trade holding periods
      - Expected return (Beta * SPY return)
      - Net Alpha (Actual Return - Expected Return)
      - Breakdown by market tier (Tier A vs Tier B)
      - Breakdown by sector
    """
    closed_trades = db.query(Trade).filter(
        Trade.status == "closed",
        Trade.pnl_pct.isnot(None),
    ).all()

    if not closed_trades:
        return {
            "total_trades": 0,
            "average_return_pct": 0.0,
            "average_spy_return_pct": 0.0,
            "average_alpha_pct": 0.0,
            "win_rate_pct": 0.0,
            "tier_breakdown": {},
            "trades": [],
        }

    trades_data = []
    total_ret = 0.0
    total_spy_ret = 0.0
    total_alpha = 0.0
    wins = 0

    tier_stats = {}

    for t in closed_trades:
        p_ret = float(t.pnl_pct or 0.0)
        s_ret = float(t.spy_return_pct or 0.0)
        exp_ret = float(t.expected_return_pct or s_ret)
        alpha = float(t.alpha_pct if t.alpha_pct is not None else (p_ret - exp_ret))
        tier = t.market_tier_at_entry or "A"

        total_ret += p_ret
        total_spy_ret += s_ret
        total_alpha += alpha
        if p_ret > 0:
            wins += 1

        if tier not in tier_stats:
            tier_stats[tier] = {"count": 0, "wins": 0, "total_return": 0.0, "total_alpha": 0.0}
        tier_stats[tier]["count"] += 1
        if p_ret > 0:
            tier_stats[tier]["wins"] += 1
        tier_stats[tier]["total_return"] += p_ret
        tier_stats[tier]["total_alpha"] += alpha

        trades_data.append({
            "id": t.id,
            "ticker": t.ticker,
            "tier": tier,
            "buy_time": t.buy_time.isoformat() if t.buy_time else None,
            "sell_time": t.sell_time.isoformat() if t.sell_time else None,
            "return_pct": round(p_ret, 2),
            "spy_return_pct": round(s_ret, 2),
            "expected_return_pct": round(exp_ret, 2),
            "alpha_pct": round(alpha, 2),
            "beta": t.beta_at_entry,
            "pnl": t.pnl,
        })

    n = len(closed_trades)
    tier_summary = {}
    for tier, s in tier_stats.items():
        cnt = s["count"]
        tier_summary[tier] = {
            "count": cnt,
            "win_rate_pct": round((s["wins"] / cnt * 100.0), 1) if cnt > 0 else 0.0,
            "average_return_pct": round(s["total_return"] / cnt, 2) if cnt > 0 else 0.0,
            "average_alpha_pct": round(s["total_alpha"] / cnt, 2) if cnt > 0 else 0.0,
        }

    return {
        "total_trades": n,
        "average_return_pct": round(total_ret / n, 2),
        "average_spy_return_pct": round(total_spy_ret / n, 2),
        "average_alpha_pct": round(total_alpha / n, 2),
        "win_rate_pct": round(wins / n * 100.0, 1),
        "tier_breakdown": tier_summary,
        "trades": trades_data[-50:],  # return most recent 50 trades
    }


# ─── Weekly Performance Reports Endpoints (Feature 2) ─────────────────────

@app.get("/api/monitoring/weekly-reports", dependencies=[Depends(require_auth)])
def get_weekly_reports(
    limit: int = Query(12, ge=1, le=52),
    db: Session = Depends(get_db),
):
    """Returns stored weekly performance reports (most recent first)."""
    import json as _json
    rows = (
        db.query(WeeklyReport)
        .order_by(WeeklyReport.period_end.desc(), WeeklyReport.id.desc())
        .limit(limit)
        .all()
    )
    reports = []
    for r in rows:
        try:
            payload = _json.loads(r.report_json or "{}")
        except Exception:
            payload = {}
        reports.append({
            "id": r.id,
            "period_start": r.period_start.isoformat() if r.period_start else None,
            "period_end": r.period_end.isoformat() if r.period_end else None,
            "total_trades": r.total_trades,
            "strategy_return_pct": r.strategy_return_pct,
            "spy_return_pct": r.spy_return_pct,
            "alpha_pct": r.alpha_pct,
            "derisk_level": r.derisk_level,
            "summary_text": r.summary_text,
            "report": payload,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        })
    return {"reports": reports}


@app.post("/api/monitoring/weekly-reports/generate", dependencies=[Depends(require_admin)])
def trigger_weekly_report(db: Session = Depends(get_db)):
    """Generate and persist a weekly performance report immediately (admin only)."""
    from strategy.weekly_report import generate_weekly_report
    report = generate_weekly_report(db, deliver_alert=True)
    return {"status": "ok", "report": report}


# ─── Dual Paper Strategy Testing Endpoints ($50,000 USD Virtual Equity Each) ─
@app.get("/api/paper/strategies", dependencies=[Depends(require_auth)])
def get_paper_strategies(db: Session = Depends(get_db)):
    """
    Returns DB-tracked virtual $50,000 USD accounts for BOTH paper strategies:
      1. `trader_skill_weekly` (jakeschincariol/trader-skill weekly scan + restored exit monitor)
      2. `tauric_agents`       (TauricResearch/TradingAgents via TAURIC_API_KEY + credit guard)
    Does NOT pull shared IBKR paper NetLiquidation.
    """
    import json as _json
    from models import StrategyAccountSnapshot
    from strategy.paper_accounts import (
        PAPER_STARTING_EQUITY_USD,
        PAPER_STRATEGIES,
        STRATEGY_TAURIC,
        STRATEGY_TRADER_SKILL,
        compute_virtual_account,
    )
    from strategy.tauric_strategy import TAURIC_RUN_LOG_SETTING, get_credit_usage
    from strategy.trader_skill_strategy import WEEKLY_SCAN_LOG_SETTING

    def _j(key, default):
        raw = get_setting(db, key, None)
        if not raw:
            return default
        try:
            return _json.loads(raw)
        except Exception:
            return default

    # Pull live prices for currently open paper tickers only (never IBKR NetLiquidation)
    live_prices: dict[str, float] = {}
    open_paper_tickers = {
        t.ticker
        for t in db.query(Trade)
        .filter(Trade.mode == "paper", Trade.strategy_id.in_(PAPER_STRATEGIES), Trade.status.in_(["open", "sold_half"]))
        .all()
    }
    if open_paper_tickers:
        try:
            from strategy.data_layer import fetch_ohlcv
            for sym in open_paper_tickers:
                df = fetch_ohlcv(sym, period="5d")
                if df is not None and not df.empty:
                    live_prices[sym] = float(df["Close"].iloc[-1])
        except Exception:
            pass

    strategies_payload = {}
    for sid in PAPER_STRATEGIES:
        acct = compute_virtual_account(db, sid, live_prices=live_prices, starting_equity_usd=PAPER_STARTING_EQUITY_USD)
        snaps = (
            db.query(StrategyAccountSnapshot)
            .filter(StrategyAccountSnapshot.mode == "paper", StrategyAccountSnapshot.strategy_id == sid)
            .order_by(StrategyAccountSnapshot.date.asc())
            .all()
        )
        recent_trades = (
            db.query(Trade)
            .filter(Trade.mode == "paper", Trade.strategy_id == sid)
            .order_by(Trade.id.desc())
            .limit(50)
            .all()
        )
        acct["equity_curve"] = [
            {"date": s.date.isoformat(), "net_liq_usd": s.net_liq_usd, "cash_usd": s.cash_usd}
            for s in snaps
        ]
        acct["trades"] = [
            {
                "id": t.id,
                "ticker": t.ticker,
                "shares": t.shares,
                "buy_price": t.buy_price,
                "sell_price": t.sell_price,
                "buy_time": t.buy_time.isoformat() if t.buy_time else None,
                "sell_time": t.sell_time.isoformat() if t.sell_time else None,
                "status": t.status,
                "pnl": t.pnl,
                "pnl_pct": t.pnl_pct,
                "fees": t.fees,
                "stop_price": t.stop_price,
                "take_profit_price": t.take_profit_price,
                "take_profit_2_price": t.take_profit_2_price,
                "ai_reason": t.ai_reason,
            }
            for t in recent_trades
        ]
        if sid == STRATEGY_TRADER_SKILL:
            acct["display_name"] = "Strategy 1: Trader-Skill Weekly"
            acct["schedule"] = "Weekly scan Mon 08:30 ET · 5-min exit monitor 09:00-15:55 ET"
            acct["run_log"] = list(reversed(_j(WEEKLY_SCAN_LOG_SETTING, [])[-10:]))
        elif sid == STRATEGY_TAURIC:
            acct["display_name"] = "Strategy 2: Tauric TradingAgents"
            acct["schedule"] = "Mon & Thu 09:45 ET · 90% credit circuit breaker"
            acct["run_log"] = list(reversed(_j(TAURIC_RUN_LOG_SETTING, [])[-10:]))
            acct["credits"] = get_credit_usage(db)
        strategies_payload[sid] = acct

    rate_info = get_fx_rate()
    return {
        "starting_equity_usd": PAPER_STARTING_EQUITY_USD,
        "trader_enabled": get_setting(db, "trader_enabled", "true").lower() == "true",
        "kill_switch_halted": get_setting(db, "kill_switch_halted", "false").lower() == "true",
        "usd_aud_rate": rate_info.get("rate"),
        "strategies": strategies_payload,
    }


@app.post("/api/paper/strategy/{strategy_id}/run", dependencies=[Depends(require_admin)])
def trigger_paper_strategy_run(strategy_id: str, background_tasks: BackgroundTasks):
    """Trigger an immediate paper run for `trader_skill_weekly` or `tauric_agents` (admin only)."""
    from jobs import job_tauric_agents_cycle, job_trader_skill_weekly_scan
    from strategy.paper_accounts import STRATEGY_TAURIC, STRATEGY_TRADER_SKILL

    if strategy_id == STRATEGY_TRADER_SKILL:
        background_tasks.add_task(job_trader_skill_weekly_scan)
        return {"status": "triggered", "strategy_id": strategy_id}
    if strategy_id == STRATEGY_TAURIC:
        background_tasks.add_task(job_tauric_agents_cycle)
        return {"status": "triggered", "strategy_id": strategy_id}
    raise HTTPException(status_code=400, detail=f"Unknown paper strategy_id: {strategy_id}")


@app.post("/api/paper/strategy/{strategy_id}/reset", dependencies=[Depends(require_admin)])
def reset_paper_strategy_to_50k(strategy_id: str, db: Session = Depends(get_db)):
    """Archive prior paper trades for `strategy_id`, clear its snapshots & idempotency keys, reset to $50,000 USD."""
    from models import StrategyAccountSnapshot
    from strategy.paper_accounts import PAPER_STARTING_EQUITY_USD, PAPER_STRATEGIES, STRATEGY_TRADER_SKILL
    from strategy.tauric_strategy import TAURIC_EXEC_KEYS_SETTING
    from strategy.trader_skill_strategy import WEEKLY_EXEC_KEYS_SETTING

    if strategy_id not in PAPER_STRATEGIES:
        raise HTTPException(status_code=400, detail=f"Unknown paper strategy_id: {strategy_id}")

    archived = (
        db.query(Trade)
        .filter(Trade.mode == "paper", Trade.strategy_id == strategy_id)
        .update({"strategy_id": "legacy_archived"}, synchronize_session=False)
    )
    db.query(StrategyAccountSnapshot).filter(
        StrategyAccountSnapshot.mode == "paper", StrategyAccountSnapshot.strategy_id == strategy_id
    ).delete(synchronize_session=False)
    key_to_clear = WEEKLY_EXEC_KEYS_SETTING if strategy_id == STRATEGY_TRADER_SKILL else TAURIC_EXEC_KEYS_SETTING
    set_setting(db, key_to_clear, "[]")
    db.add(SystemLog(
        timestamp=datetime.now(timezone.utc),
        level="INFO",
        category="system",
        message=f"Reset paper strategy '{strategy_id}' to base ${PAPER_STARTING_EQUITY_USD:,.2f} USD (archived {archived} trade(s)).",
    ))
    db.commit()
    return {"status": "ok", "strategy_id": strategy_id, "archived_trades": archived, "net_liq_usd": PAPER_STARTING_EQUITY_USD}


@app.post("/api/paper/liquidate-legacy-s06", dependencies=[Depends(require_admin)])
def trigger_legacy_s06_paper_liquidation(db: Session = Depends(get_db)):
    """Sell any open IBKR paper positions left over from retired S06_gem_plus_gold."""
    from jobs import liquidate_legacy_s06_paper_positions
    return liquidate_legacy_s06_paper_positions(db=db)


# ─── Entrypoint ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api_server:app", host="0.0.0.0", port=8000, reload=False)
