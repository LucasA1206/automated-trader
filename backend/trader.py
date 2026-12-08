import os
import math
import time
import random
import asyncio
import threading
import logging
from datetime import datetime, timezone
from typing import Optional

try:
    asyncio.get_event_loop()
except RuntimeError:
    asyncio.set_event_loop(asyncio.new_event_loop())

from ib_insync import IB, Stock, MarketOrder, LimitOrder, StopOrder, util

logger = logging.getLogger(__name__)

# IB Gateway connection settings
IB_HOST = os.getenv("IB_HOST", "127.0.0.1")

# The gnzsnz/ib-gateway Docker image uses socat to expose:
#   container port 4003 -> internal IB live port 4001
#   container port 4004 -> internal IB paper port 4002
# When connecting via Railway internal network, use these external container ports.
PAPER_PORT = int(os.getenv("IB_PORT", "4004"))       # 4004 = paper (socat relay)
LIVE_PORT = int(os.getenv("IB_PORT_LIVE", "4003"))   # 4003 = live  (socat relay)


def get_ib_port(trading_mode: str) -> int:
    return LIVE_PORT if trading_mode == "live" else PAPER_PORT


def safe_float(value, fallback: float = 0.0) -> float:
    """Return a JSON-safe float, replacing NaN/inf with fallback."""
    try:
        f = float(value)
        return f if math.isfinite(f) else fallback
    except (TypeError, ValueError):
        return fallback


def round_to_tick(price: float) -> float:
    """Round a price to the minimum IBKR tick size to avoid Warning 110.

    IBKR requires prices to conform to minimum price variation rules:
      - Stocks >= $1.00  → tick = $0.01  (2 decimal places)
      - Stocks < $1.00   → tick = $0.0001 (4 decimal places, 'sub-penny' stocks)

    Submitting a price like $59.1891 to a >= $1 stock triggers Warning 110
    ("The price does not conform to the minimum price variation") which leaves
    the order stuck in PendingSubmit and eventually auto-cancelled by IBKR.
    """
    if price >= 1.0:
        return round(price, 2)
    else:
        return round(price, 4)


