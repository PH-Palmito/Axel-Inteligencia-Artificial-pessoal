import unittest
from unittest.mock import patch

from core.conversation_reply import conversation_reply
from core.router import route


class OfflineCommandRoutingTests(unittest.TestCase):
    def test_commands_do_not_call_ai(self):
        cases = (
            ("abre o spotfy?", "open_app", "spotify"),
            ("abre o chrome?", "open_app", "chrome"),
            ("abrir calculadora?", "open_app", "calculadora"),
            ("abre o youtube?", "open_url", "https://www.youtube.com"),
            ("pesquise banana", "google_search", "banana"),
        )
        with patch("core.router_conversation.chat_response") as chat, patch(
            "core.router_conversation.select_read_action"
        ) as select:
            chat.side_effect = AssertionError("Routing must not call chat")
            select.side_effect = AssertionError("Routing must not call the AI selector")
            for phrase, intent, target in cases:
                with self.subTest(phrase=phrase):
                    result = route(phrase)
                    self.assertEqual(result["intent"], intent)
                    self.assertEqual(result["target"], target)
                    if intent == "respond":
                        self.assertNotIn("remoto", result["response"])
            chat.assert_not_called()
            select.assert_not_called()

    def test_greetings_use_generated_response(self):
        with patch("core.router_conversation.chat_response", return_value="Resposta gerada.") as chat, patch(
            "core.router_conversation.select_read_action", return_value=None
        ):
            self.assertEqual(route("salve")["response"], "Resposta gerada.")
            chat.assert_called_once_with("salve")
        self.assertEqual(conversation_reply("salve", lambda text: "Outra resposta."), "Outra resposta.")

    def test_factual_question_about_app_still_uses_chat(self):
        with patch("core.router_conversation.chat_response", return_value="Um aplicativo de música.") as chat:
            result = route("o que e chrome?")
        self.assertEqual(result["intent"], "respond")
        chat.assert_called_once()
