import json
import unittest
from unittest.mock import patch

from core.router import route
from llm import action_selector


class SemanticMediaSelectionTests(unittest.TestCase):
    def setUp(self):
        for target, value in (
            ("load_voice_preferences", {"ai_text_provider": "cloud"}),
            ("GEMINI_API_KEY", "test"),
            ("NVIDIA_API_KEY", ""),
        ):
            mock = patch.object(action_selector, target, **({"return_value": value} if target == "load_voice_preferences" else {"new": value}))
            mock.start()
            self.addCleanup(mock.stop)
        memory = patch("memory.long_memory.format_relevant_long_memory", return_value="Contexto aprendido.")
        memory.start()
        self.addCleanup(memory.stop)

    def test_router_can_select_media_without_fixed_phrase(self):
        answer = json.dumps({"name": "media_play", "arguments": {}, "confidence": 0.95})
        with patch.object(action_selector, "ask_model", return_value=answer) as model:
            result = route("play na musica")
        self.assertEqual(result, {"intent": "action_tool_execute", "target": {"name": "media_play", "arguments": {}}})
        self.assertEqual(model.call_args.kwargs["provider"], "cloud")
        prompt = model.call_args.args[0]
        self.assertIn("Contexto aprendido.", prompt)
        self.assertIn('"name": "media_play"', prompt)
        self.assertNotIn('"name": "system_shutdown"', prompt)

    def test_read_only_call_still_rejects_media(self):
        with patch.object(action_selector, "ask_model", return_value='{"name":"media_next","confidence":0.99}'):
            self.assertIsNone(action_selector.select_read_action("mude a faixa"))

    def test_dangerous_and_invalid_model_output_are_rejected(self):
        for name, confidence in (("system_shutdown", 1), ("file_delete", 1), ("media_next", 0.4), ("media_next", "nan")):
            with self.subTest(name=name, confidence=confidence), patch.object(
                action_selector, "ask_model", return_value=json.dumps({"name": name, "confidence": confidence})
            ):
                self.assertIsNone(action_selector.select_read_action("pedido livre", include_media=True))

    def test_local_preference_is_explicit(self):
        with patch.object(action_selector, "load_voice_preferences", return_value={"ai_text_provider": "local", "chat_model": "local-model"}), patch.object(
            action_selector, "ask_model", return_value='{}'
        ) as model:
            action_selector.select_read_action("pedido livre", include_media=True)
        self.assertEqual(model.call_args.kwargs["provider"], "local")
        self.assertEqual(model.call_args.kwargs["model"], "local-model")

    def test_cloud_preference_does_not_silently_fall_back_to_ollama(self):
        with patch.object(action_selector, "GEMINI_API_KEY", ""), patch.object(action_selector, "ask_model") as model:
            self.assertIsNone(action_selector.select_read_action("pedido livre", include_media=True))
        model.assert_not_called()
