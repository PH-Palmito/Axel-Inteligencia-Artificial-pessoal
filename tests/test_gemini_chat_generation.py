import json
import unittest
from contextvars import ContextVar
from unittest.mock import patch

import requests

from llm import chat, gemini_client, ollama_client


class GeminiChatGenerationTests(unittest.TestCase):
    def test_flash_reserves_output_for_answer_without_changing_other_models(self):
        config = gemini_client._generation_config("gemini-2.5-flash", 162, 0.3)
        self.assertEqual(config["thinkingConfig"], {"thinkingBudget": 0})
        self.assertGreaterEqual(config["maxOutputTokens"], 512)
        self.assertNotIn("thinkingConfig", gemini_client._generation_config("gemini-2.5-pro", 1024, 0.3))
        new_config = gemini_client._generation_config("gemini-3.8-flash", 162, 0.3)
        self.assertNotIn("temperature", new_config)
        self.assertEqual(new_config["thinkingConfig"], {"thinkingLevel": "low"})
        self.assertGreaterEqual(new_config["maxOutputTokens"], 2048)

    def test_stream_rejects_truncated_answer_even_after_receiving_text(self):
        events = [
            {"candidates": [{"content": {"parts": [{"text": "Eu sou seu assist."}]}}]},
            {"candidates": [{"finishReason": "MAX_TOKENS"}]},
        ]
        with patch.object(gemini_client, "GEMINI_API_KEY", "test"), patch.object(gemini_client, "cloud_session") as pooled:
            pooled.return_value.post.return_value.iter_lines.return_value = [
                "data: " + json.dumps(event) for event in events
            ]
            with self.assertRaisesRegex(RuntimeError, "limite de tokens"):
                gemini_client.ask_gemini_model("oq vc faz?", on_text_chunk=lambda _: None)

    def test_non_streaming_rejects_truncation_and_ignores_thought_parts(self):
        with self.assertRaisesRegex(RuntimeError, "limite de tokens"):
            gemini_client._extract_gemini_text({"candidates": [{
                "finishReason": "MAX_TOKENS", "content": {"parts": [{"text": "Eu sou seu assist."}]},
            }]})
        self.assertEqual(gemini_client._extract_gemini_text({"candidates": [{"content": {"parts": [
            {"thought": True, "text": "Internal thought"}, {"text": "Boa tarde!"},
        ]}}]}), "Boa tarde!")

    def test_greetings_are_valid_but_generic_answers_to_questions_are_rejected(self):
        self.assertFalse(chat._looks_generic_or_wrong("Boa tarde! Como posso ajudar?", "boa tarde"))
        self.assertFalse(chat._looks_like_echo("boa tarde", "Boa tarde!"))
        self.assertFalse(chat._looks_like_echo("boa tarde", "Boa tarde. Como posso ajudar?"))
        self.assertTrue(chat._looks_generic_or_wrong("Como posso ajudar?", "como funciona TCP?"))
        self.assertTrue(chat._looks_like_echo("como funciona TCP?", "Como funciona TCP?"))
        self.assertFalse(chat._looks_generic_or_wrong(
            "Sou o Axel, seu assistente pessoal. Estou aqui para ajudar com tarefas e responder perguntas.",
            "oq vc faz?",
        ))

    def test_failed_secondary_provider_preserves_primary_quota_error(self):
        response = requests.Response()
        response.status_code = 429
        error = requests.HTTPError(response=response)
        with patch.object(ollama_client, "_should_prefer_gemini", return_value=True), patch.object(
            ollama_client, "_should_try_nvidia", return_value=True
        ), patch.object(ollama_client, "ask_gemini_model", side_effect=error), patch.object(
            ollama_client, "ask_nvidia_model", side_effect=RuntimeError("secondary failed")
        ):
            with self.assertRaises(requests.HTTPError) as caught:
                ollama_client.ask_model("boa tarde", provider="cloud")
        self.assertIs(caught.exception, error)

    def test_quota_failure_is_reported_only_for_current_input(self):
        response = requests.Response()
        response.status_code = 429
        with patch.object(chat, "_CHAT_FAILURE", ContextVar("test_chat_failure", default=("", ""))), patch.dict(
            chat.PREFERENCES, {"chat_enabled": True, "ai_text_provider": "cloud"}
        ), patch.object(chat, "GEMINI_API_KEY", "test"), patch.object(
            chat, "GEMINI_COMPLEX_CHAT_ENABLED", True
        ), patch.object(chat, "ask_model", side_effect=requests.HTTPError(response=response)):
            self.assertIsNone(chat.chat_response("boa tarde"))
            self.assertIn("429", chat.chat_failure_message("boa tarde"))
            self.assertEqual(chat.chat_failure_message("oq vc faz?"), "")


if __name__ == "__main__":
    unittest.main()
