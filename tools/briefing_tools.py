from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from time import time

from config import INVESTMENT_BACKGROUND_REFRESH_ENABLED
from core.cache_policy import BRIEFING_CACHE_POLICY, is_cache_fresh
from memory.adaptive_preferences import apply_adaptive_briefing_layout
from memory.agenda import agenda_brief_summary
from memory.assistant_phrases import next_phrase
from memory.auto_advances import load_auto_advances
from memory.investment_formatting import format_brl, format_percent, parse_currency_value, parse_percent_value
from memory.investment_snapshot import (
    format_investment_active_radar_brief,
    format_investment_financial_report,
    format_upcoming_dividend_brief,
    load_investment_snapshot,
)
from memory.reminders import list_reminders
from tools.weather_tools import get_weather_snapshot

TODO_PATH = Path("memory/todo.md")
BRIEFING_CACHE_PATH = BRIEFING_CACHE_POLICY.path
BRIEFING_SIGNAL_STATE_PATH = Path("memory/briefing_signal_state.json")
INVESTMENT_HISTORY_PATH = Path("memory/investment_snapshot_history.json")
DEFAULT_BRIEFING_CACHE_TTL_SECONDS = BRIEFING_CACHE_POLICY.ttl_seconds
BRIEFING_CONTENT_VERSION = 15
DIVIDEND_BRIEF_LOOKAHEAD_DAYS = 7
DIVIDEND_REMINDER_DAYS = 1
DIVIDEND_AGENDA_SCAN_LIMIT = 50

INVESTMENT_MONTHLY_COMPARISON_VARIANTS = (
    "Sua carteira {verb} {value} em relação ao {period}.",
    "Na comparação com o {period}, sua carteira {verb} {value}.",
    "Carteira em {state}: {verb} {value} desde o {period}.",
    "A carteira registrou {state} de {value} frente ao {period}.",
)
INVESTMENT_MONTHLY_STABLE_VARIANTS = (
    "Sua carteira ficou estável em relação ao {period}.",
    "Na comparação com o {period}, sua carteira ficou estável.",
    "Carteira estável frente ao {period}.",
    "A carteira não teve variação em relação ao {period}.",
)

B3_HOLIDAYS_2026 = {
    "2026-01-01",
    "2026-02-16",
    "2026-02-17",
    "2026-04-03",
    "2026-04-21",
    "2026-05-01",
    "2026-06-04",
    "2026-09-07",
    "2026-10-12",
    "2026-11-02",
    "2026-11-20",
    "2026-12-24",
    "2026-12-25",
    "2026-12-31",
}
B3_MARKET_OPEN_HOUR = 10
B3_MARKET_CLOSE_HOUR = 17


def _polish_pt_br(text: str) -> str:
    polished = str(text or "")
    for hidden in ("\u2060", "\u200c", "\u200b", "\ufeff"):
        polished = polished.replace(hidden, "")
    replacements = {
        "predominio": "predomínio",
        "proximos": "próximos",
        "esta livre": "está livre",
        "esta vazia": "está vazia",
        "esta com": "está com",
        " estao ": " estão ",
        "Patrimonio": "Patrimônio",
        "patrimonio": "patrimônio",
        "relatorio": "relatório",
        "visao": "visão",
        "precisao": "precisão",
        "maxima": "máxima",
        "quilometros": "quilômetros",
        "Noticia": "Notícia",
        "ceu": "céu",
        "graficos": "gráficos",
        "ultimo": "último",
        "estavel": "estável",
        "historico": "histórico",
    }
    for source, target in replacements.items():
        polished = polished.replace(source, target)
    return polished


def _time_greeting() -> str:
    hour = datetime.now().hour
    if hour < 12:
        return "Bom dia, chefe."
    if hour < 18:
        return "Boa tarde, chefe."
    return "Boa noite, chefe."


def _load_open_todo_items(limit: int = 2) -> list[str]:
    if not TODO_PATH.exists():
        return []

    items: list[str] = []
    for raw_line in TODO_PATH.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line.startswith("- [ ] "):
            value = line[6:].strip().rstrip(".;")
            if value:
                items.append(value)
        if len(items) >= limit:
            break
    return items


