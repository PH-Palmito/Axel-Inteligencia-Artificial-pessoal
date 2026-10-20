from __future__ import annotations

import difflib
import re

from core.router_utils import normalize_text
from memory.adaptive_preferences import get_adaptive_assistant_name
from memory.assistant_customization import (
    get_axel_introduction,
    get_direct_response,
    remember_direct_response,
    reset_axel_introduction,
    set_axel_introduction,
)
from memory.profile import get_value, set_value
from tools.datetime_tools import datetime_answer
from tools.math_tools import calculate_basic_expression, calculate_percentage


def detect_datetime_question(user_input: str):
    text = normalize_text(user_input).strip(" .")
    text = re.sub(r"^(?:axel\s+)?(?:(?:pode|poderia|consegue)\s+)?(?:me\s+)?(?:dizer|diga|diz|falar|fale|fala|informar|informe)\s+", "", text)
    text = re.sub(r"\s+por favor$", "", text)
    time_patterns = {
        "que horas", "que horas sao", "que hora e", "qual a hora", "qual e a hora",
        "qual o horario", "qual e o horario", "hora atual", "horario atual",
        "que horas sao agora", "que horas sao ai", "que horas sao no computador",
    }
    date_patterns = {"que dia e hoje", "qual a data", "qual e a data", "qual a data de hoje", "qual e a data de hoje", "data de hoje", "data atual"}
    weekday_patterns = {"que dia da semana e hoje", "qual o dia da semana", "qual e o dia da semana"}
    kind = "time" if text in time_patterns else "date" if text in date_patterns else "weekday" if text in weekday_patterns else ""
    if not kind:
        return None
    return {"intent": "respond", "target": None, "response": datetime_answer(kind)}

BLUETOOTH_TERMS = {
    "bluetooth",
    "blue tooth",
    "blue tu",
    "blu tu",
    "bluetoot",
    "bluetooh",
    "blueto",
    "blutufi",
    "blutufe",
    "blutut",
}

CHATTER_PATTERNS = {
    "ok": "Certo.",
    "okay": "Certo.",
    "okey": "Certo.",
    "boa": "Estou ouvindo.",
    "opa": "Estou aqui.",
    "e ai": "Fala comigo.",
    "oi": "Ola.",
    "ola": "Ola.",
    "axel": "Estou aqui.",
    "esta ai": "Estou aqui.",
    "ta ai": "Estou aqui.",
    "axel esta ai": "Estou aqui.",
    "axel ta ai": "Estou aqui.",
    "estagiario esta ai": "Estou aqui.",
    "estagiario ta ai": "Estou aqui.",
    "assistente esta ai": "Estou aqui.",
    "assistente ta ai": "Estou aqui.",
    "voce esta ai": "Estou aqui.",
    "voce ta ai": "Estou aqui.",
    "posso falar": "Pode falar.",
    "ta ouvindo": "Estou ouvindo sim.",
    "esta ouvindo": "Estou ouvindo sim.",
    "tudo bem": "Tudo certo por aqui. Pronto para comecar.",
    "como voce esta": "Estou bem. Com vontade de ser util.",
    "como voce ta": "Estou bem. Pode mandar.",
    "obrigado": "Disponha. Estamos juntos.",
    "obrigada": "Disponha. Estamos juntos.",
    "valeu": "Valeu. Seguimos.",
    "bom trabalho": "Obrigado. Estou pegando o jeito.",
    "muito bom": "Boa. Isso significa que estamos evoluindo.",
    "vamos trabalhar": "Vamos sim. Me diga o que quer fazer.",
    "vamos avancar": "Vamos avancar. Qual frente voce quer puxar agora?",
    "quem e voce": "Sou o Axel, seu assistente local. Eu ajudo no computador, organizo contexto e aprendo seus atalhos para transformar comandos em acao.",
    "o que voce e": "Sou seu assistente local. Ainda em evolucao, mas dedicado.",
    "qual seu nome": "Meu nome e Axel. Local, pratico e com uma paciencia computacional quase elegante.",
    "qual e seu nome": "Meu nome e Axel. Local, pratico e com uma paciencia computacional quase elegante.",
    "qual o nome do projeto": "O projeto se chama Axel. E o assistente local que estamos construindo para voz, arquivos, estudos, automacoes e controle do computador.",
    "qual e o nome do projeto": "O projeto se chama Axel. E o assistente local que estamos construindo para voz, arquivos, estudos, automacoes e controle do computador.",
    "nome do projeto": "O projeto se chama Axel.",
    "o que voce sabe fazer": "Posso abrir aplicativos e sites, controlar janelas, navegar no navegador, controlar midia, lembrar atalhos e responder comandos por voz.",
    "o que voce consegue fazer": "Posso abrir aplicativos e sites, controlar janelas, navegar no navegador, controlar midia, lembrar atalhos e responder comandos por voz.",
    "oq faz o estagiario noturno": "O estagiario noturno e so um modo de tom mais quieto para a noite: respostas mais curtas, menos barulho e lembrete amigavel para salvar o progresso e dormir quando ficar tarde. Ele nao muda permissoes nem executa tarefas sozinho.",
    "o que faz o estagiario noturno": "O estagiario noturno e so um modo de tom mais quieto para a noite: respostas mais curtas, menos barulho e lembrete amigavel para salvar o progresso e dormir quando ficar tarde. Ele nao muda permissoes nem executa tarefas sozinho.",
    "me conta uma coisa interessante": "Uma coisa interessante: quase toda automacao boa nasce de uma frase irritante repetida muitas vezes. A gente esta transformando irritacao em botao invisivel.",
    "fala uma coisa interessante": "Uma coisa interessante: quase toda automacao boa nasce de uma frase irritante repetida muitas vezes. A gente esta transformando irritacao em botao invisivel.",
}

