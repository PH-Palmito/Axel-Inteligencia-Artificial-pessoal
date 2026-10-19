import unittest
from unittest.mock import patch

from llm import ollama_client


class OllamaClientTests(unittest.TestCase):
    def test_local_streaming_assembles_chunks_and_notifies_callback(self):
        class FakeResponse:
            def raise_for_status(self):
                return None

            def iter_lines(self, decode_unicode=True):
                return [
                    '{"response":"Ola"}',
                    '{"response":" Axel"}',
                    '{"done":true}',
                ]

        chunks = []
        with patch.object(ollama_client.requests, "post", return_value=FakeResponse()):
            result = ollama_client.ask_model(
                "prompt",
                model="qwen",
                provider="local",
                on_text_chunk=chunks.append,
            )

        self.assertEqual(result, "Ola Axel")
        self.assertEqual(chunks, ["Ola", " Axel"])

    def test_local_provider_bypasses_gemini_preference(self):
        with (
            patch.object(ollama_client, "GEMINI_PRIMARY_TEXT_ENABLED", True),
            patch.object(ollama_client, "GEMINI_API_KEY", "key"),
            patch.object(ollama_client, "ask_gemini_model", side_effect=self.fail),
            patch.object(ollama_client, "_ask_ollama_model", return_value="local") as ask_ollama,
        ):
            result = ollama_client.ask_model("prompt", model="qwen", provider="local")

        self.assertEqual(result, "local")
        ask_ollama.assert_called_once()

    def test_cloud_provider_calls_gemini_directly(self):
        with (
            patch.object(ollama_client, "ask_gemini_model", return_value="cloud") as ask_gemini,
            patch.object(ollama_client, "_ask_ollama_model", side_effect=self.fail),
        ):
            result = ollama_client.ask_model("prompt", model="gemini-test", provider="cloud", num_predict=100)

        self.assertEqual(result, "cloud")
        self.assertEqual(ask_gemini.call_args.kwargs["model"], "gemini-test")

    def test_cloud_provider_falls_back_to_nvidia_before_local(self):
        with (
            patch.object(ollama_client, "GEMINI_PRIMARY_TEXT_ENABLED", True),
            patch.object(ollama_client, "GEMINI_API_KEY", "gemini-key"),
            patch.object(ollama_client, "NVIDIA_API_KEY", "nvidia-key"),
            patch.object(ollama_client, "NVIDIA_TEXT_FALLBACK_ENABLED", True),
            patch.object(ollama_client, "ask_gemini_model", side_effect=RuntimeError("gemini falhou")),
            patch.object(ollama_client, "ask_nvidia_model", return_value="nvidia") as ask_nvidia,
            patch.object(ollama_client, "_ask_ollama_model", side_effect=self.fail),
        ):
            result = ollama_client.ask_model("prompt", model="gemini-test", provider="cloud", num_predict=100)

        self.assertEqual(result, "nvidia")
        self.assertEqual(ask_nvidia.call_args.kwargs["model"], ollama_client.NVIDIA_MODEL)


if __name__ == "__main__":
    unittest.main()