def todo_brief_summary(limit: int = 1) -> str:
    try:
        advances = load_auto_advances()
    except Exception:
        advances = []

    if advances:
        title = str((advances[0] or {}).get("title") or "").strip().rstrip(".;")
        if title:
            return "Próximo avanço sugerido: " + title + "."

    items = _load_open_todo_items(limit=limit)
    if not items:
        return "Sem tarefas em aberto de destaque."
    if len(items) == 1:
        return "Próximo avanço sugerido: " + items[0] + "."
    return "Próximos avanços sugeridos: " + " ; ".join(items) + "."


def focus_brief_summary() -> str:
    summary = todo_brief_summary(limit=1).strip()
    if not summary or summary == "Sem tarefas em aberto de destaque.":
        return "Foco do dia: escolha uma prioridade curta e finalize antes de abrir novas frentes."
    summary = re.sub(r"^Pr[oó]ximos?\s+avan[cç]os?\s+sugeridos?:\s*", "", summary, flags=re.I).strip()
    return "Foco do dia: " + summary[0].lower() + summary[1:]


def _compact_text(text: str, max_chars: int = 300) -> str:
    compact = " ".join(str(text or "").split()).strip()
    if len(compact) <= max_chars:
        return compact
    return compact[:max_chars].rsplit(" ", 1)[0].rstrip(" ,.;") + "."


def _climate_brief() -> str:
    try:
        snapshot = get_weather_snapshot(None)
    except Exception:
        return "Clima indisponível no momento."

    city = str(snapshot.location_label or "sua cidade").split(",")[0].strip()
    parts = []
    if snapshot.weather_label and snapshot.temperature_c is not None:
        parts.append(
            f"Agora em {city}, predomínio de sol e {round(snapshot.temperature_c)} graus."
            if snapshot.weather_label == "predominio de sol"
            else f"Agora em {city}, {snapshot.weather_label} e {round(snapshot.temperature_c)} graus."
        )
    elif snapshot.temperature_c is not None:
        parts.append(f"Agora em {city}, {round(snapshot.temperature_c)} graus.")

    if snapshot.rain_chance_percent is not None and snapshot.rain_chance_percent >= 70:
        parts.append(f"Chance alta de chuva hoje, perto de {round(snapshot.rain_chance_percent)} por cento.")
        parts.append("Vale sair preparado para chuva.")
    elif snapshot.max_c is not None and snapshot.max_c >= 32:
        parts.append("Dia quente; vale hidratar e evitar deslocamento no pico do calor.")

    return " ".join(parts) if parts else "Clima indisponível no momento."


def _today() -> date:
    return datetime.now().date()


def _current_hour() -> int:
    return datetime.now().hour


def _is_b3_market_day(day: date | None = None) -> bool:
    current = day or _today()
    if current.weekday() >= 5:
        return False
    if current.isoformat() in B3_HOLIDAYS_2026:
        return False
    return True


def _market_session_label(hour: int | None = None) -> str:
    current_hour = _current_hour() if hour is None else int(hour)
    if current_hour < B3_MARKET_OPEN_HOUR:
        return "pre_open"
    if current_hour < B3_MARKET_CLOSE_HOUR:
        return "open"
    return "closed"