SOCIAL_CHAT_PATTERNS = {
    "ok",
    "okay",
    "okey",
    "boa",
    "opa",
    "e ai",
    "oi",
    "ola",
    "axel",
    "esta ai",
    "ta ai",
    "axel esta ai",
    "axel ta ai",
    "estagiario esta ai",
    "estagiario ta ai",
    "assistente esta ai",
    "assistente ta ai",
    "voce esta ai",
    "voce ta ai",
    "posso falar",
    "ta ouvindo",
    "esta ouvindo",
    "tudo bem",
    "como voce esta",
    "como voce ta",
    "obrigado",
    "obrigada",
    "valeu",
    "bom trabalho",
    "muito bom",
    "vamos trabalhar",
    "vamos avancar",
}

def _contains_bluetooth(text: str) -> bool:
    normalized = normalize_text(text)
    compact = normalized.replace(" ", "")

    if any(term in normalized for term in BLUETOOTH_TERMS):
        return True

    if any(term.replace(" ", "") in compact for term in BLUETOOTH_TERMS):
        return True

    words = normalized.split()
    for size in range(min(2, len(words)), 0, -1):
        for start in range(0, len(words) - size + 1):
            chunk = "".join(words[start:start + size])
            if difflib.SequenceMatcher(None, chunk, "bluetooth").ratio() >= 0.68:
                return True

    return False


def _has_any_word(text: str, words: set[str]) -> bool:
    return any(re.search(rf"\b{re.escape(word)}\b", text) for word in words)


def _text_after_first_colon(text: str) -> str | None:
    if ":" not in text:
        return None
    value = text.split(":", 1)[1].strip(" \t,:;-\"'")
    return value or None


def _text_from_match(text: str, match: re.Match, group_index: int) -> str:
    if ":" in text[: match.start(group_index) + 3]:
        value = _text_after_first_colon(text)
        if value:
            return value
    return text[match.start(group_index):].strip(" \t,:;-\"'")


