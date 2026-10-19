import json
import unittest
from unittest.mock import patch

import requests
from llm import nvidia_client, ollama_client


class NvidiaChatFallbackTests(unittest.TestCase):
    def test_gemini_quota_failure_uses_nvidia(self):
        response = requests.Response()
        response.status_code = 429
        with patch.object(ollama_client, "_should_prefer_gemini", return_value=True), patch.object(
            ollama_client, "_should_try_nvidia", return_value=True
        ), patch.object(ollama_client, "ask_gemini_model", side_effect=requests.HTTPError(response=response)), patch.object(
            ollama_client, "ask_nvidia_model", return_value="Boa tarde!"
        ) as nvidia:
            self.assertEqual(ollama_client.ask_model("boa tarde", provider="cloud"), "Boa tarde!")
            nvidia.assert_called_once()

    def test_lightning_stream_has_output_budget_and_returns_answer(self):
        event = {"choices": [{"delta": {"content": "Boa tarde!"}, "finish_reason": "stop"}]}
        chunks = []
        with patch.object(nvidia_client, "NVIDIA_API_KEY", "test"), patch.object(nvidia_client, "cloud_session") as pooled:
            pooled.return_value.post.return_value.iter_lines.return_value = ["data: " + json.dumps(event), "data: [DONE]"]
            self.assertEqual(nvidia_client.ask_nvidia_model(
                "boa tarde", model="nvidia/nemotron-3.5-lightning-30b-a3b", max_output_tokens=162,
                on_text_chunk=chunks.append,
            ), "Boa tarde!")
            payload = pooled.return_value.post.call_args.kwargs["json"]
            self.assertEqual(payload["chat_template_kwargs"], {"enable_thinking": False})
            self.assertGreaterEqual(payload["max_tokens"], 512)
        self.assertEqual(chunks, ["Boa tarde!"])

    def test_failed_providers_are_both_reported(self):
        quota, missing = requests.Response(), requests.Response()
        quota.status_code, missing.status_code = 429, 404
        with patch.object(ollama_client, "_should_prefer_gemini", return_value=True), patch.object(
            ollama_client, "_should_try_nvidia", return_value=True
        ), patch.object(ollama_client, "ask_gemini_model", side_effect=requests.HTTPError(response=quota)), patch.object(
            ollama_client, "ask_nvidia_model", side_effect=requests.HTTPError(response=missing)
        ):
            with self.assertRaises(requests.HTTPError) as caught:
                ollama_client.ask_model("boa tarde", provider="cloud")
        self.assertEqual([x["http_status"] for x in caught.exception.provider_failures], [429, 404])


if __name__ == "__main__":
    unittest.main()