def _load_investment_history() -> list[dict]:
    if not INVESTMENT_HISTORY_PATH.exists():
        return []
    try:
        data = json.loads(INVESTMENT_HISTORY_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    history = [item for item in items if isinstance(item, dict) and str(item.get("date") or "").strip()]
    history.sort(key=lambda item: (str(item.get("date") or ""), float(item.get("updated_at") or 0)))
    return history


def _crypto_balance_value(snapshot: dict) -> float | None:
    positions = snapshot.get("asset_positions")
    if not isinstance(positions, dict):
        return None
    total = 0.0
    found = False
    for position in positions.values():
        if not isinstance(position, dict):
            continue
        category = str(position.get("category") or "").strip().lower()
        if not category.startswith("cript"):
            continue
        value = parse_currency_value(position.get("balance"))
        if value is None:
            continue
        total += value
        found = True
    return total if found else None


def _current_investment_sample(snapshot: dict) -> dict:
    metrics = snapshot.get("metric_map") or {}
    sample = {"date": _today().isoformat(), "updated_at": float(snapshot.get("updated_at") or 0)}
    patrimonio = parse_currency_value(metrics.get("patrimonio"))
    rentabilidade = parse_percent_value(metrics.get("rentabilidade"))
    variacao = parse_percent_value(metrics.get("variacao"))
    if patrimonio is not None:
        sample["patrimonio_value"] = patrimonio
    if rentabilidade is not None:
        sample["rentabilidade_percent"] = rentabilidade
    if variacao is not None:
        sample["variacao_percent"] = variacao
    crypto_balance = _crypto_balance_value(snapshot)
    if crypto_balance is not None:
        sample["crypto_balance_value"] = crypto_balance
    return sample


def _sample_date(sample: dict) -> date | None:
    try:
        return date.fromisoformat(str(sample.get("date") or "")[:10])
    except Exception:
        return None


def _latest_sample_before(history: list[dict], day: date) -> dict | None:
    candidates = [item for item in history if (_sample_date(item) or day) < day]
    return candidates[-1] if candidates else None


def _week_baseline_sample(history: list[dict], day: date) -> dict | None:
    week_start = day - timedelta(days=day.weekday())
    same_week = [item for item in history if week_start <= (_sample_date(item) or day) < day]
    if same_week:
        return same_week[0]
    return _latest_sample_before(history, day)


def _month_baseline_sample(history: list[dict], day: date) -> tuple[dict | None, str]:
    """Return the best available sample from the previous calendar month."""
    first_current = day.replace(day=1)
    previous_month_last = first_current - timedelta(days=1)
    previous_month_key = previous_month_last.strftime("%Y-%m")
    candidates = [item for item in history if (_sample_date(item) or day).strftime("%Y-%m") == previous_month_key]
    if not candidates:
        return None, "o mês anterior"
    exact = [item for item in candidates if _sample_date(item) == previous_month_last]
    if exact:
        return exact[-1], f"fechamento de {previous_month_last:%m/%Y}"
    months = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")
    return candidates[-1], f"último registro de {months[previous_month_last.month - 1]} de {previous_month_last:%Y}"


def _percent_change(current_value: float | None, base_value: float | None) -> float | None:
    if current_value is None or base_value in (None, 0):
        return None
    return ((float(current_value) - float(base_value)) / float(base_value)) * 100.0


def _direction_word(value: float) -> str:
    if value > 0:
        return "subiu"
    if value < 0:
        return "caiu"
    return "ficou estavel"


def _format_change_sentence(prefix: str, change: float, period: str) -> str:
    direction = _direction_word(change)
    if direction == "ficou estavel":
        return f"{prefix} ficou estavel {period}."
    return f"{prefix} {direction} {format_percent(abs(change), digits=1)} {period}."


def _format_monthly_comparison_sentence(change: float, period: str) -> str:
    value = format_percent(abs(change), digits=1)
    if change == 0:
        template = next_phrase("briefing_investment_monthly_stable", INVESTMENT_MONTHLY_STABLE_VARIANTS)
        return template.format(period=period)
    verb = "subiu" if change > 0 else "caiu"
    state = "alta" if change > 0 else "queda"
    template = next_phrase("briefing_investment_monthly_comparison", INVESTMENT_MONTHLY_COMPARISON_VARIANTS)
    return template.format(
        verb=verb,
        value=value,
        period=period,
        state=state,
    )


def _format_market_change_sentence(change: float, *, weekly: bool = False) -> str:
    direction = "em alta" if change > 0 else "em baixa" if change < 0 else "estavel"
    value = format_percent(abs(change), digits=1)
    session = _market_session_label()
    if weekly:
        if direction == "estavel":
            return "Carteira ficou estavel na semana."
        return f"Carteira fechou a semana {direction}, {value}."
    if session == "closed":
        if direction == "estavel":
            return "Mercado fechou estavel para sua carteira."
        return f"Mercado fechou {direction} para sua carteira, {value}."
    if session == "open":
        if direction == "estavel":
            return "Mercado segue estavel para sua carteira."
        return f"Mercado segue {direction} para sua carteira, {value}."
    if direction == "estavel":
        return "Sua carteira vem estavel desde o ultimo fechamento."
    return f"Sua carteira vem {direction} desde o ultimo fechamento, {value}."


def _investment_position_fallback_brief(snapshot: dict) -> str:
    metrics = snapshot.get("metric_map") or {}
    patrimonio = parse_currency_value(metrics.get("patrimonio"))
    invested = parse_currency_value(metrics.get("valor investido"))
    variation = parse_percent_value(metrics.get("variacao"))
    profitability = parse_percent_value(metrics.get("rentabilidade"))

    if variation is not None:
        direction = "acima" if variation > 0 else "abaixo" if variation < 0 else "em linha"
        if direction == "em linha":
            return "Carteira está em linha com o valor investido; ainda falta histórico diário para comparar com ontem."
        return (
            f"Carteira está {direction} do valor investido em "
            f"{format_percent(abs(variation), digits=1)}; ainda falta histórico diário para comparar com ontem."
        )

    if patrimonio is not None and invested not in (None, 0):
        change = _percent_change(patrimonio, invested)
        if change is not None:
            direction = "acima" if change > 0 else "abaixo" if change < 0 else "em linha"
            if direction == "em linha":
                return "Carteira está em linha com o valor investido; ainda falta histórico diário para comparar com ontem."
            return (
                f"Carteira está {direction} do valor investido em "
                f"{format_percent(abs(change), digits=1)}; ainda falta histórico diário para comparar com ontem."
            )

    if profitability is not None:
        return f"Carteira monitorada com rentabilidade acumulada de {format_percent(profitability, digits=1)}; ainda falta histórico diário para comparar com ontem."

    return "Carteira monitorada, mas ainda sem historico suficiente para comparar alta ou queda."


def _crypto_closed_market_brief(snapshot: dict) -> str:
    current = _current_investment_sample(snapshot)
    current_value = current.get("crypto_balance_value")
    if current_value is None:
        return ""

    previous = _latest_sample_before(_load_investment_history(), _today())
    previous_value = previous.get("crypto_balance_value") if previous else None
    change = _percent_change(current_value, previous_value)
    if change is None:
        return "Cripto segue no radar, sem comparativo salvo para o fim de semana."
    return _format_change_sentence("Cripto na carteira", change, "desde o ultimo snapshot")


def _investment_freshness_notice(snapshot: dict) -> str:
    try:
        stamp = float(snapshot.get("updated_at") or 0)
        updated = datetime.fromtimestamp(stamp) if stamp > 0 else None
    except (ValueError, TypeError, OSError, OverflowError):
        updated = None
    if updated is None:
        return "Carteira sem data de atualização confiável; não dá para informar a variação de hoje."
    if updated.date() != _today():
        from tools.investment_tools import BACKGROUND_REFRESH_SECONDS

        age_seconds = time() - stamp
        if INVESTMENT_BACKGROUND_REFRESH_ENABLED and 0 <= age_seconds < BACKGROUND_REFRESH_SECONDS:
            hours = BACKGROUND_REFRESH_SECONDS // 3600
            return f"Carteira ainda dentro do intervalo de {hours} horas entre atualizações automáticas."
        return (
            "Carteira desatualizada; é preciso atualizar antes de informar a variação de hoje."
        )
    return ""


def _monthly_dividend_brief(snapshot: dict) -> str:
    month = _today().strftime("%Y-%m")
    try:
        captured_at = float(snapshot.get("updated_at") or 0)
        if captured_at > 0 and month > datetime.fromtimestamp(captured_at).strftime("%Y-%m"):
            return ""
    except (ValueError, TypeError, OSError, OverflowError):
        pass
    monthly = snapshot.get("monthly_received_dividends") or {}
    dividends = monthly.get(month) if isinstance(monthly, dict) else None
    if isinstance(dividends, (int, float)):
        return f"proventos recebidos neste mês de {format_brl(dividends)}"
    return ""


def _saved_investment_values_brief(snapshot: dict) -> str:
    metrics = snapshot.get("metric_map") or {}
    parts = []
    variation = parse_percent_value(metrics.get("variacao"))
    if variation is None:
        variation = _percent_change(
            parse_currency_value(metrics.get("patrimonio")),
            parse_currency_value(metrics.get("valor investido")),
        )
    if variation is not None:
        parts.append(f"variação de {format_percent(variation)} em relação ao valor investido")
    else:
        profitability = parse_percent_value(metrics.get("rentabilidade"))
        if profitability is not None:
            parts.append(f"rentabilidade acumulada de {format_percent(profitability)}")
    monthly_brief = _monthly_dividend_brief(snapshot)
    if monthly_brief:
        parts.append(monthly_brief)
    if not parts:
        return ""
    return "Carteira: " + "; ".join(parts) + "."


def _investment_brief() -> str:
    snapshot = load_investment_snapshot()
    text = _investment_snapshot_brief(snapshot)
    monthly = _monthly_dividend_brief(snapshot)
    if monthly and monthly not in text:
        text += " " + monthly[0].upper() + monthly[1:] + "."
    return text


def _investment_snapshot_brief(snapshot: dict) -> str:
    today = _today()
    notice = _investment_freshness_notice(snapshot)
    if notice:
        return _saved_investment_values_brief(snapshot) or notice
    if not _is_b3_market_day(today):
        return " ".join(part for part in (
            _saved_investment_values_brief(snapshot), _crypto_closed_market_brief(snapshot)
        ) if part)

    current = _current_investment_sample(snapshot)
    history = _load_investment_history()
    weekly = today.weekday() == 4 and _market_session_label() == "closed"
    if weekly:
        baseline = _week_baseline_sample(history, today)
        period = "esta semana"
    else:
        baseline, period = _month_baseline_sample(history, today)
        if baseline is None:
            baseline = _latest_sample_before(history, today)
            period = "o último fechamento disponível"

    change = _percent_change(current.get("patrimonio_value"), baseline.get("patrimonio_value") if baseline else None)
    if change is not None:
        if weekly:
            return _format_market_change_sentence(change, weekly=True)
        if period == "o último fechamento disponível":
            return _format_market_change_sentence(change)
        return _format_monthly_comparison_sentence(change, period)

    current_profitability = current.get("rentabilidade_percent")
    baseline_profitability = baseline.get("rentabilidade_percent") if baseline else None
    if current_profitability is not None and baseline_profitability is not None:
        delta = float(current_profitability) - float(baseline_profitability)
        direction = "melhorou" if delta > 0 else "piorou" if delta < 0 else "ficou estavel"
        if direction == "ficou estavel":
            return f"Carteira ficou estavel em rentabilidade {period}."
        return f"Carteira {direction} {format_percent(abs(delta), digits=1)} ponto percentual em rentabilidade {period}."

    return _investment_position_fallback_brief(snapshot)


def _portfolio_radar_brief() -> str:
    try:
        return _polish_pt_br(
            format_investment_active_radar_brief(
                max_days_until_dividend=DIVIDEND_BRIEF_LOOKAHEAD_DAYS,
                today=_today(),
            )
        )
    except Exception:
        pass

    try:
        report = format_investment_financial_report(
            max_days_until_dividend=DIVIDEND_BRIEF_LOOKAHEAD_DAYS,
            today=_today(),
        )
    except Exception:
        return "Radar da carteira indisponível agora."

    text = _polish_pt_br(report)
    if "Ainda não tenho dados suficientes" in text or "Ainda năo tenho dados suficientes" in text:
        return "Radar da carteira: atualize a carteira para eu cruzar alertas financeiros."

    text = text.replace("Relatório financeiro.", "").strip()
    text = re.sub(
        r"^Resumo:.*?(?=(Alocação atual:|Atenção:|Preço-teto:|Próximo dividendo|Notícia nova|Leitura geral:))",
        "",
        text,
        flags=re.I,
    ).strip()
    text = re.sub(
        r"^Alocação atual:.*?(?=(Atenção:|Preço-teto:|Próximo dividendo|Notícia nova|Leitura geral:))",
        "",
        text,
        flags=re.I,
    ).strip()

    if not text:
        return "Radar da carteira: sem alerta crítico novo salvo agora."

    signals = []
    attention_match = re.search(r"Atenção:\s*(.*?)(?=(Preço-teto:|Próximo dividendo|Notícia nova|Leitura geral:|$))", text, flags=re.I)
    if attention_match:
        tickers = re.findall(r"\b[A-Z]{4}\d{1,2}\b", attention_match.group(1))
        if tickers:
            signals.append("atenção em " + ", ".join(dict.fromkeys(tickers[:2])))

    ceiling_match = re.search(r"Preço-teto:\s*(.*?)(?=(Próximo dividendo|Notícia nova|Leitura geral:|$))", text, flags=re.I)
    if ceiling_match:
        tickers = re.findall(r"\b[A-Z]{4}\d{1,2}\b", ceiling_match.group(1))
        if tickers:
            signals.append("acima do teto: " + ", ".join(dict.fromkeys(tickers[:2])))

    dividend_match = re.search(r"Próximo dividendo no radar:\s*(.*?)(?=(Notícia nova|Leitura geral:|$))", text, flags=re.I)
    if dividend_match:
        signals.append(_compact_text(dividend_match.group(1).strip(), max_chars=80).rstrip("."))

    if signals:
        return "Radar da carteira: " + "; ".join(signals) + "."

    if "sem alerta crítico novo" in text.lower() or "leitura geral:" in text.lower():
        return "Radar da carteira: sem alerta novo agora."

    return "Radar da carteira: " + _compact_text(text, max_chars=220)


def _short_agenda_brief() -> str:
    summary = agenda_brief_summary()
    return _polish_pt_br(summary.replace("amanha", "amanhã"))


def _dividend_agenda_brief() -> str:
    try:
        return _polish_pt_br(
            format_upcoming_dividend_brief(
                limit=DIVIDEND_AGENDA_SCAN_LIMIT,
                max_days_until_payment=DIVIDEND_BRIEF_LOOKAHEAD_DAYS,
                today=_today(),
            )
        )
    except Exception:
        return ""


def _load_briefing_signal_state() -> dict[str, str]:
    try:
        data = json.loads(BRIEFING_SIGNAL_STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    announced = data.get("announced_dividends") if isinstance(data, dict) else {}
    return announced if isinstance(announced, dict) else {}


def _write_briefing_signal_state(announced: dict[str, str]) -> None:
    try:
        BRIEFING_SIGNAL_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        BRIEFING_SIGNAL_STATE_PATH.write_text(
            json.dumps({"announced_dividends": announced}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except OSError:
        return


def _dividend_payment_day_from_text(text: str, *, today: date) -> date | None:
    match = re.search(r"\bem\s+(\d{1,2})/(\d{1,2})\b", text, flags=re.I)
    if not match:
        return None
    try:
        candidate = date(today.year, int(match.group(2)), int(match.group(1)))
    except ValueError:
        return None
    if candidate < today and today.month == 12 and candidate.month == 1:
        candidate = candidate.replace(year=today.year + 1)
    return candidate if candidate >= today else None


def _new_dividend_agenda_brief(text: str, *, today: date | None = None) -> str:
    """Announce a dividend once, then repeat it only on the eve/payment day."""
    raw = " ".join(str(text or "").split()).rstrip(".")
    prefix = "Dividendos próximos:"
    if not raw.lower().startswith(prefix.lower()):
        return text

    current_day = today or _today()
    announced = _load_briefing_signal_state()
    entries = [entry.strip() for entry in raw[len(prefix) :].split(";") if entry.strip()]
    fresh_entries: list[str] = []
    for entry in entries:
        payment_day = _dividend_payment_day_from_text(entry, today=current_day)
        normalized = re.sub(r"\s+", " ", entry.lower()).strip()
        key = f"{payment_day.isoformat()}|{normalized}" if payment_day else normalized
        days_until_payment = (payment_day - current_day).days if payment_day else None
        should_repeat = days_until_payment is not None and days_until_payment <= DIVIDEND_REMINDER_DAYS
        last_announced = announced.get(key, announced.get(normalized))
        if last_announced is None or (should_repeat and last_announced != current_day.isoformat()):
            fresh_entries.append(entry)
            announced[key] = current_day.isoformat()
            if len(fresh_entries) >= 2:
                break

    if announced:
        _write_briefing_signal_state(announced)
    if not fresh_entries:
        return ""
    return prefix + " " + "; ".join(fresh_entries) + "."


def _radar_without_dividend_repeats(text: str) -> str:
    """The dividend section owns payment notices; radar keeps the other alerts."""
    prefix = "Radar da carteira: alertas ativos:"
    raw = _compact_text(text, max_chars=500).rstrip(".")
    if not raw.lower().startswith(prefix.lower()):
        return text
    signals = [part.strip() for part in raw[len(prefix) :].split(";") if part.strip()]
    signals = [part for part in signals if not re.search(r"\bpaga(?:\s+\w+)?\s+em\s+\d{1,2}/\d{1,2}\b", part, flags=re.I)]
    if not signals:
        return "Radar da carteira: sem alerta ativo novo agora."
    return prefix + " " + "; ".join(signals) + "."


def _short_reminders_brief() -> str:
    summary = list_reminders(limit=3)
    if "Nao ha lembretes pendentes" in summary:
        return ""
    return _compact_text(_polish_pt_br(summary), max_chars=220)


def _read_briefing_cache(path: Path, ttl_seconds: int) -> str:
    if ttl_seconds <= 0 or not path.exists():
        return ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return ""
    if not isinstance(data, dict):
        return ""
    if int(data.get("content_version") or 1) != BRIEFING_CONTENT_VERSION:
        return ""
    try:
        created_at = float(data.get("created_at") or 0)
    except Exception:
        return ""
    if not is_cache_fresh(created_at, ttl_seconds, now=time()):
        return ""
    text = str(data.get("text") or "").strip()
    return text


def _write_briefing_cache(path: Path, text: str) -> None:
    content = str(text or "").strip()
    if not content:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({"created_at": time(), "content_version": BRIEFING_CONTENT_VERSION, "text": content}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except OSError:
        return


def _build_daily_briefing(*, include_greeting: bool = True) -> str:
    market_day = _is_b3_market_day()
    sections = []
    if include_greeting:
        sections.append({"id": "greeting", "text": _time_greeting()})
    sections.extend([
        {"id": "climate", "text": _climate_brief()},
        {"id": "agenda", "text": _short_agenda_brief()},
        {"id": "investments", "text": _investment_brief()},
    ])
    dividend_brief = _new_dividend_agenda_brief(_dividend_agenda_brief())
    sections.append({"id": "dividends", "text": dividend_brief})
    if market_day and not _investment_freshness_notice(load_investment_snapshot()):
        radar_brief = _radar_without_dividend_repeats(_portfolio_radar_brief())
        sections.extend([
            {"id": "radar", "text": radar_brief},
        ])
    sections.extend([
        {"id": "focus", "text": focus_brief_summary()},
        {"id": "reminders", "text": _short_reminders_brief()},
    ])
    sections = apply_adaptive_briefing_layout(sections)
    return _polish_pt_br(" ".join(str(part.get("text") or "").strip() for part in sections if str(part.get("text") or "").strip()))


def daily_briefing(
    *,
    use_cache: bool = True,
    ttl_seconds: int = DEFAULT_BRIEFING_CACHE_TTL_SECONDS,
    include_greeting: bool = True,
) -> str:
    cache_enabled = bool(use_cache and include_greeting)
    if cache_enabled:
        cached = _read_briefing_cache(BRIEFING_CACHE_PATH, ttl_seconds)
        if cached:
            # Cached portfolio/weather text can be reused; an announced payment cannot.
            filtered = re.sub(
                r"Dividendos próximos:\s*[^.]+\.",
                lambda match: _new_dividend_agenda_brief(match.group(0)),
                cached,
            )
            return _vary_briefing_wording(" ".join(filtered.split()))
    briefing = _build_daily_briefing() if include_greeting else _build_daily_briefing(include_greeting=False)
    if cache_enabled:
        _write_briefing_cache(BRIEFING_CACHE_PATH, briefing)
    return _vary_briefing_wording(briefing)


def _vary_briefing_wording(text: str) -> str:
    """Vary stock wording at delivery, keeping cached facts and section order."""
    variants = {
        "agenda_empty": (
            "Agenda sem compromissos próximos.",
            "Não há compromissos na agenda de hoje nem de amanhã.",
            "Hoje e amanhã estão livres na agenda.",
        ),
        "focus_empty": (
            "Foco do dia: escolha uma prioridade curta e finalize antes de abrir novas frentes.",
            "Foco do dia: vale escolher uma coisa para concluir primeiro.",
            "Foco do dia: um passo pequeno pode ser um bom começo.",
            "Foco do dia: comece pelo que mais ajuda você agora.",
        ),
        "radar_empty": (
            "Radar da carteira: sem alerta novo agora.",
            "Radar da carteira: nenhum alerta novo por aqui.",
            "Radar da carteira: não há novos alertas neste resumo.",
        ),
    }
    for key, options in variants.items():
        if options[0] in text:
            text = text.replace(options[0], next_phrase(f"briefing_wording:{key}", options))
    return text


def daily_routine() -> str:
    sections = [
        daily_briefing(),
        "Rotina pronta: comandos, voz, navegador, lembretes e carteira local ficam no caminho curto.",
        "Noticias, visao pesada e treinos entram sob demanda, para nao disputar atencao quando voce nao pediu.",
        "Atalho pratico: diga 'modo programacao' para abrir o painel de trabalho, ou 'saude do Axel' para ver o painel operacional.",
    ]
    return _polish_pt_br(" ".join(part.strip() for part in sections if str(part or "").strip()))