def detect_custom_response_command(user_input: str):
    text = user_input.strip()
    lower = normalize_text(user_input)
    if lower.startswith("axel "):
        lower_without_name = lower[len("axel "):].strip()
    else:
        lower_without_name = lower

    response = get_direct_response(lower_without_name)
    if response:
        return {"intent": "respond", "target": None, "response": response}

    reset_intro_phrases = {
        "resetar apresentacao",
        "resetar sua apresentacao",
        "voltar apresentacao padrao",
        "restaurar apresentacao padrao",
        "esquecer apresentacao personalizada",
    }
    if lower_without_name in reset_intro_phrases:
        reset_axel_introduction()
        return {"intent": "respond", "target": None, "response": "Pronto. Voltei para minha apresentacao padrao."}

    intro_patterns = [
        r"^(?:axel\s+)?(?:aprenda|aprende|lembre|lembrar)\s+(?:a\s+)?(?:se\s+)?apresentar\s+(?:assim|desse\s+jeito|desta\s+forma)\s*[:,-]?\s+(.+)$",
        r"^(?:axel\s+)?quando\s+(?:eu\s+)?(?:pedir|mandar)\s+(?:para\s+)?(?:voce\s+)?(?:se\s+)?apresentar\s+(?:responda|responder|diga|fale)\s*[:,-]?\s+(.+)$",
    ]
    for pattern in intro_patterns:
        match = re.match(pattern, lower)
        if not match:
            continue
        raw_intro = _text_from_match(text, match, 1)
        if set_axel_introduction(raw_intro):
            return {"intent": "respond", "target": None, "response": "Aprendi minha nova apresentacao. Quando voce pedir para eu me apresentar, vou usar esse texto."}

    teach_response_match = re.match(
        r"^(?:axel\s+)?quando\s+(?:eu\s+)?(?:disser|falar|perguntar)\s+['\"]?(.+?)['\"]?\s+(?:responda|responder|diga|fale)\s*[:,-]?\s*['\"]?(.+?)['\"]?$",
        lower,
    )
    if teach_response_match:
        trigger = teach_response_match.group(1).strip(" .,:;-")
        response_text = text[teach_response_match.start(2):].strip(" \t,:;-\"'")
        if remember_direct_response(trigger, response_text):
            return {"intent": "respond", "target": None, "response": f"Aprendi. Quando voce disser '{trigger}', eu respondo com essa fala."}

    return None


def detect_user_name(user_input: str):
    text = user_input.strip()
    lower = normalize_text(user_input)

    if "meu nome e" in lower:
        idx = lower.find("meu nome e")
        name = text[idx + len("meu nome e"):].strip()

        if name:
            set_value("nome", name)
            return {"intent": "respond", "target": None, "response": f"Ok, vou lembrar que seu nome e {name}."}

    return None


def detect_profile_question(user_input: str):
    text = normalize_text(user_input)
    patterns = [
        "qual meu nome",
        "qual o meu nome",
        "qual e o meu nome",
        "voce sabe meu nome",
        "meu nome",
    ]

    if text in patterns or any(p in text for p in patterns):
        name = get_value("nome")
        if name:
            return {"intent": "respond", "target": None, "response": f"Seu nome e {name}."}
        return {"intent": "respond", "target": None, "response": "Ainda nao sei seu nome."}

    return None


