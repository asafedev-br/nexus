"""Histórico de saúde: o que foi gravado, resumido por dia e por hora, e o que mudou."""

from datetime import datetime, timedelta

WEEKDAYS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
VALUES = ("cpu", "memoria", "disco", "temperatura")
HOURS = 24  # quantas horas a visão por hora mostra
RECENT_HOURS = 6  # "agora" contra o resto, na visão por hora
MIN_SAMPLES = 30  # um minuto de leituras ao vivo; menos que isso não representa o período
# métrica: (mudança que vale ser dita, sujeito, unidade, "subiu", "desceu")
CHANGES = {
    "cpu": (5, "o processador", "pontos", "trabalhou mais", "trabalhou menos"),
    "memoria": (5, "a memória", "pontos", "ficou mais ocupada", "ficou mais livre"),
    "disco": (2, "o disco", "pontos", "ficou mais cheio", "ficou mais vazio"),
    "temperatura": (5, "a temperatura", "graus", "subiu", "caiu"),
}


def _average(buckets: list[dict], key: str) -> float | None:
    """Média ponderada pelo número de leituras; ignora onde a medida não existe."""
    found = [(b[key], b["count"]) for b in buckets if b.get(key) is not None]
    total = sum(count for _, count in found)
    return sum(value * count for value, count in found) / total if total else None


def _peak(buckets: list[dict], key: str) -> float | None:
    values = [b[key] for b in buckets if b.get(key) is not None]
    return max(values) if values else None


def _point(key: datetime, label: str, name: str, buckets: list[dict], alerts: list[dict]) -> dict:
    if sum(b["count"] for b in buckets) < MIN_SAMPLES:
        buckets = []
    point = {"key": int(key.timestamp()), "label": label, "name": name, "count": sum(b["count"] for b in buckets)}
    for value in VALUES:
        average, peak = _average(buckets, value), _peak(buckets, f"{value}_max")
        point[value] = None if average is None else round(average, 1)
        point[f"{value}_max"] = None if peak is None else round(peak, 1)
    point["alertas"] = len(alerts)
    point["avisos"] = list(dict.fromkeys(e["title"] for e in alerts))[:3]
    return point


def _series(hours: list[dict], events: list[dict], start: datetime, end: datetime, step: timedelta, names) -> list[dict]:
    """Um ponto por período entre o começo e o fim, com buracos onde o PC estava desligado."""
    points = []
    moment = start
    while moment <= end:
        after = moment + step
        lower, upper = moment.timestamp(), after.timestamp()
        points.append(
            _point(
                moment,
                *names(moment),
                [h for h in hours if lower <= h["t"] < upper],
                [e for e in events if lower <= e["start"] < upper],
            )
        )
        moment = after
    return points


def _number(value: float) -> str:
    return str(int(round(value, 1) + 0.5))  # meio sobe, como nos números da tela


def phrase(recent: list[dict], before: list[dict], when: str, than: str) -> str:
    """A mudança que mais pesa entre os dois trechos, em uma frase."""
    changes = []
    for key, (threshold, subject, unit, up, down) in CHANGES.items():
        now, then = _average(recent, key), _average(before, key)
        if now is None or then is None or abs(now - then) < threshold:
            continue
        suffix = "°C" if key == "temperatura" else "%"
        changes.append(
            (
                abs(now - then) / threshold,
                f"{subject} {up if now > then else down}: média de {_number(now)}{suffix}, "
                f"{_number(abs(now - then))} {unit} {'acima' if now > then else 'abaixo'} {than}",
            )
        )
    count = sum(p["alertas"] for p in recent)
    earlier = sum(p["alertas"] for p in before)
    alerts = f"Alertas: {count}, contra {earlier} n{than[1:]}."
    if not changes:
        return f"{when}, o uso ficou parecido com o {than}. {alerts}"
    return f"{when}, {max(changes)[1]}. {alerts}"


def _view(points: list[dict], recent_size: int, when, than: str) -> dict:
    known = [p for p in points if p["count"]]
    if len(known) < 2:
        return {"points": points, "phrase": None}
    size = min(recent_size, len(known) // 2)
    return {"points": points, "phrase": phrase(known[-size:], known[:-size], when(known[-size:]), than)}


def summarize(hours: list[dict], events: list[dict]) -> dict:
    """Recebe as horas gravadas (Store.hours) e os episódios; devolve as duas visões."""
    if not hours:
        return {"dias": {"points": [], "phrase": None}, "horas": {"points": [], "phrase": None}}
    first = datetime.fromtimestamp(hours[0]["t"]).replace(minute=0, second=0, microsecond=0)
    last = datetime.fromtimestamp(hours[-1]["t"]).replace(minute=0, second=0, microsecond=0)
    # Um aviso sem leituras da mesma época não tem o que explicar.
    events = [e for e in events if e["start"] >= first.timestamp()]

    day = {"hour": 0}
    days = _series(
        hours,
        events,
        first.replace(**day),
        last.replace(**day),
        timedelta(days=1),
        lambda d: (f"{d:%d/%m}", f"{WEEKDAYS[d.weekday()]}, {d:%d/%m}"),
    )
    recent = _series(
        hours,
        events,
        max(first, last - timedelta(hours=HOURS - 1)),
        last,
        timedelta(hours=1),
        lambda h: (f"{h:%H}h", f"{h:%d/%m}, das {h:%H}h às {h + timedelta(hours=1):%H}h"),
    )
    return {
        "dias": _view(days, 1, lambda p: f"Em {p[-1]['label']}", "dos dias anteriores"),
        "horas": _view(
            recent,
            RECENT_HOURS,
            lambda p: "Na última hora com leitura" if len(p) == 1 else f"Nas últimas {len(p)} horas com leitura",
            "das horas anteriores",
        ),
    }
