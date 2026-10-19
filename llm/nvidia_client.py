from collections.abc import Callable
import json

from config import NVIDIA_API_KEY, NVIDIA_MODEL
from llm.http_session import cloud_session

NVIDIA_CHAT_COMPLETIONS_URL = "https://integrate.api.nvidia.com/v1/chat/completions"


def _extract_nvidia_text(data: dict) -> str:
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("NVIDIA retornou resposta vazia.")
    if choices[0].get("finish_reason") == "length":
        raise RuntimeError("NVIDIA interrompeu a resposta pelo limite de tokens.")

    message = choices[0].get("message") or {}
    answer = str(message.get("content", "")).strip()
    if not answer:
        raise RuntimeError("NVIDIA retornou texto vazio.")

    return answer


def ask_nvidia_model(
    prompt: str,
    model: str = NVIDIA_MODEL,
    timeout_seconds: int = 20,
    max_output_tokens: int = 220,
    temperature: float = 0.35,
    on_text_chunk: Callable[[str], None] | None = None,
) -> str:
    if not NVIDIA_API_KEY:
        raise RuntimeError("NVIDIA API key nao configurada.")

    session = cloud_session()
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
        "max_tokens": max_output_tokens,
        "stream": on_text_chunk is not None,
    }
    if model == "nvidia/nemotron-3.5-lightning-30b-a3b":
        payload["chat_template_kwargs"] = {"enable_thinking": False}
        payload["max_tokens"] = max(512, max_output_tokens)
    response = session.post(
        NVIDIA_CHAT_COMPLETIONS_URL,
        headers={
            "Authorization": f"Bearer {NVIDIA_API_KEY}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=timeout_seconds,
        stream=on_text_chunk is not None,
    )
    response.raise_for_status()
    if on_text_chunk is None:
        return _extract_nvidia_text(response.json())
    response.encoding = "utf-8"
    chunks: list[str] = []
    for raw_line in response.iter_lines(decode_unicode=True):
        line = str(raw_line or "").strip()
        if not line or line.startswith(":"):
            continue
        if line.startswith("data:"):
            line = line[5:].strip()
        if line == "[DONE]":
            continue
        try:
            item = json.loads(line)
            if ((item.get("choices") or [{}])[0]).get("finish_reason") == "length":
                raise RuntimeError("NVIDIA interrompeu a resposta pelo limite de tokens.")
            piece = str(((item.get("choices") or [{}])[0].get("delta") or {}).get("content") or "")
        except (ValueError, TypeError, AttributeError):
            continue
        if piece:
            chunks.append(piece)
            on_text_chunk(piece)
    answer = "".join(chunks).strip()
    if not answer:
        raise RuntimeError("NVIDIA retornou resposta vazia.")
    return answer
