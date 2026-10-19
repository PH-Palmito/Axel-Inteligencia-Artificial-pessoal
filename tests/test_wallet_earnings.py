import unittest
from datetime import date
from unittest.mock import Mock

from memory.wallet_earnings import collect_wallet_earnings
from memory.investment_dividends import upcoming_dividend_brief


class WalletEarningsTests(unittest.TestCase):
    def test_monthly_received_is_not_total_or_future(self):
        data = {"2026": {"months": [{"month": "2026-10", "amount": 24.76}, {"month": "2026-11", "amount": 0}]}}
        target = {}
        collect_wallet_earnings(target, "/earnings/barchart/1/received", data)
        collect_wallet_earnings(target, "/earnings/barchart/1/future", {"2026": {"months": [{"month": "2026-10", "amount": 1000}]}})
        self.assertEqual(target["monthly_received_dividends"], {"2026-10": 24.76, "2026-11": 0})

    def test_wallet_agenda_deduplicates_and_filters_before_limiting(self):
        target = {}
        rows = [
            {"ticker": "PETR4", "date_payment_original": "2026-12-21T03:00:00Z", "type": "JSCP"},
            {"ticker": "VGIA11", "date_payment_original": "2026-10-20T03:00:00Z", "type": "Dividendos"},
            {"ticker": "BTCI11", "date_payment_original": "2026-10-15T03:00:00Z", "type": "Dividendos"},
        ]
        for _ in range(2):
            collect_wallet_earnings(target, "/earnings/list/1", {"table": {"data": rows}})
        self.assertEqual(len(target["wallet_dividend_schedule"]), 3)
        fundamentals = Mock(side_effect=AssertionError("Wallet agenda should use saved data"))
        result = upcoming_dividend_brief(target, rank_portfolio_positions=Mock(), ensure_asset_fundamentals=fundamentals,
                                         limit=1, max_days_until_payment=7, today=date(2026, 10, 17))
        self.assertEqual(result, "Dividendos próximos: VGIA11 paga Dividendos em 20/10.")
        fundamentals.assert_not_called()
