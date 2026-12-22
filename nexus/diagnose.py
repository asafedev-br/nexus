"""Traduz um episódio em uma explicação e um próximo passo."""

from .model import NAMES, Event, Process, Sample


def duration(seconds: float) -> str:
    if seconds < 90:
        return f"{round(seconds)} s"
    if seconds < 5400:
        return f"{round(seconds / 60)} min"
    if seconds < 172800:
        return f"{round(seconds / 3600)} h"
    return f"{round(seconds / 86400)} dias"


def culprit(metric: str, sample: Sample) -> Process | None:
    if metric == "disco" or not sample.processes:
        return None
    key = (lambda p: p.cpu) if metric == "cpu" else (lambda p: p.memory)
    top = max(sample.processes, key=key)
    # Menos de 10% não explica o episódio; melhor não apontar ninguém.
    return top if key(top) >= 10 else None


ACTIONS = {
    "cpu": "Veja se o programa está travado em um laço. Feche e abra de novo se não estiver fazendo nada útil.",
    "memoria": "Salve o que estiver aberto e reinicie o programa. Se a memória voltar a subir, pode ser vazamento.",
    "disco": "Libere espaço: esvazie a lixeira e procure arquivos grandes e antigos em Downloads.",
}


def grower(before: tuple[Process, ...], now: tuple[Process, ...]) -> tuple[Process, float] | None:
    """Programa cuja memória mais cresceu; é ele, não o maior, que explica uma subida."""
    old = {p.name: p.memory for p in before}
    gains = [(p, p.memory - old.get(p.name, 0.0)) for p in now]
    best = max(gains, key=lambda g: g[1], default=None)
    return best if best and best[1] >= 3 else None


def diagnose(
    metric: str,
    kind: str,
    sample: Sample,
    expected: float | None,
    seconds: float | None = None,
    earlier: tuple[Process, ...] = (),
) -> Event:
    name = NAMES[metric]
    value = getattr(sample, metric)
    top = culprit(metric, sample)
    who = ""
    grown = grower(earlier, sample.processes) if kind == "tendencia" and metric == "memoria" else None
    if grown:
        who = f" Quem mais cresceu foi {grown[0].name}: {grown[1]:.0f} pontos a mais."
    elif top and kind != "tendencia":
        share = top.cpu if metric == "cpu" else top.memory
        who = f" Quando o aviso começou, o maior consumo era de {top.name}, com {share:.0f}%."

    if kind == "tendencia":
        title = f"{name}: enche em cerca de {duration(seconds or 0)}"
        text = f"Começou a subir sem parar quando estava em {value:.0f}%."
    elif kind == "limite":
        title = f"{name} no limite"
        text = f"Passou de {value:.0f}%, faixa em que o computador começa a engasgar."
    else:
        title = f"{name} fora do padrão"
        direction = "acima" if expected is None or value > expected else "abaixo"
        usual = f" O costume recente é {expected:.0f}%." if expected is not None else ""
        text = f"Foi a {value:.0f}%, {direction} do normal deste computador.{usual}"
    return Event(metric, kind, sample.t, None, title, text + who, ACTIONS[metric])
