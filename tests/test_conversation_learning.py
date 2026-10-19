import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from llm import action_selector, chat
from memory import long_memory


class ConversationLearningTests(unittest.TestCase):
    def test_teaching_persists_and_is_recalled_in_fast_chat(self):
        with TemporaryDirectory() as directory, patch.object(
            long_memory, "LONG_MEMORY_PATH", Path(directory) / "memory.json"
        ), patch.object(long_memory, "sync_memory_state_safely"), patch.object(
            long_memory, "sync_long_memory_note"
        ), patch.object(chat, "_history_text", return_value="Usuario: contexto anterior"):
            fact = "zunari e meu jeito de cumprimentar voce"
            response = long_memory.maybe_handle_teaching_request("aprenda que " + fact)
            self.assertIn("Guardei", response)
            saved = json.loads(long_memory.LONG_MEMORY_PATH.read_text(encoding="utf-8"))
            self.assertEqual(saved["items"][0]["fact"], fact)
            self.assertEqual(saved["items"][0]["source"], "user_teaching")
            prompt = chat._fast_cloud_chat_prompt("zunari")
            self.assertIn(fact, prompt)
            self.assertIn("contexto anterior", prompt)
            self.assertIn("ja estava", long_memory.maybe_handle_teaching_request("aprenda que " + fact))
            self.assertEqual(len(long_memory.load_long_memory()["items"]), 1)

    def test_teaching_is_explicit_and_does_not_claim_success_on_write_error(self):
        with patch.object(long_memory, "remember_fact", side_effect=OSError("disk full")) as save:
            self.assertIsNone(long_memory.maybe_handle_teaching_request("salve"))
            self.assertIsNone(long_memory.maybe_handle_teaching_request("o que significa aprenda que?"))
            self.assertIn("12 e 260", long_memory.maybe_handle_teaching_request("aprenda que oi"))
            save.assert_not_called()
            self.assertIn("Nao consegui salvar", long_memory.maybe_handle_teaching_request("aprenda que zunari e um cumprimento"))

    def test_action_selector_receives_memory_but_rejects_unknown_action(self):
        with patch.object(action_selector, "_deterministic_domain_match", return_value=None), patch.object(
            long_memory, "format_relevant_long_memory", return_value="zunari significa consultar meu treino"
        ), patch.object(action_selector, "ask_model", return_value='{"name":"unknown_action","confidence":1}') as model:
            self.assertIsNone(action_selector.select_read_action("zunari"))
            self.assertIn("zunari significa consultar meu treino", model.call_args.args[0])

    def test_teaching_is_handled_before_normal_routing(self):
        import main

        with patch.object(long_memory, "maybe_handle_teaching_request", return_value="Memoria salva."), patch.object(
            main, "output_response"
        ) as output, patch.object(main, "maybe_learn_correction_for_last_voice") as correction:
            self.assertTrue(main.handle_pre_route_command("aprenda que zunari e um cumprimento", voice_mode=False))
            output.assert_called_once_with("Memoria salva.", False)
            correction.assert_not_called()
