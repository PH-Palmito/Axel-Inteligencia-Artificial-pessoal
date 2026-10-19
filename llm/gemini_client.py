from collections.abc import Callable
import json

from config import GEMINI_API_KEY, GEMINI_MODEL
from llm.http_session import cloud_session

GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_STREAM_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse"


def _generation_config(model: str, max_output_tokens: int, temperature: float) -> dict:
    config = {"temperature": temperature, "maxOutputTokens": max(512, max_output_tokens)}
    # Short answers must not spend their entire output allowance on thinking.
    if str(model).removeprefix("models/").startswith("gemini-2.5-flash"):
        config["thinkingConfig"] = {"thinkingBudget": 0}
    elif str(model).removeprefix("models/") == "gemini-3.8-flash":
        config.pop("temperature")
        config["thinkingConfig"] = {"thinkingLevel": "low"}
        config["maxOutputTokens"] = max(2048, max_output_tokens)
    return config


def _post_gemini(payload: dict, model: str, timeout_seconds: int):
    session = cloud_session()
    response = session.post(
        GEMINI_API_URL.format(model=model),
        headers={
            "x-goog-api-key": GEMINI_API_KEY,
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=timeout_seconds,
    )
    response.raise_for_status()
    return response


def _extract_gemini_text(data: dict) -> str:
    candidates = data.get("candidates") or []
    if not candidates:
        raise RuntimeError("Gemini retornou resposta vazia.")

    if candidates[0].get("finishReason") == "MAX_TOKENS":
        raise RuntimeError("Gemini interrompeu a resposta pelo limite de tokens.")

    parts = ((candidates[0].get("content") or {}).get("parts")) or []
    text_parts = [str(part.get("text", "")) for part in parts if not part.get("thought") and str(part.get("text", "")).strip()]
    answer = "".join(text_parts).strip()
    if not answer:
        raise RuntimeError("Gemini retornou texto vazio.")

    return answer


def ask_gemini_model(
    prompt: str,
    model: str = GEMINI_MODEL,
    timeout_seconds: int = 20,
    max_output_tokens: int = 220,
    temperature: float = 0.35,
    on_text_chunk: Callable[[str], None] | None = None,
) -> str:
    if not GEMINI_API_KEY:
        raise RuntimeError("Gemini API key nao configurada.")

    payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": prompt}],
                }
            ],
            "generationConfig": _generation_config(model, max_output_tokens, temperature),
        }
    if on_text_chunk is None:
        response = _post_gemini(payload, model=model, timeout_seconds=timeout_seconds)
        return _extract_gemini_text(response.json())

    session = cloud_session()
    response = session.post(
        GEMINI_STREAM_API_URL.format(model=model),
        headers={"x-goog-api-key": GEMINI_API_KEY, "Content-Type": "application/json"},
        json=payload,
        timeout=timeout_seconds,
        stream=True,
    )
    response.raise_for_status()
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
        except (ValueError, TypeError):
            continue
        if (item.get("candidates") or [{}])[0].get("finishReason") == "MAX_TOKENS":
            raise RuntimeError("Gemini interrompeu a resposta pelo limite de tokens.")
        try:
            text = _extract_gemini_text(item)
        except (ValueError, TypeError, RuntimeError):
            continue
        if text:
            chunks.append(text)
            on_text_chunk(text)
    answer = "".join(chunks).strip()
    if not answer:
        raise RuntimeError("Gemini retornou resposta vazia.")
    return answer


def ask_gemini_grounded_model(
    prompt: str,
    model: str = GEMINI_MODEL,
    timeout_seconds: int = 30,
    max_output_tokens: int = 260,
    temperature: float = 0.25,
) -> dict:
    if not GEMINI_API_KEY:
        raise RuntimeError("Gemini API key nao configurada.")

    response = _post_gemini(
        {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": prompt}],
                }
            ],
            "tools": [
                {
                    "google_search": {},
                }
            ],
            "generationConfig": _generation_config(model, max_output_tokens, temperature),
        },
        model=model,
        timeout_seconds=timeout_seconds,
    )
    data = response.json()
    text = _extract_gemini_text(data)

    candidates = data.get("candidates") or []
    metadata = (candidates[0].get("groundingMetadata") or {}) if candidates else {}
    chunks = metadata.get("groundingChunks") or []
    sources = []
    for chunk in chunks:
        web = chunk.get("web") or {}
        uri = str(web.get("uri", "")).strip()
        title = str(web.get("title", "")).strip()
        if not uri:
            continue
        sources.append({"title": title, "url": uri})

    return {
        "text": text,
        "sources": sources,
    }
