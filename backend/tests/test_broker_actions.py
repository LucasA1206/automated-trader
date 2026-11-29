import os
import sys
import unittest
from unittest.mock import MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.modules.setdefault("ib_insync", MagicMock())

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database import Base
from models import Trade, SystemLog
from services.broker_actions import liquidate_all_positions, liquidate_single_position


class TestBrokerActions(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(bind=self.engine)
        self.db = self.Session()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(bind=self.engine)

    def test_liquidate_all_positions_closes_trade_and_cancels_orders(self):
        trade = Trade(
            ticker="AAPL",
            shares=5,
            buy_price=100.0,
            status="open",
            mode="paper",
        )
        self.db.add(trade)
        self.db.commit()

        mock_client = MagicMock()
        mock_client.connect.return_value = True
        mock_client.get_positions.return_value = [{"ticker": "AAPL", "shares": 5}]
        mock_client.place_sell_order.return_value = {
            "success": True,
            "ticker": "AAPL",
            "shares": 5,
            "price": 110.0,
            "fees": 1.0,
        }

        res = liquidate_all_positions(self.db, "paper", client_factory=lambda **_: mock_client)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(len(res["results"]), 1)
        mock_client.cancel_all_orders_for_ticker.assert_called_once_with("AAPL")
        mock_client.disconnect.assert_called_once()

        self.db.refresh(trade)
        self.assertEqual(trade.status, "closed")
        self.assertEqual(trade.pnl, 50.0)
        self.assertEqual(self.db.query(SystemLog).count(), 1)

    def test_liquidate_single_position_404_when_missing(self):
        mock_client = MagicMock()
        mock_client.connect.return_value = True
        mock_client.get_positions.return_value = []

        with self.assertRaises(HTTPException) as ctx:
            liquidate_single_position(self.db, "MSFT", "paper", client_factory=lambda **_: mock_client)
        self.assertEqual(ctx.exception.status_code, 404)
        mock_client.disconnect.assert_called_once()


if __name__ == "__main__":
    unittest.main()
