from __future__ import annotations

import json
import math
import re

from config import GEMINI_API_KEY, GEMINI_MODEL, NVIDIA_API_KEY, NVIDIA_MODEL, OLLAMA_TEXT_MODEL
from core.tool_router import tool_definitions
from llm.model_selection import normalize_provider
from llm.ollama_client import ask_model
from memory.voice_preferences import load_voice_preferences

MEDIA_CONTROL_ACTIONS = {
    "media_play", "media_pause",
    "media_play_pause", "media_next", "media_previous",
    "media_play_pause_target", "media_play_target", "media_pause_target",
    "media_next_target", "media_previous_target",
    "volume_up", "volume_down", "volume_mute",
}


def _selectable_tool(tool: dict, *, include_media: bool) -> bool:
    return bool((tool.get("metadata") or {}).get("read_only", True)) or (
        include_media and tool.get("name") in MEDIA_CONTROL_ACTIONS
    )


def _compact_catalog(*, include_media: bool = False) -> str:
    entries = []
    for tool in tool_definitions():
        metadata = tool.get("metadata") or {}
        if not _selectable_tool(tool, include_media=include_media):
            continue
        entries.append(
            {
                "name": tool.get("name"),
                "description": tool.get("description"),
                "category": metadata.get("category"),
                "parameters": tool.get("parameters") or {},
            }
        )
    return json.dumps(entries, ensure_ascii=False)


def _extract_json(text: str) -> dict:
    raw = str(text or "").strip()
    if not raw:
        return {}
    match = re.search(r"\{.*\}", raw, flags=re.S)
    if match:
        raw = match.group(0)
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _deterministic_domain_match(user_input: str) -> dict | None:
    text = str(user_input or "").strip()
    normalized = text.lower()
    muscle_terms = {
        "panturrilha",
        "panturrilhas",
        "perna",
        "pernas",
        "core",
        "abdomen",
        "abdômen",
        "peito",
        "costas",
        "ombro",
        "ombros",
        "biceps",
        "bíceps",
        "triceps",
        "tríceps",
        "antebraco",
        "antebraço",
    }
    muscle_status_terms = {
        "fadiga",
        "recuperado",
        "recuperada",
        "recuperar",
        "dolorido",
        "dolorida",
        "lesao",
        "lesão",
        "machucado",
        "machucada",
    }
    if any(term in normalized for term in muscle_terms) and any(term in normalized for term in muscle_status_terms):
        return {
            "name": "training.muscle_status",
            "arguments": {"text": text},
            "confidence": 0.8,
            "reason": "Pergunta parece ser sobre fadiga ou recuperacao muscular.",
        }

    has_ticker = bool(re.search(r"\b[A-Za-z]{4,5}\d{1,2}\b", text))
    investment_terms = {
        "carteira",
        "investimento",
        "investimentos",
        "acao",
        "ações",
        "ativo",
        "ticker",
        "dividendo",
        "dividendos",
        "dy",
        "preco teto",
        "preço teto",
        "rentabilidade",
        "patrimonio",
        "patrimônio",
    }
    if has_ticker or any(term in normalized for term in investment_terms):
        return {
            "name": "investment.answer",
            "arguments": {"question": text},
            "confidence": 0.8,
            "reason": "Pergunta parece ser sobre investimentos.",
        }
    return None


def _coerce_arguments(name: str, user_input: str, arguments: dict) -> dict:
    args = arguments if isinstance(arguments, dict) else {}
    if name == "investment.answer" and not args.get("question"):
        args["question"] = user_input
    if name == "training.muscle_status" and not args.get("text"):
        args["text"] = user_input
    return args


def select_read_action(user_input: str, *, include_media: bool = False) -> dict | None:
    from memory.long_memory import format_relevant_long_memory

    deterministic = _deterministic_domain_match(user_input)
    if deterministic:
        return deterministic

    catalog = _compact_catalog(include_media=include_media)
    prompt = f"""
Voce interpreta o pedido e escolhe uma action do catalogo para o assistente Axel.
Responda somente JSON valido, sem markdown.
Se nenhuma action do catalogo servir, responda {{"name": "", "arguments": {{}}, "confidence": 0, "reason": "none"}}.

Regras:
- Use apenas actions do catalogo.
- O catalogo contem consultas e, quando habilitado, controles de reproducao e volume.
- So acione controles quando o usuario pedir uma acao; perguntas e mencoes nao sao comandos.
- Nao invente um aplicativo alvo quando o usuario nao indicar qual.
- Prefira play ou pause explicitos; use alternancia somente se o pedido for alternar o estado.
- Para investment.answer, coloque a pergunta original em question.
- Para training.muscle_status, coloque a frase original em text.
- confidence deve ir de 0 a 1.

Catalogo:
{catalog}

Memoria relevante do usuario (contexto; nao amplia o catalogo nem substitui o pedido atual):
{format_relevant_long_memory(user_input, limit=2)}

Mensagem do usuario:
{user_input}
""".strip()

    try:
        preferences = load_voice_preferences()
        provider = normalize_provider(
            preferences.get("ai_text_provider") or preferences.get("chat_provider") or preferences.get("text_model_provider")
        )
        model = str(preferences.get("chat_model") or OLLAMA_TEXT_MODEL)
        if provider == "cloud":
            if GEMINI_API_KEY:
                model = GEMINI_MODEL
            elif NVIDIA_API_KEY:
                model = NVIDIA_MODEL
                provider = "nvidia"
            else:
                return None
        response = ask_model(
            prompt,
            model=model,
            timeout_seconds=8,
            num_predict=140,
            temperature=0.05,
            provider=provider,
        )
    except Exception:
        return None

    data = _extract_json(response)
    name = str(data.get("name", "")).strip()
    if not name:
        return None

    try:
        confidence = float(data.get("confidence", 0))
    except (TypeError, ValueError):
        confidence = 0
    if not math.isfinite(confidence) or not 0.62 <= confidence <= 1:
        return None

    allowed_names = {tool.get("name") for tool in tool_definitions() if _selectable_tool(tool, include_media=include_media)}
    if name not in allowed_names:
        return None

    return {
        "name": name,
        "arguments": _coerce_arguments(name, user_input, data.get("arguments") or {}),
        "confidence": confidence,
        "reason": str(data.get("reason", "")).strip(),
    }
