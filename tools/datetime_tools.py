from __future__ import annotations

from datetime import datetime

from core.response_provenance import record_tool_use


def local_datetime() -> datetime:
    return datetime.now().astimezone()


def datetime_answer(kind: str) -> str:
    now = local_datetime()
    record_tool_use("system.clock")
    if kind == "date":
        return f"Hoje é {now:%d/%m/%Y}."
    if kind == "weekday":
        weekdays = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo")
        return f"Hoje é {weekdays[now.weekday()]} ({now:%d/%m/%Y})."
    return f"Agora são {now:%H:%M}."


def clock_context() -> str:
    now = local_datetime()
    return (
        f"Relógio local do computador, consultado nesta chamada: {now.isoformat(timespec='seconds')}. "
        "Use este relógio para a data e a hora locais atuais; ele não informa a hora de outros lugares. "
        "Respostas anteriores são histórico de conversa, não verificação de fatos. "
        "Horários, saldos, clima e estado de aplicativos podem ter mudado. "
        "Não diga que algo continua igual sem uma consulta atual à fonte correspondente. "
        "Se não houver dados atuais para uma afirmação, explicite essa limitação em vez de inventar."
    )
