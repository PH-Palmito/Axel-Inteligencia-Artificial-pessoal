import threading
import unittest
from unittest.mock import patch

from llm import gemini_client, gemini_tts_client, http_session, nvidia_client


class CloudSessionTests(unittest.TestCase):
    def test_cloud_clients_use_pooled_transport_and_keep_timeouts(self):
        cases = (
            (gemini_client, lambda: gemini_client._post_gemini({}, "test", 7)),
            (gemini_tts_client, lambda: gemini_tts_client._post_tts({}, "test", 7)),
            (nvidia_client, lambda: nvidia_client.ask_nvidia_model("test", timeout_seconds=7)),
        )
        for module, call in cases:
            with self.subTest(module=module.__name__), patch.object(module, "cloud_session") as pooled:
                pooled.return_value.post.return_value.json.return_value = {
                    "choices": [{"message": {"content": "Resposta."}}]
                }
                with patch.object(nvidia_client, "NVIDIA_API_KEY", "test"):
                    call()
                pooled.assert_called_once_with()
                self.assertEqual(pooled.return_value.post.call_args.kwargs["timeout"], 7)
                pooled.return_value.post.return_value.raise_for_status.assert_called_once_with()

    def test_reuses_connections_within_thread_but_isolates_threads(self):
        with patch.object(http_session, "_state", threading.local()):
            first = http_session.cloud_session()
            other = []
            try:
                self.assertIs(first, http_session.cloud_session())
                self.assertFalse(first.trust_env)
                thread = threading.Thread(target=lambda: other.append(http_session.cloud_session()))
                thread.start()
                thread.join()
                self.assertIsNot(first, other[0])
                self.assertFalse(other[0].trust_env)
            finally:
                first.close()
                for session in other:
                    session.close()