class IBKRClient:
    """Manages connection and trading operations with IB Gateway."""

    def __init__(self, trading_mode: str = "paper"):
        self.trading_mode = trading_mode
        self.port = get_ib_port(trading_mode)
        self.ib = IB()
        # Fixed per-instance clientId — only rotated on duplicate-client error (code 326).
        # Keeping it stable prevents ghost slots from accumulating on the gateway.
        self._client_id = random.randint(10, 999)
        self._keepalive_thread: threading.Thread | None = None
        self._keepalive_stop = threading.Event()

    def start_keepalive(self, interval: int = 30) -> None:
        """Start a background thread that keeps the IB Gateway connection alive.

        Every `interval` seconds the thread calls ib.reqAccountUpdates() which
        resets the gateway's idle-disconnect timer.  This prevents the gateway
        from dropping us after ~60 s of client silence.
        """
        if self._keepalive_thread and self._keepalive_thread.is_alive():
            return  # already running

        self._keepalive_stop.clear()

        def _loop():
            try:
                loop = asyncio.get_event_loop()
                if loop.is_closed():
                    raise RuntimeError("closed")
            except RuntimeError:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)

            logger.info("IBKR keepalive thread started (interval=%ds).", interval)
            while not self._keepalive_stop.wait(timeout=interval):
                try:
                    if self.ib.isConnected():
                        # reqAccountUpdates is a lightweight round-trip that
                        # resets the gateway's idle timer without creating
                        # persistent subscriptions.
                        self.ib.client.reqAccountUpdates(True, "")
                        logger.debug("IBKR keepalive ping sent.")
                    else:
                        logger.warning("IBKR keepalive: connection lost — attempting reconnect.")
                        self.connect()
                except Exception as exc:
                    logger.warning("IBKR keepalive error: %s", exc)
            logger.info("IBKR keepalive thread stopped.")

        self._keepalive_thread = threading.Thread(target=_loop, daemon=True, name="ibkr-keepalive")
        self._keepalive_thread.start()

    def stop_keepalive(self) -> None:
        """Signal the keepalive thread to exit."""
        self._keepalive_stop.set()

    def connect(self, retries: int = 5, delay: int = 10) -> bool:
        """Connect to IB Gateway with retry logic.

        After the TCP handshake succeeds we do a quick health-check:
        we wait up to 5 s to receive account portfolio data from the
        gateway.  If Warning 2110 fires first (IB upstream broken) or
        account data never arrives we treat the attempt as failed.

        clientId is fixed for the lifetime of this IBKRClient instance
        so that failed/retried connections don't pile up as ghost slots
        on the gateway.  It is only rotated when a duplicate-client
        error (code 326) is detected.

        "Connection refused" is treated as a startup-in-progress signal
        (socat is up but the IB Gateway Java process hasn't bound its port
        yet — happens for ~15 s after the daily 11:59 PM auto-restart).
        """
        # Ensure this thread has an asyncio event loop (AnyIO worker threads don't).
        try:
            loop = asyncio.get_event_loop()
            if loop.is_closed():
                raise RuntimeError("closed")
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        for attempt in range(retries):
            try:
                # Clean up old connection if any, and create a fresh instance
                # to prevent dirty background asyncio tasks from failing the retry.
                if hasattr(self, 'ib') and self.ib.isConnected():
                    self.ib.disconnect()
                self.ib = IB()

                # Track warning codes that affect retry strategy
                upstream_broken = [False]
                duplicate_client = [False]

                def _on_error(reqId, errorCode, errorString, contract):
                    if errorCode == 2110:
                        upstream_broken[0] = True
                    elif errorCode == 326:   # duplicate clientId
                        duplicate_client[0] = True

                self.ib.errorEvent += _on_error

                self.ib.connect(
                    host=IB_HOST,
                    port=self.port,
                    clientId=self._client_id,
                    timeout=10,   # TCP handshake only; health-check is separate
                    readonly=False,
                )

                # Health-check: wait up to 8 s for account data to arrive.
                # We use accountValues() rather than portfolio() because
                # portfolio() returns empty when there are no open positions
                # (e.g. after the afternoon sell job closes everything),
                # which would cause a false failure.  accountValues() is
                # always non-empty after a successful sync (cash, net liq, etc.)
                deadline = time.monotonic() + 8
                healthy = False
                while time.monotonic() < deadline:
                    if upstream_broken[0] or duplicate_client[0]:
                        break
                    if self.ib.accountValues():   # non-empty → account sync done
                        healthy = True
                        break
                    self.ib.sleep(0.25)

                self.ib.errorEvent -= _on_error

                if duplicate_client[0]:
                    logger.warning(
                        f"IBKR connect attempt {attempt + 1}/{retries} failed: "
                        f"clientId {self._client_id} already in use — rotating."
                    )
                    self.ib.disconnect()
                    self._client_id = random.randint(10, 999)
                elif upstream_broken[0]:
                    logger.warning(
                        f"IBKR connect attempt {attempt + 1}/{retries} failed: "
                        "IB Gateway upstream connection is broken (error 2110). "
                        "The gateway container is running but has no live link to IB servers. "
                        "Try restarting the ib-gateway service on Railway."
                    )
                    self.ib.disconnect()
                elif not healthy:
                    logger.warning(
                        f"IBKR connect attempt {attempt + 1}/{retries} failed: "
                        "Connected to gateway but account data did not arrive in time. "
                        "The gateway may still be initialising — will retry."
                    )
                    self.ib.disconnect()
                else:
                    if not self.verify_mode_account():
                        self.ib.disconnect()
                        return False
                    logger.info(
                        f"Connected to IB Gateway at {IB_HOST}:{self.port} "
                        f"(mode={self.trading_mode}, clientId={self._client_id})"
                    )
                    return True

            except (ConnectionRefusedError, TimeoutError) as e:
                # socat is up but the IB Gateway Java process hasn't bound port 4002 yet,
                # or it dropped the connection before API handshake completed.
                # This happens for ~15-60 s after the daily 11:59 PM auto-restart.
                err_name = type(e).__name__
                logger.warning(
                    f"IBKR connect attempt {attempt + 1}/{retries} failed: "
                    f"{err_name} — IB Gateway is still starting up after its "
                    "daily restart. Will wait 20 s before retrying."
                )
                if attempt < retries - 1:
                    time.sleep(20)
                continue

            except Exception as e:
                err_msg = str(e) or type(e).__name__
                logger.warning(
                    f"IBKR connect attempt {attempt + 1}/{retries} failed: {err_msg}"
                )

            if attempt < retries - 1:
                time.sleep(delay)

        logger.error("Failed to connect to IB Gateway after all retries.")
        return False

    def verify_paper_account(self) -> bool:
        """
        Fail-closed verification that the active session is strictly paper trading:
          1. trading_mode == 'paper'
          2. port is a paper port (PAPER_PORT, 4002, 4004, or 7497) and not LIVE_PORT
          3. All IBKR account IDs start with 'DU'
        """
        if self.trading_mode != "paper":
            logger.critical("Paper-only check failed: trading_mode=%r", self.trading_mode)
            return False
        allowed_paper_ports = {PAPER_PORT, 4002, 4004, 7497}
        if self.port == LIVE_PORT or self.port not in allowed_paper_ports:
            logger.critical("Paper-only check failed: non-paper port=%s", self.port)
            return False

        accounts: list[str] = []
        try:
            managed = self.ib.managedAccounts() or []
            accounts.extend(str(a).strip() for a in managed if str(a).strip())
        except Exception:
            pass
        if not accounts:
            try:
                vals = self.ib.accountValues() or []
                accounts.extend(
                    str(getattr(v, "account", "")).strip()
                    for v in vals
                    if str(getattr(v, "account", "")).strip()
                )
            except Exception:
                pass

        unique_accounts = sorted(set(accounts))
        if not unique_accounts:
            logger.critical("Paper-only check failed: no IBKR account ID found.")
            return False
        non_paper = [acct for acct in unique_accounts if not acct.startswith("DU")]
        if non_paper:
            logger.critical(
                "Paper-only check FAILED: non-DU account ID(s) detected: %s",
                non_paper,
            )
            return False
        return True

    def assert_paper_only(self) -> None:
        """Raise RuntimeError if the client is not verified on a DU* paper account."""
        if not self.verify_paper_account():
            raise RuntimeError(
                "Blocked broker call: IBKR session is not verified as a DU* paper account on a paper port."
            )

    def verify_live_account(self) -> bool:
        """Verify live session uses a live port and non-DU account IDs."""
        if self.trading_mode != "live":
            return False
        allowed_live_ports = {LIVE_PORT, 4001, 4003, 7496}
        if self.port == PAPER_PORT or self.port not in allowed_live_ports:
            logger.critical("Live-mode check failed: non-live port=%s", self.port)
            return False
        accounts: list[str] = []
        try:
            managed = self.ib.managedAccounts() or []
            accounts.extend(str(a).strip() for a in managed if str(a).strip())
        except Exception:
            pass
        if not accounts:
            try:
                vals = self.ib.accountValues() or []
                accounts.extend(
                    str(getattr(v, "account", "")).strip()
                    for v in vals
                    if str(getattr(v, "account", "")).strip()
                )
            except Exception:
                pass
        unique_accounts = sorted(set(accounts))
        if not unique_accounts:
            logger.critical("Live-mode check failed: no IBKR account ID found.")
            return False
        paper_accts = [acct for acct in unique_accounts if acct.startswith("DU")]
        if paper_accts:
            logger.critical("Live-mode check FAILED: DU* paper account(s) detected in live mode: %s", paper_accts)
            return False
        return True

    def verify_mode_account(self) -> bool:
        """Verify connected IBKR port and account ID match self.trading_mode."""
        if self.trading_mode == "live":
            return self.verify_live_account()
        return self.verify_paper_account()

    def assert_mode_matches_account(self) -> None:
        """Raise RuntimeError if connected IBKR session does not match self.trading_mode."""
        if not self.verify_mode_account():
            raise RuntimeError(
                f"Blocked broker call: IBKR session does not match trading_mode={self.trading_mode!r} (port={self.port})."
            )

    def disconnect(self):
        self.stop_keepalive()
        if self.ib.isConnected():
            self.ib.disconnect()
            logger.info("Disconnected from IB Gateway.")

    def get_account_summary(self) -> dict:
        """Returns key account values: cash, net liquidation, etc. 

        IBKR's `accountValues()` returns tagged values grouped by currency.
        For an AUD-based account we typically see entries like:
          tag=NetLiquidation, currency=USD,  value=<usd amount>
          tag=NetLiquidation, currency=AUD,  value=<aud amount>
          tag=NetLiquidation, currency=BASE, value=<base amount>

        We read directly from the per-currency buckets so that USD and AUD
        values are always correct — no manual exchange-rate math needed for
        the summary cards.

        ExchangeRate is still extracted and returned so the frontend can
        convert P&L figures that are only available in USD.
        """
        try:
            if not self.ib.isConnected():
                self.connect()
            summary = self.ib.accountValues()
            by_curr: dict[str, dict[str, float]] = {}
            for av in summary:
                if av.currency not in by_curr:
                    by_curr[av.currency] = {}
                by_curr[av.currency][av.tag] = safe_float(av.value)

            usd = by_curr.get("USD", {})
            aud = by_curr.get("AUD", {})
            base = by_curr.get("BASE", {})

            # Exchange rates (FROM each currency TO account base currency).
            # Useful for the frontend to convert P&L values.
            usd_rate = usd.get("ExchangeRate") or 1.0
            aud_rate = aud.get("ExchangeRate") or 1.0

            def _pick(tag: str, bucket: dict) -> float:
                """Return the value from `bucket`, falling back to BASE."""
                val = bucket.get(tag)
                if val is not None and val != 0.0:
                    return val
                return base.get(tag, 0.0)

            result = {
                # Core metrics in USD for trades/budget
                "NetLiquidation": _pick("NetLiquidation", usd),
                "AvailableFunds": _pick("AvailableFunds", usd),
                "BuyingPower": _pick("BuyingPower", usd),
                "TotalCashValue": usd.get("TotalCashValue", 0.0),

                # AUD metrics for UI display
                "NetLiquidation_AUD": _pick("NetLiquidation", aud),
                "AvailableFunds_AUD": _pick("AvailableFunds", aud),
                "BuyingPower_AUD": _pick("BuyingPower", aud),
                "TotalCashValue_AUD": aud.get("TotalCashValue", 0.0),

                # Exchange rates so frontend can convert P&L
                "ExchangeRate_USD": usd_rate,
                "ExchangeRate_AUD": aud_rate,
            }
            return result
        except Exception as e:
            logger.error(f"Failed to fetch account summary: {e}")
            return {}

    def get_positions(self) -> list[dict]:
        """Returns all open positions using portfolio data (includes market prices).

        Uses ib.portfolio() instead of reqMktData so we do not need live market
        data subscriptions — the portfolio update event already carries
        marketPrice, marketValue, and unrealizedPNL from the gateway.

        After connect we wait up to 8 s for the portfolio snapshot to arrive so
        that a fresh connection always returns the full list of positions.
        """
        try:
            if not self.ib.isConnected():
                self.connect()

            # Force a fresh portfolio snapshot by requesting account updates.
            # IBKR streams positions one-by-one, so we must wait until the
            # count stabilises (no new positions for 2 s) rather than breaking
            # on the first item — otherwise we miss positions that arrive
            # slightly later in the stream (this caused the stale ARM bug).
            self.ib.client.reqAccountUpdates(True, "")
            self.ib.sleep(1.0)  # Wait for stream to start
            deadline = time.monotonic() + 10  # generous overall timeout
            last_count = 0
            stable_since = None
            while time.monotonic() < deadline:
                self.ib.sleep(0.3)
                current_count = len(self.ib.portfolio())
                if current_count >= 0:
                    if current_count != last_count:
                        # New position(s) just arrived — reset the stability timer
                        last_count = current_count
                        stable_since = time.monotonic()
                    elif stable_since and (time.monotonic() - stable_since) >= 2.0:
                        # Count has been stable for 2 s — all positions received
                        break
                    elif stable_since is None:
                        stable_since = time.monotonic()
            # Cancel the subscription — we got what we needed.
            self.ib.client.reqAccountUpdates(False, "")

            portfolio_items = self.ib.portfolio()
            result = []

            for item in portfolio_items:
                if getattr(item.contract, 'secType', 'STK') != 'STK':
                    continue
                size = item.position
                if size == 0:
                    continue

                avg_cost = safe_float(item.averageCost)
                mkt_price = safe_float(item.marketPrice, fallback=avg_cost)
                market_value = safe_float(item.marketValue, fallback=mkt_price * size)
                pnl = safe_float(item.unrealizedPNL)
                pnl_pct = ((mkt_price - avg_cost) / avg_cost * 100) if avg_cost else 0.0

                result.append({
                    "ticker": item.contract.symbol,
                    "shares": size,
                    "avg_cost": round(avg_cost, 4),
                    "current_price": round(mkt_price, 4),
                    "market_value": round(market_value, 2),
                    "pnl": round(safe_float(pnl), 2),
                    "pnl_pct": round(safe_float(pnl_pct), 2),
                })

            logger.info("get_positions: found %d live position(s) in IBKR.", len(result))
            return result
        except Exception as e:
            logger.error(f"Failed to fetch positions: {e}")
            return []

    def get_open_orders(self) -> list[dict]:
        """Returns all open orders currently active in IBKR."""
        try:
            if not self.ib.isConnected():
                self.connect()
            self.ib.reqAllOpenOrders()
            self.ib.sleep(0.5)
            open_trades = self.ib.openTrades() or []
            result = []
            for ot in open_trades:
                result.append({
                    "ticker": getattr(ot.contract, "symbol", None),
                    "action": getattr(ot.order, "action", None),
                    "order_type": getattr(ot.order, "orderType", None),
                    "total_quantity": safe_float(getattr(ot.order, "totalQuantity", 0)),
                    "aux_price": safe_float(getattr(ot.order, "auxPrice", 0)),
                    "lmt_price": safe_float(getattr(ot.order, "lmtPrice", 0)),
                    "order_id": str(getattr(ot.order, "orderId", "")),
                    "status": getattr(getattr(ot, "orderStatus", None), "status", ""),
                })
            return result
        except Exception as e:
            logger.error("Failed to fetch open orders: %s", e)
            return []

    def place_buy_order(self, ticker: str, budget: float) -> dict:
        """
        Places a market buy order for the given ticker using the specified dollar budget.
        Returns trade details including shares bought and fill price.
        Attempts placement up to 3 times in case of transient market-open rejections.
        """
        max_attempts = 3
        last_error = ""
        
        for attempt in range(1, max_attempts + 1):
            try:
                if not self.ib.isConnected():
                    self.connect()

                contract = Stock(ticker, "SMART", "USD")
                self.ib.qualifyContracts(contract)

                # Request delayed market data (type 3) — no subscription needed.
                # Poll up to 10 s so we survive the initial data-farm connection delay
                # (Warning 2119 "Market data farm is connecting") that hits the first
                # ticker in each scan session.
                self.ib.reqMarketDataType(3)
                mkt = self.ib.reqMktData(contract, "", True, False)
                price = 0.0
                for _ in range(20):   # 20 × 0.5 s = 10 s max
                    self.ib.sleep(0.5)
                    price = safe_float(mkt.last) or safe_float(mkt.close)
                    if price > 0:
                        break
                self.ib.cancelMktData(contract)

                if not price or price <= 0:
                    raise ValueError(f"Could not determine market price for {ticker}")

                shares = int(budget / price)
                if shares < 1:
                    raise ValueError(
                        f"Budget ${budget:.2f} is too small to buy 1 share of {ticker} at ${price:.2f}"
                    )

                order = MarketOrder("BUY", shares)
                order.tif = "DAY"  # Prevent IBKR order-preset TIF override (Error 10349)
                logger.info(f"Placing market BUY order for {ticker} (attempt {attempt}/{max_attempts}): {shares} shares")
                trade = self.ib.placeOrder(contract, order)

                # Wait up to 30 seconds for fill.
                # Market orders are typically filled in <1 s during market hours,
                # but the IBKR paper gateway can be slow and sometimes routes through
                # multiple legs.  We poll every 0.5 s and stop as soon as the order
                # is either Filled, or terminally rejected (Cancelled/Inactive).
                filled = False
                terminal_statuses = {"Cancelled", "Inactive"}
                for _ in range(60):   # 60 × 0.5 s = 30 s max
                    self.ib.sleep(0.5)
                    status = trade.orderStatus.status
                    if status == "Filled":
                        filled = True
                        break
                    if status in terminal_statuses:
                        # Order was definitively rejected — no point waiting further
                        break
                    # PreSubmitted / Submitted / PendingSubmit → still working, keep waiting

                if not filled:
                    status = trade.orderStatus.status
                    # ── IBKR Paper Bug Workaround ──────────────────────────────────────────
                    # The IBKR paper gateway sometimes reports "Cancelled" for orders that
                    # actually filled. Always check trade.fills before giving up — if the
                    # fills list is non-empty the order was filled despite the Cancelled status.
                    if trade.fills:
                        logger.info(
                            "place_buy_order(%s): status=%s but fills detected — treating as filled (IBKR paper bug).",
                            ticker, status,
                        )
                        filled = True
                    else:
                        # Extract detailed messages from trade.log to explain why
                        log_messages = [f"{entry.status}: {entry.message}" for entry in trade.log if entry.message]
                        log_details = "; ".join(log_messages) if log_messages else "No specific log message"
                        
                        # Only try to cancel if it isn't already in a terminal state
                        if status not in terminal_statuses and status != "Filled":
                            try:
                                self.ib.cancelOrder(order)
                                self.ib.sleep(1.0)
                            except Exception:
                                pass
                        
                        error_msg = f"Order did not fill. Status: {status} ({log_details})"
                        logger.warning(f"Attempt {attempt}/{max_attempts} failed for {ticker}: {error_msg}")
                        last_error = error_msg
                        
                        if attempt < max_attempts:
                            sleep_time = 2.0
                            logger.info(f"Sleeping {sleep_time}s before retry for {ticker}...")
                            self.ib.sleep(sleep_time)
                            continue
                        else:
                            return {"success": False, "ticker": ticker, "error": error_msg}

                if filled:
                    fill_price = price  # fallback
                    fees = 0.0
                    if trade.fills:
                        fill_price = trade.fills[-1].execution.price
                        fees = sum(
                            safe_float(f.commissionReport.commission)
                            for f in trade.fills
                            if getattr(f, 'commissionReport', None) and getattr(f.commissionReport, 'commission', None) is not None
                        )

                    # Place stop-loss (-5%) and take-profit (+10%) bracket orders
                    bracket = self.place_bracket_orders(ticker, contract, shares, safe_float(fill_price))

                    result = {
                        "success": True,
                        "ticker": ticker,
                        "shares": shares,
                        "price": round(safe_float(fill_price), 4),
                        "fees": round(fees, 4),
                        "total_cost": round(safe_float(fill_price) * shares, 2),
                        "order_id": str(trade.order.orderId),
                    }
                    result.update(bracket)
                    return result
            except Exception as e:
                error_msg = str(e)
                logger.error(f"Attempt {attempt}/{max_attempts} crashed for {ticker}: {error_msg}")
                last_error = error_msg
                if attempt < max_attempts:
                    self.ib.sleep(2.0)
                    continue
                else:
                    return {"success": False, "ticker": ticker, "error": error_msg}

        # Safety net: all retries exhausted without an explicit return (shouldn't happen,
        # but prevents a silent None return that would cause TypeError in the caller).
        return {"success": False, "ticker": ticker, "error": last_error or "All retry attempts exhausted"}

    def place_limit_buy_order(self, ticker: str, shares: int, limit_price: float) -> dict:
        """
        Places a DAY limit buy order at the specified price.
        Used by the entry monitor (blueprint Section 8).

        The price is snapped to the correct IBKR tick size before submission
        (Warning 110 prevention).  After placing, we wait up to 30 s to catch
        an immediate fill or hard rejection (Cancelled/Inactive).  If the order
        is still working after 30 s we treat it as successfully submitted — it
        is a DAY order so IBKR will attempt to fill it for the rest of the
        session without us holding the scheduler thread open.
        """
        try:
            if not self.ib.isConnected():
                self.connect()

            # Snap price to valid IBKR tick size to avoid Warning 110
            ticked_price = round_to_tick(limit_price)
            if ticked_price != limit_price:
                logger.info(
                    "place_limit_buy_order(%s): price snapped %.4f → %.2f (tick rounding)",
                    ticker, limit_price, ticked_price,
                )
            limit_price = ticked_price

            contract = Stock(ticker, "SMART", "USD")
            self.ib.qualifyContracts(contract)

            # Track Warning 110 (price variation) so we can fail fast
            warning_110 = [False]

            def _on_error(reqId, errorCode, errorString, contract):
                if errorCode == 110:
                    warning_110[0] = True

            self.ib.errorEvent += _on_error

            order = LimitOrder("BUY", shares, limit_price)
            order.tif = "DAY"
            logger.info("Placing LIMIT BUY for %s: %d shares @ $%.2f", ticker, shares, limit_price)
            trade = self.ib.placeOrder(contract, order)

            # Wait up to 30 s — enough to catch an immediate fill or hard rejection.
            # If the order is still 'Submitted'/'PreSubmitted' after 30 s it is
            # working at IBKR and will fill during the session without us polling.
            filled = False
            terminal_statuses = {"Cancelled", "Inactive"}
            for _ in range(60):  # 60 × 0.5 s = 30 s
                self.ib.sleep(0.5)
                status = trade.orderStatus.status
                if status == "Filled":
                    filled = True
                    break
                if status in terminal_statuses or warning_110[0]:
                    break

            self.ib.errorEvent -= _on_error

            if warning_110[0]:
                # Price variation error — cancel and report clearly
                try:
                    self.ib.cancelOrder(order)
                    self.ib.sleep(1.0)
                except Exception:
                    pass
                return {
                    "success": False, "ticker": ticker,
                    "error": (
                        f"IBKR rejected limit price ${limit_price:.2f} (Warning 110: "
                        "price does not conform to minimum price variation). "
                        "Order cancelled."
                    ),
                }

            if not filled:
                if trade.fills:
                    # Fills present despite non-Filled status (IBKR paper quirk)
                    filled = True
                else:
                    status = trade.orderStatus.status
                    if status in terminal_statuses:
                        # Hard rejection — cancel cleanly and report
                        try:
                            self.ib.cancelOrder(order)
                            self.ib.sleep(1.0)
                        except Exception:
                            pass
                        return {
                            "success": False, "ticker": ticker,
                            "error": f"Limit order rejected immediately (status: {status}).",
                        }
                    # Still working (Submitted / PreSubmitted) — treat as success.
                    # The DAY order remains live at IBKR for the rest of the session.
                    logger.info(
                        "LIMIT BUY for %s still working after 30 s (status=%s) — "
                        "order is live at IBKR, will fill during session.",
                        ticker, status,
                    )
                    return {
                        "success": True,
                        "ticker": ticker,
                        "shares": shares,
                        "price": round(limit_price, 2),
                        "fees": 0.0,
                        "total_cost": round(limit_price * shares, 2),
                        "order_id": str(trade.order.orderId),
                        "status": status,
                    }

            fill_price = limit_price
            fees = 0.0
            if trade.fills:
                fill_price = safe_float(trade.fills[-1].execution.price)
                fees = sum(
                    safe_float(f.commissionReport.commission)
                    for f in trade.fills
                    if getattr(f, "commissionReport", None) and getattr(f.commissionReport, "commission", None) is not None
                )

            logger.info("LIMIT BUY filled: %s x %d @ $%.2f", ticker, shares, fill_price)
            return {
                "success": True,
                "filled": True,
                "status": "Filled",
                "ticker": ticker,
                "shares": shares,
                "price": round(fill_price, 4),
                "fees": round(fees, 4),
                "total_cost": round(fill_price * shares, 2),
                "order_id": str(trade.order.orderId),
            }

        except Exception as exc:
            logger.error("place_limit_buy_order failed for %s: %s", ticker, exc)
            return {"success": False, "ticker": ticker, "error": str(exc)}

    def place_limit_buy_with_stop_order(
        self, ticker: str, shares: int, limit_price: float, stop_price: float
    ) -> dict:
        """
        Places a parent DAY limit buy order with an attached child GTC stop-loss order.

        Using parentId links the stop order to the limit buy order at IBKR:
        - The stop order remains inactive (PreSubmitted) at IBKR until the limit buy fills.
        - If the limit buy is cancelled or expires unfilled, IBKR automatically
          cancels the child stop order.
        - This guarantees the stop order CAN NEVER execute independently and short
          the stock if the limit buy never fills.
        """
        try:
            if not self.ib.isConnected():
                self.connect()

            limit_price = round_to_tick(limit_price)
            stop_price = round_to_tick(stop_price)

            contract = Stock(ticker, "SMART", "USD")
            self.ib.qualifyContracts(contract)

            # Track Warning 110 (price variation)
            warning_110 = [False]

            def _on_error(reqId, errorCode, errorString, contract):
                if errorCode == 110:
                    warning_110[0] = True

            self.ib.errorEvent += _on_error

            parent = LimitOrder("BUY", shares, limit_price)
            parent.tif = "DAY"
            parent.orderId = self.ib.client.getReqId()
            parent.transmit = False

            stop_loss = StopOrder("SELL", shares, stop_price)
            stop_loss.tif = "GTC"
            stop_loss.orderId = self.ib.client.getReqId()
            stop_loss.parentId = parent.orderId
            stop_loss.transmit = True

            logger.info(
                "Placing parent LIMIT BUY (%s x %d @ $%.2f) + child STOP SELL ($%.2f)",
                ticker, shares, limit_price, stop_price,
            )

            parent_trade = self.ib.placeOrder(contract, parent)
            stop_trade   = self.ib.placeOrder(contract, stop_loss)

            # Wait up to 30 s to catch immediate fill or rejection
            filled = False
            terminal_statuses = {"Cancelled", "Inactive"}
            for _ in range(60):  # 60 × 0.5 s = 30 s
                self.ib.sleep(0.5)
                status = parent_trade.orderStatus.status
                if status == "Filled":
                    filled = True
                    break
                if status in terminal_statuses or warning_110[0]:
                    break

            self.ib.errorEvent -= _on_error

            if warning_110[0]:
                try:
                    self.ib.cancelOrder(parent)
                    self.ib.sleep(1.0)
                except Exception:
                    pass
                return {
                    "success": False,
                    "ticker": ticker,
                    "error": f"IBKR rejected limit price ${limit_price:.2f} (Warning 110). Order cancelled.",
                }

            if not filled:
                if parent_trade.fills:
                    filled = True
                else:
                    status = parent_trade.orderStatus.status
                    if status in terminal_statuses:
                        try:
                            self.ib.cancelOrder(parent)
                            self.ib.sleep(1.0)
                        except Exception:
                            pass
                        return {
                            "success": False,
                            "ticker": ticker,
                            "error": f"Limit order rejected immediately (status: {status}).",
                        }
                    # Still working (Submitted / PreSubmitted)
                    logger.info(
                        "LIMIT BUY for %s working after 30 s (status=%s) with child stop order linked.",
                        ticker, status,
                    )
                    return {
                        "success": True,
                        "filled": False,
                        "status": status,
                        "ticker": ticker,
                        "shares": shares,
                        "price": round(limit_price, 2),
                        "fees": 0.0,
                        "total_cost": round(limit_price * shares, 2),
                        "order_id": str(parent_trade.order.orderId),
                        "stop_order_id": str(stop_trade.order.orderId),
                    }

            fill_price = limit_price
            fees = 0.0
            if parent_trade.fills:
                fill_price = safe_float(parent_trade.fills[-1].execution.price)
                fees = sum(
                    safe_float(f.commissionReport.commission)
                    for f in parent_trade.fills
                    if getattr(f, "commissionReport", None) and getattr(f.commissionReport, "commission", None) is not None
                )

            logger.info("LIMIT BUY filled: %s x %d @ $%.2f", ticker, shares, fill_price)
            return {
                "success": True,
                "filled": True,
                "status": "Filled",
                "ticker": ticker,
                "shares": shares,
                "price": round(fill_price, 4),
                "fees": round(fees, 4),
                "total_cost": round(fill_price * shares, 2),
                "order_id": str(parent_trade.order.orderId),
                "stop_order_id": str(stop_trade.order.orderId),
            }
        except Exception as exc:
            logger.error("place_limit_buy_with_stop_order failed for %s: %s", ticker, exc)
            return {"success": False, "ticker": ticker, "error": str(exc)}


    def place_stop_order(self, ticker: str, shares: int, stop_price: float) -> dict:
        """
        Places a GTC native stop order at IBKR for position protection.
        Blueprint Section 9: stop orders must be placed with IBKR at time of entry.
        Returns the order_id for DB storage (used to cancel if needed).
        """
        try:
            if not self.ib.isConnected():
                self.connect()

            contract = Stock(ticker, "SMART", "USD")
            self.ib.qualifyContracts(contract)

            # Snap stop price to valid tick size (prevents Warning 110)
            stop_price = round_to_tick(stop_price)

            order = StopOrder("SELL", shares, stop_price)
            order.tif = "GTC"  # Good-Till-Cancelled
            logger.info("Placing native STOP order for %s: %d shares @ $%.2f (GTC)",
                        ticker, shares, stop_price)
            trade = self.ib.placeOrder(contract, order)
            self.ib.sleep(0.5)

            return {
                "success": True,
                "ticker": ticker,
                "shares": shares,
                "stop_price": round(stop_price, 4),
                "order_id": str(trade.order.orderId),
            }

        except Exception as exc:
            logger.error("place_stop_order failed for %s: %s", ticker, exc)
            return {"success": False, "ticker": ticker, "error": str(exc)}


    def modify_stop_order(self, ticker: str, stop_order_id: str, new_stop_price: float, shares: int) -> dict:
        """
        Modifies an existing native stop order at IBKR (e.g. for market-linked tightening or chandelier trail).
        Uses reqAllOpenOrders() so orders created by prior clientIds are visible.
        Always cancels any duplicate/orphaned SELL stop orders for `ticker` so
        orders never stack up to IBKR's 15-order-per-side limit (Error 201).
        """
        try:
            if not self.ib.isConnected():
                self.connect()

            contract = Stock(ticker, "SMART", "USD")
            self.ib.qualifyContracts(contract)

            new_stop_price = round_to_tick(new_stop_price)

            # Query ALL open orders across all clientIds (openTrades() only sees current clientId)
            open_trades = self.ib.reqAllOpenOrders() or []
            self.ib.sleep(0.5)

            sell_stops = [
                ot for ot in open_trades
                if getattr(ot.contract, "symbol", None) == ticker
                and str(getattr(ot.order, "action", "")).upper() == "SELL"
                and str(getattr(ot.order, "orderType", "")).upper() in ("STP", "STP LMT", "TRAIL")
                and str(getattr(getattr(ot, "orderStatus", None), "status", "")).lower()
                not in ("cancelled", "inactive", "filled")
            ]

            current_cid = getattr(self.ib.client, "clientId", None)
            target_trade = None
            for ot in sell_stops:
                if str(ot.order.orderId) == str(stop_order_id) and getattr(ot.order, "clientId", None) == current_cid:
                    target_trade = ot
                    break

            if target_trade is not None:
                # Cancel any duplicate sell stops other than target_trade
                for ot in sell_stops:
                    if ot is not target_trade:
                        try:
                            self.ib.cancelOrder(ot.order)
                            logger.info("Cancelled duplicate stop order %s for %s.", ot.order.orderId, ticker)
                        except Exception as cancel_exc:
                            logger.warning("Failed cancelling duplicate stop for %s: %s", ticker, cancel_exc)

                order = target_trade.order
                order.auxPrice = new_stop_price
                order.totalQuantity = shares
                logger.info("Modifying existing native stop %s for %s to $%.2f", stop_order_id, ticker, new_stop_price)
                self.ib.placeOrder(contract, order)
                self.ib.sleep(0.5)
                return {
                    "success": True,
                    "ticker": ticker,
                    "order_id": str(order.orderId),
                    "new_stop_price": new_stop_price,
                    "modified": True,
                }
            else:
                # Order was placed by another clientId or missing — cancel ALL existing
                # sell stop orders for this ticker before placing the single replacement stop.
                cancelled_count = 0
                for ot in sell_stops:
                    try:
                        self.ib.cancelOrder(ot.order)
                        cancelled_count += 1
                    except Exception as cancel_exc:
                        logger.warning("Failed cancelling prior stop for %s: %s", ticker, cancel_exc)
                if cancelled_count > 0:
                    self.ib.sleep(0.5)
                    logger.info(
                        "Cancelled %d prior sell stop order(s) for %s before placing replacement stop @ $%.2f",
                        cancelled_count, ticker, new_stop_price,
                    )

                res = self.place_stop_order(ticker, shares, new_stop_price)
                return res

        except Exception as exc:
            logger.error("modify_stop_order failed for %s (order_id=%s): %s", ticker, stop_order_id, exc)
            return {"success": False, "ticker": ticker, "error": str(exc)}

    # ── Market data & tradability (primary live data source) ─────────────────
    _HIST_PACING_SECONDS = 0.35  # stay well under IBKR historical-data pacing limits

    def get_historical_daily_bars(
        self, symbol: str, lookback_days: int = 400,
        exchange: str = "SMART", currency: str = "USD",
    ):
        """Adjusted daily OHLCV DataFrame (Open/High/Low/Close/Volume, DatetimeIndex) or None."""
        try:
            contract = Stock(symbol, exchange, currency)
            if not self.ib.qualifyContracts(contract):
                return None
            years = max(1, math.ceil(lookback_days / 365))
            bars = self.ib.reqHistoricalData(
                contract, endDateTime="", durationStr=f"{years} Y" if years > 1 else f"{max(lookback_days, 30)} D",
                barSizeSetting="1 day", whatToShow="ADJUSTED_LAST", useRTH=True, formatDate=1,
            )
            time.sleep(self._HIST_PACING_SECONDS)
            if not bars:
                return None
            df = util.df(bars)
            df = df.rename(columns=str.capitalize).set_index("Date")
            df.index = __import__("pandas").to_datetime(df.index)
            return df[["Open", "High", "Low", "Close", "Volume"]]
        except Exception as exc:
            logger.warning("IBKR historical bars failed for %s: %s", symbol, exc)
            return None

    def check_tradability(self, symbol: str, exchange: str = "SMART", currency: str = "USD") -> dict:
        """Contract resolves AND a market-data snapshot/history is obtainable on this account."""
        out = {"symbol": symbol, "exchange": exchange, "contract_ok": False, "data_ok": False, "error": None}
        try:
            contract = Stock(symbol, exchange, currency)
            out["contract_ok"] = bool(self.ib.qualifyContracts(contract))
            if out["contract_ok"]:
                bars = self.ib.reqHistoricalData(
                    contract, endDateTime="", durationStr="5 D", barSizeSetting="1 day",
                    whatToShow="TRADES", useRTH=True, formatDate=1,
                )
                time.sleep(self._HIST_PACING_SECONDS)
                out["data_ok"] = bool(bars)
        except Exception as exc:
            out["error"] = str(exc)
        out["ok"] = out["contract_ok"] and out["data_ok"]
        return out

    def get_spy_intraday_data(self) -> Optional[dict]:
        """
        Fetch SPY 1-minute intraday bars from IBKR connection to compute current price,
        prior day close, and intraday volume-weighted average price (VWAP).
        Zero external API cost; uses live connected IB Gateway.
        """
        try:
            if not self.ib.isConnected():
                self.connect()

            contract = Stock("SPY", "SMART", "USD")
            self.ib.qualifyContracts(contract)

            # Request 1-day 1-minute historical bars for SPY
            bars = self.ib.reqHistoricalData(
                contract,
                endDateTime="",
                durationStr="1 D",
                barSizeSetting="1 min",
                whatToShow="TRADES",
                useRTH=True,
                formatDate=1,
                keepUpToDate=False,
            )

            if not bars or len(bars) == 0:
                logger.warning("[Trader] No intraday 1-min bars returned for SPY from IBKR.")
                return None

            # Calculate intraday VWAP = sum(price * volume) / sum(volume)
            total_vol = 0.0
            pv_sum = 0.0
            for b in bars:
                vol = float(b.volume) if hasattr(b, "volume") else 0.0
                typical_price = (float(b.high) + float(b.low) + float(b.close)) / 3.0
                total_vol += vol
                pv_sum += typical_price * vol

            vwap = (pv_sum / total_vol) if total_vol > 0 else float(bars[-1].close)
            current_price = float(bars[-1].close)

            # Prior close from 2-day daily bars or first bar open
            daily_bars = self.ib.reqHistoricalData(
                contract,
                endDateTime="",
                durationStr="2 D",
                barSizeSetting="1 day",
                whatToShow="TRADES",
                useRTH=True,
                formatDate=1,
            )
            if daily_bars and len(daily_bars) >= 2:
                prior_close = float(daily_bars[-2].close)
            elif daily_bars and len(daily_bars) == 1:
                prior_close = float(daily_bars[0].open)
            else:
                prior_close = float(bars[0].open)

            return {
                "current_price": round(current_price, 2),
                "prior_close": round(prior_close, 2),
                "vwap": round(vwap, 2),
                "num_bars": len(bars),
            }
        except Exception as exc:
            logger.error("[Trader] Failed to fetch SPY intraday data: %s", exc)
            return None

    def cancel_stop_order(self, order_id: str, ticker: str) -> bool:
        """Cancel a native stop order by IBKR order ID (e.g., after a sell)."""
        try:
            if not self.ib.isConnected():
                self.connect()
            open_orders = self.ib.reqAllOpenOrders()
            self.ib.sleep(0.5)
            for trade in open_orders:
                if str(trade.order.orderId) == str(order_id):
                    self.ib.cancelOrder(trade.order)
                    logger.info("Cancelled native stop order %s for %s.", order_id, ticker)
                    return True
            logger.info("Stop order %s for %s not found (may already be gone).", order_id, ticker)
            return True
        except Exception as exc:
            logger.warning("cancel_stop_order failed for %s (order_id=%s): %s", ticker, order_id, exc)
            return False

    def has_active_sell_order(self, ticker: str) -> Optional[dict]:
        """
        Check IBKR open orders across all clientIds for an already-working
        non-stop SELL exit order (MKT / LMT) for `ticker`.
        """
        try:
            if not self.ib.isConnected():
                self.connect()
            open_orders = self.ib.reqAllOpenOrders() or []
            self.ib.sleep(0.3)
            for ot in open_orders:
                if getattr(ot.contract, "symbol", None) != ticker:
                    continue
                action = str(getattr(ot.order, "action", "")).upper()
                otype = str(getattr(ot.order, "orderType", "")).upper()
                status = str(getattr(getattr(ot, "orderStatus", None), "status", ""))
                if (
                    action == "SELL"
                    and otype in ("MKT", "LMT")
                    and status in ("PendingSubmit", "PreSubmitted", "Submitted", "PartiallyFilled")
                ):
                    return {
                        "order_id": str(getattr(ot.order, "orderId", "")),
                        "order_type": otype,
                        "status": status,
                        "shares": safe_float(getattr(ot.order, "totalQuantity", 0)),
                    }
            return None
        except Exception as exc:
            logger.warning("has_active_sell_order failed for %s: %s", ticker, exc)
            return None

    def cancel_all_orders_for_ticker(self, ticker: str) -> int:
        """
        Cancels ALL open/working orders associated with `ticker` across all
        clientIds (stops, trailing stops, limits, etc.).
        Called whenever a stock is completely sold so no orphaned orders remain.
        """
        try:
            if not self.ib.isConnected():
                self.connect()
            open_orders = self.ib.reqAllOpenOrders() or []
            self.ib.sleep(0.5)

            cancelled = 0
            for ot in open_orders:
                if getattr(ot.contract, "symbol", None) != ticker:
                    continue
                status = str(getattr(getattr(ot, "orderStatus", None), "status", "")).lower()
                if status in ("cancelled", "filled", "inactive"):
                    continue
                try:
                    self.ib.cancelOrder(ot.order)
                    cancelled += 1
                except Exception as exc:
                    logger.warning("cancel_all_orders_for_ticker(%s) failed for order %s: %s",
                                   ticker, getattr(ot.order, "orderId", "?"), exc)

            if cancelled > 0:
                self.ib.sleep(0.5)
                logger.info("Cancelled %d open order(s) associated with %s.", cancelled, ticker)
            return cancelled
        except Exception as exc:
            logger.warning("cancel_all_orders_for_ticker failed for %s: %s", ticker, exc)
            return 0

    def cancel_all_open_orders(self) -> int:
        """
        Cancels every open/pending order on the account, including OCA legs.

        Called before the afternoon sell-all job so that no residual OCA
        orders can interfere with — or re-trigger after — the EOD liquidation.

        Returns the number of orders that were cancelled.
        """
        try:
            if not self.ib.isConnected():
                self.connect()

            open_orders = self.ib.reqAllOpenOrders()
            self.ib.sleep(1.0)   # give the gateway a moment to return all orders

            if not open_orders:
                logger.info("cancel_all_open_orders: no open orders found.")
                return 0

            cancelled = 0
            for trade in open_orders:
                try:
                    status = trade.orderStatus.status
                    # Only cancel orders that are still active
                    if status not in {"Filled", "Cancelled", "Inactive"}:
                        self.ib.cancelOrder(trade.order)
                        cancelled += 1
                        logger.info(
                            "Cancelled order %s for %s (status=%s, OCA=%s)",
                            trade.order.orderId,
                            getattr(trade.contract, "symbol", "?"),
                            status,
                            trade.order.ocaGroup or "none",
                        )
                except Exception as exc:
                    logger.warning(
                        "Could not cancel order %s: %s",
                        getattr(trade, "order", {}).orderId if hasattr(trade, "order") else "?",
                        exc,
                    )

            # Wait a moment so cancellations propagate before we place sells
            self.ib.sleep(2.0)
            logger.info("cancel_all_open_orders: cancelled %d order(s).", cancelled)
            return cancelled

        except Exception as e:
            logger.error("cancel_all_open_orders failed: %s", e)
            return 0

    def place_bracket_orders(
        self,
        ticker: str,
        contract,
        shares: int,
        fill_price: float,
        stop_pct: float = 0.03,
        profit_pct: float = 0.05,
    ) -> dict:
        """
        Places a GTC stop-loss and take-profit OCA pair after a buy fills.

        Both legs are linked via an OCA (One Cancels All) group so that
        whichever triggers first automatically cancels the other.

        Strategy rationale (low-volatility uptrend approach):
        - stop_pct = 3%: Low-vol stocks (ATR < 3%) shouldn't normally move 3%
          against us in a single day, giving adequate protection without being
          triggered by normal intra-day noise.
        - profit_pct = 5%: Realistic target for slow, steady risers within
          1–5 trading days. More aggressive targets (e.g., 10%) are too far
          away for stable stocks to reach reliably.

        Args:
            ticker:      Stock symbol (for logging).
            contract:    Already-qualified IBKR contract object.
            shares:      Number of shares that were bought.
            fill_price:  Actual fill price of the buy order.
            stop_pct:    Fraction below fill price for stop-loss  (default 0.03 = 3%).
            profit_pct:  Fraction above fill price for take-profit (default 0.05 = 5%).

        Returns a dict with stop/TP prices and order IDs (best-effort).
        """
        try:
            # Snap both prices to valid tick sizes (avoids Warning 110)
            stop_price   = round_to_tick(fill_price * (1 - stop_pct))
            profit_price = round_to_tick(fill_price * (1 + profit_pct))

            oca_group = f"OCA_{ticker}_{int(time.time())}"

            # Take-profit leg — limit order sells when price rises to profit_price
            tp_order = LimitOrder("SELL", shares, profit_price)
            tp_order.tif       = "GTC"
            tp_order.ocaGroup  = oca_group
            tp_order.ocaType   = 1   # cancel remaining orders with block
            tp_order.transmit  = True

            # Stop-loss leg — stop order sells when price falls to stop_price
            sl_order = StopOrder("SELL", shares, stop_price)
            sl_order.tif       = "GTC"
            sl_order.ocaGroup  = oca_group
            sl_order.ocaType   = 1
            sl_order.transmit  = True

            tp_trade = self.ib.placeOrder(contract, tp_order)
            sl_trade = self.ib.placeOrder(contract, sl_order)
            self.ib.sleep(0.5)   # let the gateway acknowledge both legs

            logger.info(
                "Bracket orders placed for %s: TP=%.2f (orderId=%s), SL=%.2f (orderId=%s), OCA=%s",
                ticker, profit_price, tp_trade.order.orderId,
                stop_price,  sl_trade.order.orderId, oca_group,
            )

            return {
                "stop_loss_price":     stop_price,
                "take_profit_price":   profit_price,
                "stop_loss_order_id":  str(sl_trade.order.orderId),
                "take_profit_order_id": str(tp_trade.order.orderId),
                "oca_group":           oca_group,
            }
        except Exception as e:
            # Bracket failure is non-fatal — the buy already went through.
            logger.error("Failed to place bracket orders for %s: %s", ticker, e)
            return {
                "stop_loss_price":     None,
                "take_profit_price":   None,
                "bracket_error":       str(e),
            }

    def place_sell_order(
        self,
        ticker: str,
        shares: float,
        limit_price: Optional[float] = None,
        wait_seconds: int = 15,
    ) -> dict:
        """
        Places a SELL exit order (marketable limit when `limit_price` is given,
        otherwise market) for long positions, or routes shorts to buy-to-cover.
        Supports both whole and fractional shares.

        Uses IBKR order state machine:
          - Filled -> success=True, filled=True
          - PendingSubmit / PreSubmitted / Submitted / PartiallyFilled -> success=True, in_flight=True
          - Cancelled / ApiCancelled / Inactive / Error -> success=False
        """
        # Short-position guard: negative shares means we are short — close by buying.
        if shares < 0:
            logger.info(
                "place_sell_order(%s): detected short position (%s shares). "
                "Routing to buy-to-cover.",
                ticker, shares,
            )
            return self.place_buy_to_cover_order(ticker, abs(shares))

        try:
            qty = int(shares) if float(shares).is_integer() else round(float(shares), 4)
            if qty <= 0:
                msg = f"Invalid share quantity for {ticker}: resolved={qty}"
                logger.error(msg)
                return {"success": False, "ticker": ticker, "error": msg}

            if not self.ib.isConnected():
                self.connect()

            contract = Stock(ticker, "SMART", "USD")
            self.ib.qualifyContracts(contract)

            rejection_errors = []

            def _on_err(reqId, errorCode, errorString, errContract):
                if errorCode in (201, 202, 203, 103, 110, 399):
                    rejection_errors.append(f"Error {errorCode}: {errorString}")

            self.ib.errorEvent += _on_err

            # Fractional quantities on IBKR cannot use LMT in some presets; use MKT for < 1 share
            use_limit = limit_price is not None and limit_price > 0 and qty >= 1
            if use_limit:
                lmt_px = round_to_tick(float(limit_price))
                order = LimitOrder("SELL", qty, lmt_px)
            else:
                order = MarketOrder("SELL", qty)
            order.tif = "DAY"
            trade = self.ib.placeOrder(contract, order)

            filled = False
            terminal_statuses = {"Cancelled", "ApiCancelled", "Inactive"}
            in_flight_statuses = {"PendingSubmit", "PreSubmitted", "Submitted", "PartiallyFilled"}
            polls = max(2, int(wait_seconds * 2))
            for _ in range(polls):
                self.ib.sleep(0.5)
                status = trade.orderStatus.status
                if status == "Filled":
                    filled = True
                    break
                if status in terminal_statuses or rejection_errors:
                    break

            self.ib.errorEvent -= _on_err

            status = trade.orderStatus.status
            if status in terminal_statuses or rejection_errors:
                log_messages = [f"{entry.status}: {entry.message}" for entry in trade.log if entry.message]
                log_details = "; ".join(log_messages + rejection_errors) or "Order rejected"
                return {
                    "success": False,
                    "filled": False,
                    "in_flight": False,
                    "status": status,
                    "ticker": ticker,
                    "order_id": str(getattr(trade.order, "orderId", "")),
                    "error": f"Order rejected/cancelled. Status: {status} ({log_details})",
                }

            if not filled:
                if status in in_flight_statuses:
                    return {
                        "success": True,
                        "filled": False,
                        "in_flight": True,
                        "status": status,
                        "ticker": ticker,
                        "shares": qty,
                        "order_id": str(getattr(trade.order, "orderId", "")),
                    }
                return {
                    "success": False,
                    "filled": False,
                    "in_flight": False,
                    "status": status,
                    "ticker": ticker,
                    "order_id": str(getattr(trade.order, "orderId", "")),
                    "error": f"Order did not fill. Status: {status}",
                }

            fill_price = 0.0
            fees = 0.0
            if trade.fills:
                fill_price = safe_float(trade.fills[-1].execution.price)
                fees = sum(
                    safe_float(f.commissionReport.commission)
                    for f in trade.fills
                    if getattr(f, 'commissionReport', None) and getattr(f.commissionReport, 'commission', None) is not None
                )
            else:
                self.ib.reqMarketDataType(3)
                mkt = self.ib.reqMktData(contract, "", True, False)
                self.ib.sleep(2)
                fill_price = safe_float(mkt.last) or safe_float(mkt.close)
                self.ib.cancelMktData(contract)

            return {
                "success": True,
                "filled": True,
                "in_flight": False,
                "status": "Filled",
                "ticker": ticker,
                "shares": qty,
                "price": round(fill_price, 4),
                "fees": round(fees, 4),
                "total_proceeds": round(fill_price * qty, 2),
                "order_id": str(getattr(trade.order, "orderId", "")),
            }
        except Exception as e:
            logger.error(f"Sell order failed for {ticker}: {e}")
            return {"success": False, "ticker": ticker, "error": str(e)}

    def place_buy_to_cover_order(self, ticker: str, shares: float) -> dict:
        """
        Closes a short position by placing a BUY order for `shares` shares.

        This is the mirror image of place_sell_order().  Call this directly
        when you know the position is short, or let place_sell_order() route
        here automatically when it receives a negative share count.
        """
        try:
            shares = int(abs(shares))   # safety — always positive
            if shares <= 0:
                msg = f"Invalid share quantity for {ticker}: resolved={shares}"
                logger.error(msg)
                return {"success": False, "ticker": ticker, "error": msg}

            if not self.ib.isConnected():
                self.connect()

            contract = Stock(ticker, "SMART", "USD")
            self.ib.qualifyContracts(contract)

            # BUY order to close the short
            order = MarketOrder("BUY", shares)
            order.tif = "DAY"  # Prevent IBKR order-preset TIF override (Error 10349)
            trade = self.ib.placeOrder(contract, order)

            # Wait up to 30 seconds for fill
            filled = False
            terminal_statuses = {"Cancelled", "Inactive"}
            for _ in range(60):   # 60 × 0.5 s = 30 s max
                self.ib.sleep(0.5)
                status = trade.orderStatus.status
                if status == "Filled":
                    filled = True
                    break
                if status in terminal_statuses:
                    break

            if not filled:
                status = trade.orderStatus.status
                log_messages = [f"{entry.status}: {entry.message}" for entry in trade.log if entry.message]
                log_details = "; ".join(log_messages) if log_messages else "No specific log message"
                if status not in terminal_statuses and status != "Filled":
                    try:
                        self.ib.cancelOrder(order)
                    except Exception:
                        pass
                return {"success": False, "ticker": ticker, "error": f"Buy-to-cover did not fill. Status: {status} ({log_details})"}

            fill_price = 0.0
            fees = 0.0
            if trade.fills:
                fill_price = safe_float(trade.fills[-1].execution.price)
                fees = sum(
                    safe_float(f.commissionReport.commission)
                    for f in trade.fills
                    if getattr(f, 'commissionReport', None) and getattr(f.commissionReport, 'commission', None) is not None
                )
            else:
                self.ib.reqMarketDataType(3)
                mkt = self.ib.reqMktData(contract, "", True, False)
                self.ib.sleep(2)
                fill_price = safe_float(mkt.last) or safe_float(mkt.close)
                self.ib.cancelMktData(contract)

            logger.info(
                "buy-to-cover filled: %s x %d @ %.4f",
                ticker, shares, fill_price,
            )
            return {
                "success": True,
                "ticker": ticker,
                "shares": shares,
                "price": round(fill_price, 4),
                "fees": round(fees, 4),
                # positive = cash paid to close the short (cost not proceeds)
                "total_proceeds": round(fill_price * shares, 2),
                "order_type": "buy_to_cover",
            }
        except Exception as e:
            logger.error(f"Buy-to-cover failed for {ticker}: {e}")
            return {"success": False, "ticker": ticker, "error": str(e)}
