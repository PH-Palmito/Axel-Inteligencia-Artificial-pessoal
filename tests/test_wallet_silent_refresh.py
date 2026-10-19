import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from memory import public_wallet_refresh as wallet
from tools import investment_tools


class SilentWalletRefreshTests(unittest.TestCase):
    def test_collection_uses_only_dedicated_profile_and_has_no_window(self):
        with tempfile.TemporaryDirectory() as temp:
            profile = str(Path(temp) / "wallet")
            playwright = MagicMock()
            context = playwright.chromium.launch_persistent_context.return_value
            page = context.pages[0]
            page.locator.return_value.inner_text.return_value = "Patrimônio total R$ 100,00"
            page.get_by_text.return_value.first.count.return_value = 0
            with (
                patch.object(wallet, "WALLET_PLAYWRIGHT_ENABLED", True),
                patch.object(wallet, "WALLET_PLAYWRIGHT_USER_DATA_DIR", profile),
                patch.object(wallet, "EDGE_USER_DATA_DIR", "personal-edge-profile"),
                patch("playwright.sync_api.sync_playwright") as factory,
            ):
                factory.return_value.__enter__.return_value = playwright
                result = wallet._run_playwright_wallet_text("https://investidor10.com.br/wallet/my-wallet")
            self.assertIn("Patrimônio", result)
            launch = playwright.chromium.launch_persistent_context
            launch.assert_called_once()
            self.assertEqual(launch.call_args.kwargs["user_data_dir"], profile)
            self.assertTrue(launch.call_args.kwargs["headless"])
            context.close.assert_called_once()

    def test_private_failure_does_not_fall_back_to_personal_browser(self):
        with (
            patch.object(wallet, "_private_wallet_url", return_value="https://investidor10.com.br/wallet/my-wallet"),
            patch.object(wallet, "load_investment_snapshot", return_value={}),
            patch.object(wallet, "_run_playwright_wallet_dump", side_effect=RuntimeError("Login expirou")),
            patch.object(wallet, "_run_headless_wallet_dump") as personal_browser,
        ):
            with self.assertRaisesRegex(RuntimeError, "Login expirou"):
                wallet.refresh_private_wallet_snapshot()
        personal_browser.assert_not_called()

    def test_background_failure_preserves_snapshot_and_notifies_once(self):
        saved = {"updated_at": 123, "source": "investidor10_private_wallet"}
        with (
            patch.object(investment_tools, "_BACKGROUND_REFRESH_ERROR", ""),
            patch.object(investment_tools, "_BACKGROUND_REFRESH_ATTEMPT_AT", 0),
            patch.object(investment_tools, "load_investment_snapshot", return_value=saved),
            patch.object(investment_tools, "is_wallet_snapshot_stale", return_value=True),
            patch.object(investment_tools, "refresh_wallet_snapshot_auto", side_effect=RuntimeError("Login expirou")),
            patch.object(investment_tools, "_run_background_portfolio_monitor") as monitor,
            patch("memory.ui_state.append_ui_notification") as notice,
        ):
            self.assertEqual(investment_tools._background_refresh_once(), saved)
            self.assertEqual(investment_tools._background_refresh_once(), saved)
            self.assertEqual(investment_tools.investment_background_refresh_status()["last_error"], "Login expirou")
            notice.assert_called_once()
            monitor.assert_not_called()

    def test_success_clears_previous_error_and_invalidates_caches(self):
        fresh = {"updated_at": 456}
        with (
            patch.object(investment_tools, "_BACKGROUND_REFRESH_ERROR", "Login expirou"),
            patch.object(investment_tools, "_BACKGROUND_REFRESH_ATTEMPT_AT", 0),
            patch.object(investment_tools, "load_investment_snapshot", return_value={}),
            patch.object(investment_tools, "is_wallet_snapshot_stale", side_effect=[True, False]),
            patch.object(investment_tools, "refresh_wallet_snapshot_auto", return_value=fresh),
            patch.object(investment_tools, "_clear_investment_caches") as clear,
            patch.object(investment_tools, "_run_background_portfolio_monitor"),
        ):
            self.assertEqual(investment_tools._background_refresh_once(), fresh)
            self.assertEqual(investment_tools.investment_background_refresh_status()["last_error"], "")
            clear.assert_called_once()


if __name__ == "__main__":
    unittest.main()