def detect_greeting(user_input: str):
    text = normalize_text(user_input)

    if text in {
        "axel se apresente",
        "axel apresente se",
        "axel apresenta voce",
        "axel se apresenta",
        "axel pode se apresentar",
        "axel pode se apresente",
        "se apresente",
        "se apresenta",
        "apresentese",
        "apresente se",
        "apresenta se",
        "apresenta voce",
        "apresenta o axel",
        "apresente o axel",
        "quem e o axel",
        "quem e axel",
        "o que e o axel",
        "fale de voce",
        "fala de voce",
        "conte quem voce e",
        "conta quem voce e",
    }:
        return {"intent": "respond", "target": None, "response": get_axel_introduction()}

    if text.startswith("axel ") and any(phrase in text for phrase in {"se apresente", "apresente se", "quem voce e", "quem e voce"}):
        return {"intent": "respond", "target": None, "response": get_axel_introduction()}

    if text in SOCIAL_CHAT_PATTERNS or text.startswith(("bom dia", "boa tarde", "boa noite")):
        return None

    if text in CHATTER_PATTERNS:
        if text in {"qual seu nome", "qual e seu nome"}:
            adaptive_name = get_adaptive_assistant_name()
            if adaptive_name != "Axel":
                return {"intent": "respond", "target": None, "response": f"Meu nome e {adaptive_name}."}
        return {"intent": "respond", "target": None, "response": CHATTER_PATTERNS[text]}

    if "bom dia" in text:
        return {"intent": "respond", "target": None, "response": "Bom dia. Vamos colocar esse computador em movimento."}

    if "boa tarde" in text:
        return {"intent": "respond", "target": None, "response": "Boa tarde. Estou pronto."}

    if "boa noite" in text:
        return {"intent": "respond", "target": None, "response": "Boa noite. Modo estagiario noturno ativado."}

    if any(phrase in text for phrase in {"voce e legal", "voce e bom", "voce e massa"}):
        return {"intent": "respond", "target": None, "response": "Obrigado. Eu tento compensar a falta de cafe com processamento."}

    if difflib.SequenceMatcher(None, text, "qual o seu nome").ratio() >= 0.78:
        adaptive_name = get_adaptive_assistant_name()
        if adaptive_name != "Axel":
            return {"intent": "respond", "target": None, "response": f"Meu nome e {adaptive_name}."}
        return {"intent": "respond", "target": None, "response": CHATTER_PATTERNS["qual seu nome"]}

    heard_about_match = re.search(r"(?:voce\s+)?(?:ja\s+)?ouviu falar(?:\s+de|\s+sobre)?\s+(.+)", text)
    if heard_about_match:
        subject = heard_about_match.group(1).strip(" .")
        if subject:
            return {
                "intent": "respond",
                "target": None,
                "response": f"Ja ouvi falar de {subject}. O que voce quer saber sobre isso?",
            }

    if any(phrase in text for phrase in {"conversa comigo", "vamos conversar", "quero conversar"}):
        return {"intent": "start_conversation", "target": None}

    if any(phrase in text for phrase in {"parar conversa", "para conversa", "chega de conversa", "sair da conversa", "modo comando", "voltar comandos"}):
        return {"intent": "stop_conversation", "target": None}

    if any(phrase in text for phrase in {"esta funcionando", "funcionou", "deu certo"}):
        return {"intent": "respond", "target": None, "response": "Boa. Pequena vitoria registrada."}

    if any(phrase in text for phrase in {"nao funcionou", "deu errado", "falhou"}):
        return {"intent": "respond", "target": None, "response": "Entendi. Me diga o que aconteceu que eu tento ajustar."}

    return None


def detect_math(user_input: str):
    result = calculate_percentage(user_input)
    if result:
        return {"intent": "respond", "target": None, "response": result}

    result = calculate_basic_expression(user_input)
    if result:
        return {"intent": "respond", "target": None, "response": result}

    return None


def detect_bluetooth_command(user_input: str):
    lower = normalize_text(user_input)

    if not _contains_bluetooth(lower):
        return None

    if _has_any_word(lower, {"desativar", "desativa", "desative", "desligar", "desliga", "desligue", "off"}):
        return {"intent": "bluetooth_off", "target": None}

    if _has_any_word(lower, {"ativar", "ativa", "ative", "ligar", "liga", "ligue", "on"}):
        return {"intent": "bluetooth_on", "target": None}

    if _has_any_word(lower, {"status", "estado", "ligado", "desligado", "consultar", "verificar"}):
        return {"intent": "bluetooth_status", "target": None}

    if _has_any_word(lower, {"abrir", "abre", "abra", "configuracao", "configuracoes", "ajuste", "ajustes", "tela"}):
        return {"intent": "bluetooth_settings", "target": None}

    return {"intent": "bluetooth_settings", "target": None}


BASIC_EARLY_DETECTORS = (
    detect_datetime_question,
    detect_custom_response_command,
    detect_user_name,
    detect_greeting,
    detect_math,
    detect_bluetooth_command,
)

BASIC_LATE_DETECTORS = (
    detect_profile_question,
)
