---
id: T3
title: Extract broker liquidation service from api_server.py
blocked_by: [T2]
status: pending
---

Move `sell_all_ibkr` and `sell_single_stock` business logic out of `backend/api_server.py` into `backend/services/broker_actions.py` with unit tests.
