import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from core.router import route, route_command_match
from core.router_basic import detect_datetime_question
from llm import chat
from tools import datetime_tools


class DatetimeToolsTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 10, 19, 20, 37, tzinfo=timezone(timedelta(hours=-3)))

    def test_time_question_uses_clock_without_any_ai(self):
        with (
            patch.object(datetime_tools, "local_datetime", return_value=self.now),
            patch.object(datetime_tools, "record_tool_use") as source,
            patch("core.router_conversation.chat_response", side_effect=AssertionError("Clock must stay local")),
            patch("core.router_conversation.select_read_action", side_effect=AssertionError("Clock must stay local")),
        ):
            for phrase in ("que horas São?", "que horas são agora?", "pode me dizer que horas são?", "qual é a hora?"):
                with self.subTest(phrase=phrase):
                    self.assertEqual(route(phrase)["response"], "Agora são 20:37.")
            self.assertEqual(route_command_match("que horas são?").result["response"], "Agora são 20:37.")
        source.assert_called_with("system.clock")

    def test_time_is_read_again_after_midnight(self):
        before = self.now.replace(hour=23, minute=59)
        after = before + timedelta(minutes=1)
        with patch.object(datetime_tools, "local_datetime", side_effect=[before, after]), patch.object(datetime_tools, "record_tool_use"):
            self.assertEqual(route("que horas são?")["response"], "Agora são 23:59.")
            self.assertEqual(route("que horas são?")["response"], "Agora são 00:00.")

    def test_date_and_weekday_are_local(self):
        with patch.object(datetime_tools, "local_datetime", return_value=self.now), patch.object(datetime_tools, "record_tool_use"):
            self.assertEqual(route("qual é a data de hoje?")["response"], "Hoje é 19/10/2026.")
            self.assertEqual(route("que dia da semana é hoje?")["response"], "Hoje é segunda-feira (19/10/2026).")

    def test_other_time_questions_are_not_answered_as_local_time(self):
        for phrase in ("que horas são em Tóquio?", "que horas é a reunião?", "me lembre às 15h30", "o que é um fuso horário?"):
            with self.subTest(phrase=phrase):
                self.assertIsNone(detect_datetime_question(phrase))

    def test_fast_chat_receives_clock_and_distinguishes_stale_history(self):
        with (
            patch.object(datetime_tools, "local_datetime", return_value=self.now),
            patch.object(chat, "_history_text", return_value="Axel disse: Continuam sendo 15h30."),
            patch.object(chat, "format_relevant_long_memory", return_value=""),
        ):
            prompt = chat._fast_cloud_chat_prompt("e agora?")
            context = datetime_tools.clock_context()
        self.assertIn("2026-10-19T20:37:00-03:00", prompt)
        self.assertIn("não verificação de fatos", prompt)
        self.assertIn("sem uma consulta atual", context)

