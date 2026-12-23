import json
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

from memory import adaptive_preferences
from memory.investment_report import investment_active_radar_brief
from tools import briefing_tools


class BriefingCacheTests(unittest.TestCase):
    def test_investment_brief_compares_with_previous_month_and_names_direction(self):
        snapshot = {"updated_at": datetime(2026, 10, 22, 16).timestamp(), "metric_map": {"patrimonio": "R$ 11.000,00"}}
        history = [{"date": "2026-09-14", "patrimonio_value": 10000.0}]
        with (
            patch.object(briefing_tools, "_today", return_value=date(2026, 10, 22)),
            patch.object(briefing_tools, "_current_hour", return_value=18),
            patch.object(briefing_tools, "load_investment_snapshot", return_value=snapshot),
            patch.object(briefing_tools, "_load_investment_history", return_value=history),
        ):
            result = briefing_tools._investment_brief()
        self.assertIn("subiu 10,0%", result)
        self.assertIn("último registro de setembro de 2026", result)

    def test_cached_facts_stay_identical_while_stock_wording_varies(self):
        canonical = "Agenda sem compromissos próximos. Carteira: R$ 123,45. Lembrete: reunião às 15h."
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            patch("memory.assistant_phrases.PHRASE_STATE_PATH", Path(tmpdir) / "phrases.json"),
            patch.object(briefing_tools, "BRIEFING_CACHE_PATH", Path(tmpdir) / "cache.json"),
            patch.object(briefing_tools, "_build_daily_briefing", return_value=canonical) as build,
        ):
            results = [briefing_tools.daily_briefing() for _ in range(3)]
            cached = json.loads((Path(tmpdir) / "cache.json").read_text(encoding="utf-8"))["text"]
        build.assert_called_once()
        self.assertEqual(cached, canonical)
        self.assertEqual(len(set(results)), 3)
        for result in results:
            self.assertIn("Carteira: R$ 123,45. Lembrete: reunião às 15h.", result)

    def test_daily_briefing_reuses_fresh_cache(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            cache_path = Path(temp_dir) / "briefing_cache.json"
            calls = []

            with (
                patch.object(briefing_tools, "BRIEFING_CACHE_PATH", cache_path),
                patch.object(briefing_tools, "time", return_value=1000),
                patch.object(briefing_tools, "_build_daily_briefing", side_effect=lambda: calls.append("build") or "Briefing novo"),
            ):
                first = briefing_tools.daily_briefing()
                second = briefing_tools.daily_briefing()

        self.assertEqual(first, "Briefing novo")
        self.assertEqual(second, "Briefing novo")
        self.assertEqual(calls, ["build"])

    def test_daily_briefing_refreshes_expired_cache(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            cache_path = Path(temp_dir) / "briefing_cache.json"
            cache_path.write_text(json.dumps({"created_at": 0, "text": "velho"}), encoding="utf-8")

            with (
                patch.object(briefing_tools, "BRIEFING_CACHE_PATH", cache_path),
                patch.object(briefing_tools, "time", return_value=1000),
                patch.object(briefing_tools, "_build_daily_briefing", return_value="novo"),
            ):
                result = briefing_tools.daily_briefing(ttl_seconds=10)

        self.assertEqual(result, "novo")

    def test_daily_briefing_ignores_old_content_version_cache(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            cache_path = Path(temp_dir) / "briefing_cache.json"
            cache_path.write_text(
                json.dumps({"created_at": 1000, "content_version": briefing_tools.BRIEFING_CONTENT_VERSION - 1, "text": "velho"}),
                encoding="utf-8",
            )

            with (
                patch.object(briefing_tools, "BRIEFING_CACHE_PATH", cache_path),
                patch.object(briefing_tools, "time", return_value=1001),
                patch.object(briefing_tools, "_build_daily_briefing", return_value="novo"),
            ):
                result = briefing_tools.daily_briefing(ttl_seconds=9999)

        self.assertEqual(result, "novo")

    def test_daily_briefing_can_bypass_cache(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            cache_path = Path(temp_dir) / "briefing_cache.json"
            cache_path.write_text(json.dumps({"created_at": 1000, "text": "cache"}), encoding="utf-8")

            with (
                patch.object(briefing_tools, "BRIEFING_CACHE_PATH", cache_path),
                patch.object(briefing_tools, "_build_daily_briefing", return_value="direto"),
            ):
                result = briefing_tools.daily_briefing(use_cache=False)

        self.assertEqual(result, "direto")

    def test_invalid_cache_is_ignored(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            cache_path = Path(temp_dir) / "briefing_cache.json"
            cache_path.write_text("{invalid", encoding="utf-8")

            with (
                patch.object(briefing_tools, "BRIEFING_CACHE_PATH", cache_path),
                patch.object(briefing_tools, "_build_daily_briefing", return_value="recuperado"),
            ):
                result = briefing_tools.daily_briefing()

        self.assertEqual(result, "recuperado")

    def test_daily_briefing_includes_explicit_day_focus(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with (
                patch.object(adaptive_preferences, "ADAPTIVE_PREFERENCES_PATH", Path(temp_dir) / "adaptive.json"),
                patch.object(briefing_tools, "_time_greeting", return_value="Bom dia."),
                patch.object(briefing_tools, "_climate_brief", return_value="Clima ok."),
                patch.object(briefing_tools, "_short_agenda_brief", return_value="Agenda livre."),
                patch.object(briefing_tools, "_investment_brief", return_value="Carteira monitorada."),
                patch.object(briefing_tools, "_dividend_agenda_brief", return_value=""),
                patch.object(briefing_tools, "_portfolio_radar_brief", return_value="Radar ok."),
                patch.object(briefing_tools, "todo_brief_summary", return_value="Proximo avanco sugerido: revisar agenda."),
                patch.object(briefing_tools, "_short_reminders_brief", return_value=""),
            ):
                result = briefing_tools.daily_briefing(use_cache=False)

        self.assertIn("Foco do dia: revisar agenda.", result)

    def test_daily_briefing_can_omit_greeting_for_startup_followup(self):
        with (
            patch.object(briefing_tools, "_time_greeting", return_value="Bom dia."),
            patch.object(briefing_tools, "_climate_brief", return_value="Clima ok."),
            patch.object(briefing_tools, "_short_agenda_brief", return_value="Agenda livre."),
            patch.object(briefing_tools, "_investment_brief", return_value="Carteira monitorada."),
            patch.object(briefing_tools, "_dividend_agenda_brief", return_value=""),
            patch.object(briefing_tools, "_portfolio_radar_brief", return_value="Radar ok."),
            patch.object(briefing_tools, "focus_brief_summary", return_value="Foco ok."),
            patch.object(briefing_tools, "_short_reminders_brief", return_value=""),
        ):
            result = briefing_tools.daily_briefing(use_cache=False, include_greeting=False)

        self.assertNotIn("Bom dia", result)
        self.assertTrue(result.startswith("Clima ok."))

    def test_daily_briefing_applies_adaptive_layout_rules(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with (
                patch.object(adaptive_preferences, "ADAPTIVE_PREFERENCES_PATH", Path(temp_dir) / "adaptive.json"),
                patch.object(briefing_tools, "_time_greeting", return_value="Bom dia."),
                patch.object(briefing_tools, "_climate_brief", return_value="Clima ok."),
                patch.object(briefing_tools, "_short_agenda_brief", return_value="Agenda livre."),
                patch.object(briefing_tools, "_investment_brief", return_value="Carteira monitorada."),
                patch.object(briefing_tools, "_dividend_agenda_brief", return_value=""),
                patch.object(briefing_tools, "_portfolio_radar_brief", return_value="Radar ok."),
                patch.object(briefing_tools, "focus_brief_summary", return_value="Foco do dia: revisar agenda."),
                patch.object(briefing_tools, "_short_reminders_brief", return_value=""),
                patch.object(adaptive_preferences, "remember_operational_preference"),
            ):
                adaptive_preferences.maybe_handle_adaptive_preference_request("tira foco do dia do briefing")
                adaptive_preferences.maybe_handle_adaptive_preference_request("coloca agenda primeiro no briefing")
                result = briefing_tools.daily_briefing(use_cache=False)

        self.assertTrue(result.startswith("Agenda livre."))
        self.assertNotIn("Foco do dia", result)

    def test_daily_briefing_applies_complete_adaptive_order(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with (
                patch.object(adaptive_preferences, "ADAPTIVE_PREFERENCES_PATH", Path(temp_dir) / "adaptive.json"),
                patch.object(briefing_tools, "_time_greeting", return_value="Bom dia."),
                patch.object(briefing_tools, "_climate_brief", return_value="Clima ok."),
                patch.object(briefing_tools, "_short_agenda_brief", return_value="Agenda livre."),
                patch.object(briefing_tools, "_investment_brief", return_value="Carteira monitorada."),
                patch.object(briefing_tools, "_is_b3_market_day", return_value=True),
                patch.object(briefing_tools, "_today", return_value=date(2026, 6, 3)),
                patch.object(
                    briefing_tools,
                    "load_investment_snapshot",
                    return_value={"updated_at": datetime(2026, 6, 3, 12).timestamp()},
                ),
                patch.object(briefing_tools, "_dividend_agenda_brief", return_value="Dividendos."),
                patch.object(briefing_tools, "_portfolio_radar_brief", return_value="Radar ok."),
                patch.object(briefing_tools, "focus_brief_summary", return_value="Foco ok."),
                patch.object(briefing_tools, "_short_reminders_brief", return_value="Lembretes."),
                patch.object(adaptive_preferences, "remember_operational_preference"),
            ):
                adaptive_preferences.maybe_handle_adaptive_preference_request(
                    "briefing nessa ordem: agenda, clima, carteira, foco"
                )
                result = briefing_tools.daily_briefing(use_cache=False)

        agenda_pos = result.index("Agenda livre.")
        climate_pos = result.index("Clima ok.")
        wallet_pos = result.index("Carteira monitorada.")
        focus_pos = result.index("Foco ok.")
        self.assertLess(agenda_pos, climate_pos)
        self.assertLess(climate_pos, wallet_pos)
        self.assertLess(wallet_pos, focus_pos)

    def test_daily_briefing_uses_current_adaptive_context(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with (
                patch.object(adaptive_preferences, "ADAPTIVE_PREFERENCES_PATH", Path(temp_dir) / "adaptive.json"),
                patch.object(briefing_tools, "_time_greeting", return_value="Bom dia."),
                patch.object(briefing_tools, "_climate_brief", return_value="Clima ok."),
                patch.object(briefing_tools, "_short_agenda_brief", return_value="Agenda livre."),
                patch.object(briefing_tools, "_investment_brief", return_value="Carteira monitorada."),
                patch.object(briefing_tools, "_is_b3_market_day", return_value=True),
                patch.object(briefing_tools, "_today", return_value=date(2026, 6, 3)),
                patch.object(
                    briefing_tools,
                    "load_investment_snapshot",
                    return_value={"updated_at": datetime(2026, 6, 3, 12).timestamp()},
                ),
                patch.object(briefing_tools, "_dividend_agenda_brief", return_value="Dividendos."),
                patch.object(briefing_tools, "_portfolio_radar_brief", return_value="Radar ok."),
                patch.object(briefing_tools, "focus_brief_summary", return_value="Foco ok."),
                patch.object(briefing_tools, "_short_reminders_brief", return_value=""),
                patch.object(adaptive_preferences, "remember_operational_preference"),
            ):
                adaptive_preferences.maybe_handle_adaptive_preference_request(
                    "quando eu estiver estudando tira radar do briefing"
                )
                normal = briefing_tools.daily_briefing(use_cache=False)
                adaptive_preferences.maybe_handle_adaptive_preference_request("estou estudando")
                studying = briefing_tools.daily_briefing(use_cache=False)

        self.assertIn("Radar ok.", normal)
        self.assertNotIn("Radar ok.", studying)

    def test_focus_brief_summary_has_fallback_when_no_task_exists(self):
        with patch.object(briefing_tools, "todo_brief_summary", return_value="Sem tarefas em aberto de destaque."):
            result = briefing_tools.focus_brief_summary()

        self.assertEqual(
            result,
            "Foco do dia: escolha uma prioridade curta e finalize antes de abrir novas frentes.",
        )

    def test_investment_brief_reports_daily_change_on_market_day(self):
        snapshot = {
            "updated_at": datetime(2026, 6, 3, 11).timestamp(),
            "metric_map": {"patrimonio": "R$ 10.500,00", "rentabilidade": "12,00%"},
        }
        history = [{"date": "2026-06-02", "patrimonio_value": 10000.0, "rentabilidade_percent": 11.0}]

        with (
            patch.object(briefing_tools, "_today", return_value=date(2026, 6, 3)),
            patch.object(briefing_tools, "_current_hour", return_value=11),
            patch.object(briefing_tools, "load_investment_snapshot", return_value=snapshot),
            patch.object(briefing_tools, "_load_investment_history", return_value=history),
        ):
            result = briefing_tools._investment_brief()

        self.assertEqual(result, "Mercado segue em alta para sua carteira, 5,0%.")

    def test_investment_brief_reports_close_after_market(self):
        snapshot = {"updated_at": datetime(2026, 6, 3, 16).timestamp(), "metric_map": {"patrimonio": "R$ 9.800,00"}}
        history = [{"date": "2026-06-02", "patrimonio_value": 10000.0}]

        with (
            patch.object(briefing_tools, "_today", return_value=date(2026, 6, 3)),
            patch.object(briefing_tools, "_current_hour", return_value=18),
            patch.object(briefing_tools, "load_investment_snapshot", return_value=snapshot),
            patch.object(briefing_tools, "_load_investment_history", return_value=history),
        ):
            result = briefing_tools._investment_brief()

        self.assertEqual(result, "Mercado fechou em baixa para sua carteira, 2,0%.")

    def test_investment_brief_reports_week_change_on_friday(self):
        snapshot = {"updated_at": datetime(2026, 6, 5, 16).timestamp(), "metric_map": {"patrimonio": "R$ 10.700,00"}}
        history = [
            {"date": "2026-06-01", "patrimonio_value": 10000.0},
            {"date": "2026-06-04", "patrimonio_value": 10300.0},
        ]

        with (
            patch.object(briefing_tools, "_today", return_value=date(2026, 6, 5)),
            patch.object(briefing_tools, "_current_hour", return_value=18),
            patch.object(briefing_tools, "load_investment_snapshot", return_value=snapshot),
            patch.object(briefing_tools, "_load_investment_history", return_value=history),
        ):
            result = briefing_tools._investment_brief()

        self.assertEqual(result, "Carteira fechou a semana em alta, 7,0%.")

    def test_investment_brief_uses_visible_variation_when_history_is_missing(self):
        snapshot = {
            "updated_at": datetime(2026, 6, 10, 16).timestamp(),
            "metric_map": {
                "patrimonio": "R$ 7.983,36",
                "valor investido": "R$ 8.981,00",
                "variacao": "-11.11%",
                "rentabilidade": "11,94%",
            }
        }

        with (
            patch.object(briefing_tools, "_today", return_value=date(2026, 6, 10)),
            patch.object(briefing_tools, "_current_hour", return_value=18),
            patch.object(briefing_tools, "load_investment_snapshot", return_value=snapshot),
            patch.object(briefing_tools, "_load_investment_history", return_value=[]),
        ):
            result = briefing_tools._investment_brief()

        self.assertEqual(
            result,
            "Carteira está abaixo do valor investido em 11,1%; ainda falta histórico diário para comparar com ontem.",
        )

    def test_investment_brief_never_reports_current_market_with_stale_snapshot(self):
        snapshot = {
            "updated_at": datetime(2026, 6, 2, 16).timestamp(),
            "metric_map": {"patrimonio": "R$ 10.000,00"},
        }

        with (
            patch.object(briefing_tools, "_today", return_value=date(2026, 6, 3)),
            patch.object(briefing_tools, "load_investment_snapshot", return_value=snapshot),
        ):
            result = briefing_tools._investment_brief()

        self.assertEqual(
            result,
            "Carteira desatualizada; é preciso atualizar antes de informar a variação de hoje.",
        )

    def test_previous_snapshot_reports_saved_values_without_current_market_claim(self):
        snapshot = {
            "updated_at": datetime(2026, 10, 16, 22).timestamp(),
            "monthly_received_dividends": {"2026-10": 24.76},
            "metric_map": {
                "patrimonio": "R$ 10.976,74", "valor investido": "R$ 11.205,52",
                "rentabilidade": "-2,04%", "proventos": "R$ 930,17",
            },
        }
        with (
            patch.object(briefing_tools, "_today", return_value=date(2026, 10, 17)),
            patch.object(briefing_tools, "load_investment_snapshot", return_value=snapshot),
            patch.object(briefing_tools, "_load_investment_history") as history,
        ):
            result = briefing_tools._investment_brief()
        for value in ("-2,0%", "R$ 24,76"):
            self.assertIn(value, result)
        self.assertNotIn("16/10/2026", result)
        self.assertNotIn("R$ 10.976,74", result)
        self.assertNotIn("R$ 11.205,52", result)
        self.assertNotIn("R$ 930,17", result)
        self.assertNotIn("Mercado segue", result)
        self.assertNotIn("é preciso atualizar", result)
        history.assert_not_called()

    def test_saved_values_omit_invalid_metrics_and_retain_zero(self):
        with patch.object(briefing_tools, "_today", return_value=date(2026, 10, 17)):
            result = briefing_tools._saved_investment_values_brief({
                "monthly_received_dividends": {"2026-10": 0},
                "metric_map": {"patrimonio": "R$ 100,00", "rentabilidade": "Análise", "proventos": "R$ 999,00"}
            })
        self.assertNotIn("data confirmada", result)
        self.assertNotIn("R$ 100,00", result)
        self.assertIn("proventos recebidos neste mês de R$ 0,00", result)
        self.assertNotIn("rentabilidade", result)

    def test_weekend_brief_reports_saved_values_without_crypto(self):
        snapshot = {"updated_at": datetime(2026, 10, 17, 11).timestamp(),
                    "metric_map": {"patrimonio": "R$ 100,00", "valor investido": "R$ 80,00"}}
        with (
            patch.object(briefing_tools, "_today", return_value=date(2026, 10, 17)),
            patch.object(briefing_tools, "load_investment_snapshot", return_value=snapshot),
        ):
            result = briefing_tools._investment_brief()
        self.assertIn("variação de 25,0%", result)
        self.assertNotIn("R$", result)
        self.assertNotIn("17/10/2026", result)

    def test_saved_brief_prioritizes_variation_and_omits_portfolio_amounts(self):
        result = briefing_tools._saved_investment_values_brief({
            "updated_at": datetime(2026, 10, 17, 11).timestamp(),
            "metric_map": {"patrimonio": "R$ 100,00", "valor investido": "R$ 80,00",
                           "variacao": "-4,5%", "rentabilidade": "12,0%"},
        })
        self.assertIn("variação de -4,5%", result)
        self.assertNotIn("12,0%", result)
        self.assertNotIn("R$", result)

    def test_yesterday_snapshot_inside_refresh_interval_is_not_called_overdue(self):
        snapshot = {"updated_at": datetime(2026, 10, 16, 22).timestamp()}
        with (
            patch.object(briefing_tools, "INVESTMENT_BACKGROUND_REFRESH_ENABLED", True),
            patch.object(briefing_tools, "_today", return_value=date(2026, 10, 17)),
            patch.object(briefing_tools, "time", return_value=datetime(2026, 10, 17, 11, 21).timestamp()),
            patch.object(briefing_tools, "load_investment_snapshot", return_value=snapshot),
            patch.object(briefing_tools, "_load_investment_history") as history,
        ):
            result = briefing_tools._investment_brief()
        self.assertNotIn("16/10/2026", result)
        self.assertIn("intervalo de 15 horas", result)
        self.assertNotIn("é preciso atualizar", result)
        history.assert_not_called()

    def test_yesterday_snapshot_at_refresh_deadline_still_needs_update(self):
        with (
            patch.object(briefing_tools, "INVESTMENT_BACKGROUND_REFRESH_ENABLED", True),
            patch.object(briefing_tools, "_today", return_value=date(2026, 10, 17)),
            patch.object(briefing_tools, "time", return_value=datetime(2026, 10, 17, 13).timestamp()),
        ):
            result = briefing_tools._investment_freshness_notice(
                {"updated_at": datetime(2026, 10, 16, 22).timestamp()}
            )
        self.assertIn("é preciso atualizar", result)

    def test_yesterday_snapshot_with_automatic_refresh_disabled_keeps_notice(self):
        with (
            patch.object(briefing_tools, "INVESTMENT_BACKGROUND_REFRESH_ENABLED", False),
            patch.object(briefing_tools, "_today", return_value=date(2026, 10, 17)),
            patch.object(briefing_tools, "time", return_value=datetime(2026, 10, 17, 11).timestamp()),
        ):
            result = briefing_tools._investment_freshness_notice(
                {"updated_at": datetime(2026, 10, 16, 22).timestamp()}
            )
        self.assertIn("é preciso atualizar", result)

    def test_closed_market_brief_keeps_dividend_agenda_but_skips_radar(self):
        with (
            patch.object(briefing_tools, "_today", return_value=date(2026, 6, 4)),
            patch.object(briefing_tools, "_time_greeting", return_value="Bom dia."),
            patch.object(briefing_tools, "_climate_brief", return_value="Clima ok."),
            patch.object(briefing_tools, "_short_agenda_brief", return_value="Agenda livre."),
            patch.object(briefing_tools, "load_investment_snapshot", return_value={"metric_map": {}}),
            patch.object(briefing_tools, "_dividend_agenda_brief", return_value="Dividendos."),
            patch.object(briefing_tools, "_portfolio_radar_brief", return_value="Radar."),
            patch.object(briefing_tools, "focus_brief_summary", return_value="Foco ok."),
            patch.object(briefing_tools, "_short_reminders_brief", return_value=""),
        ):
            result = briefing_tools.daily_briefing(use_cache=False)

        self.assertNotIn("Carteira em pausa", result)
        self.assertNotIn("bolsa", result.lower())
        self.assertNotIn("fii", result.lower())
        self.assertIn("Dividendos.", result)
        self.assertNotIn("Radar.", result)

    def test_closed_market_brief_keeps_crypto_when_comparable(self):
        snapshot = {
            "updated_at": datetime(2026, 6, 4, 12).timestamp(),
            "asset_positions": {"BTC": {"category": "Criptomoedas", "balance": "R$ 1.050,00"}},
        }
        history = [{"date": "2026-06-03", "crypto_balance_value": 1000.0}]

        with (
            patch.object(briefing_tools, "_today", return_value=date(2026, 6, 4)),
            patch.object(briefing_tools, "load_investment_snapshot", return_value=snapshot),
            patch.object(briefing_tools, "_load_investment_history", return_value=history),
        ):
            result = briefing_tools._investment_brief()

        self.assertEqual(result, "Cripto na carteira subiu 5,0% desde o ultimo snapshot.")

    def test_dividend_agenda_brief_uses_one_week_window(self):
        calls = []

        def fake_dividend_brief(**kwargs):
            calls.append(kwargs)
            return "Dividendos proximos: PETR4 paga JCP em 22/06."

        with (
            patch.object(briefing_tools, "_today", return_value=date(2026, 6, 17)),
            patch.object(briefing_tools, "format_upcoming_dividend_brief", side_effect=fake_dividend_brief),
        ):
            result = briefing_tools._dividend_agenda_brief()

        self.assertIn("PETR4", result)
        self.assertEqual(calls[0]["limit"], briefing_tools.DIVIDEND_AGENDA_SCAN_LIMIT)
        self.assertEqual(calls[0]["max_days_until_payment"], 7)
        self.assertEqual(calls[0]["today"], date(2026, 6, 17))

    def test_dividend_notice_is_announced_once_then_repeats_on_the_eve(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            state_path = Path(temp_dir) / "briefing_signal_state.json"
            notice = "Dividendos próximos: PETR4 paga JCP em 21/09."
            with patch.object(briefing_tools, "BRIEFING_SIGNAL_STATE_PATH", state_path):
                first = briefing_tools._new_dividend_agenda_brief(notice, today=date(2026, 9, 16))
                repeated = briefing_tools._new_dividend_agenda_brief(notice, today=date(2026, 9, 17))
                eve = briefing_tools._new_dividend_agenda_brief(notice, today=date(2026, 9, 20))
                same_eve = briefing_tools._new_dividend_agenda_brief(notice, today=date(2026, 9, 20))
                payment = briefing_tools._new_dividend_agenda_brief(notice, today=date(2026, 9, 21))
                same_payment = briefing_tools._new_dividend_agenda_brief(notice, today=date(2026, 9, 21))

        self.assertIn("PETR4", first)
        self.assertEqual(repeated, "")
        self.assertIn("PETR4", eve)
        self.assertEqual(same_eve, "")
        self.assertIn("PETR4", payment)
        self.assertEqual(same_payment, "")

    def test_cached_briefing_does_not_repeat_announced_dividend(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with (
                patch.object(briefing_tools, "BRIEFING_SIGNAL_STATE_PATH", Path(temp_dir) / "signals.json"),
                patch.object(briefing_tools, "BRIEFING_CACHE_PATH", Path(temp_dir) / "cache.json"),
                patch.object(briefing_tools, "_today", return_value=date(2026, 10, 19)),
                patch.object(briefing_tools, "_build_daily_briefing", side_effect=lambda: "Resumo. " + briefing_tools._new_dividend_agenda_brief("Dividendos próximos: VGIA11 paga em 20/10.")),
            ):
                first = briefing_tools.daily_briefing()
                second = briefing_tools.daily_briefing()
        self.assertIn("VGIA11", first)
        self.assertEqual(second, "Resumo.")

    def test_monthly_dividends_do_not_use_total_or_previous_month(self):
        with patch.object(briefing_tools, "_today", return_value=date(2026, 11, 1)):
            result = briefing_tools._monthly_dividend_brief({
                "monthly_received_dividends": {"2026-10": 100},
                "metric_map": {"proventos": "R$ 999,00"},
            })
        self.assertEqual(result, "")

    def test_future_month_zero_from_old_capture_is_not_reported_as_received(self):
        with patch.object(briefing_tools, "_today", return_value=date(2026, 11, 1)):
            result = briefing_tools._monthly_dividend_brief({
                "updated_at": datetime(2026, 10, 17, 12).timestamp(),
                "monthly_received_dividends": {"2026-10": 24.76, "2026-11": 0},
            })
        self.assertEqual(result, "")

    def test_previously_announced_entries_do_not_hide_other_payments(self):
        notice = "Dividendos próximos: VGIA11 paga em 20/10; XPML11 paga em 23/10; SNEL11 paga em 23/10."
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch.object(briefing_tools, "BRIEFING_SIGNAL_STATE_PATH", Path(temp_dir) / "signals.json"):
                first = briefing_tools._new_dividend_agenda_brief(notice, today=date(2026, 10, 17))
                second = briefing_tools._new_dividend_agenda_brief(notice, today=date(2026, 10, 17))
        self.assertIn("VGIA11", first)
        self.assertIn("XPML11", first)
        self.assertEqual(second, "Dividendos próximos: SNEL11 paga em 23/10.")

    def test_radar_does_not_repeat_dividend_already_shown_in_briefing(self):
        radar = (
            "Radar da carteira: alertas ativos: atenção em BBAS3, PETR4; "
            "volatilidade: BBSE3 em alta de 12,0%; PETR4 paga JCP em 21/09."
        )

        result = briefing_tools._radar_without_dividend_repeats(radar)

        self.assertIn("atenção em BBAS3, PETR4", result)
        self.assertIn("volatilidade", result)
        self.assertNotIn("paga JCP", result)

    def test_portfolio_radar_brief_uses_one_week_dividend_window(self):
        calls = []

        def fake_radar_brief(**kwargs):
            calls.append(kwargs)
            return "Radar da carteira: alertas ativos: PETR4 paga JCP em 22/06."

        with (
            patch.object(briefing_tools, "_today", return_value=date(2026, 6, 17)),
            patch.object(briefing_tools, "format_investment_active_radar_brief", side_effect=fake_radar_brief),
        ):
            result = briefing_tools._portfolio_radar_brief()

        self.assertIn("PETR4", result)
        self.assertEqual(calls[0]["max_days_until_dividend"], 7)
        self.assertEqual(calls[0]["today"], date(2026, 6, 17))

    def test_portfolio_radar_fallback_uses_one_week_dividend_window(self):
        calls = []

        def fake_report(**kwargs):
            calls.append(kwargs)
            return "Relatório financeiro. Próximo dividendo no radar: PETR4 paga JCP em 22/06. Leitura geral: sem alerta crítico novo salvo agora."

        with (
            patch.object(briefing_tools, "_today", return_value=date(2026, 6, 17)),
            patch.object(briefing_tools, "format_investment_active_radar_brief", side_effect=RuntimeError("sem radar")),
            patch.object(briefing_tools, "format_investment_financial_report", side_effect=fake_report),
        ):
            result = briefing_tools._portfolio_radar_brief()

        self.assertIn("PETR4", result)
        self.assertEqual(calls[0]["max_days_until_dividend"], 7)
        self.assertEqual(calls[0]["today"], date(2026, 6, 17))

    def test_active_radar_filters_far_dividend_before_selecting_brief_item(self):
        events = [
            {"ticker": "PETR4", "event": {"payment_date": "2026-08-20", "label": "JCP"}},
            {"ticker": "BBAS3", "event": {"payment_date": "2026-06-22", "label": "JCP"}},
        ]

        result = investment_active_radar_brief(
            {"updated_at": 1, "summary": "ok"},
            portfolio_attention_items=lambda _snapshot: [],
            portfolio_items_above_ceiling=lambda _snapshot: [],
            material_price_ceiling_items=lambda items: items,
            volatility_alert_items=lambda _snapshot: [],
            portfolio_dividend_schedule=lambda _snapshot, limit=1: events[:limit],
            format_dividend_event_brief=lambda ticker, event: f"{ticker} paga {event['label']} em {event['payment_date']}",
            portfolio_news_digest=lambda *_args, **_kwargs: [],
            compact_report_news=lambda text: text,
            format_percent=lambda value, digits=1: str(value),
            max_days_until_dividend=7,
            today=date(2026, 6, 17),
        )

        self.assertIn("BBAS3", result)
        self.assertNotIn("PETR4", result)


if __name__ == "__main__":
    unittest.main()
