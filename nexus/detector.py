"""Decide, métrica a métrica, quando o comportamento saiu do normal."""

from collections import deque
from dataclasses import dataclass

from .stats import baseline, trend


@dataclass(frozen=True)
class Rules:
    floor: float  # menor espalhamento considerado, em pontos percentuais
    limit: float  # acima disso é problema mesmo que seja o costume
    forecast: bool  # faz sentido prever quando chega a 100%?


RULES = {
    "cpu": Rules(floor=5.0, limit=95.0, forecast=False),
    "memoria": Rules(floor=2.0, limit=92.0, forecast=True),
    "disco": Rules(floor=0.5, limit=95.0, forecast=True),
}

WINDOW = 60  # amostras que formam o "normal"
WARMUP = 20  # antes disso não há normal para comparar
CONFIRM = 5  # amostras seguidas para abrir ou fechar um episódio
THRESHOLD = 4.0  # desvios robustos
TREND_WINDOW = 90
TREND_STEP = 10.0  # segundos entre pontos da tendência: a janela cobre 15 minutos
MIN_RISE = 4.0  # pontos que a série precisa subir para a tendência valer


@dataclass(frozen=True)
class Verdict:
    expected: float | None
    low: float | None
    high: float | None
    abnormal: str | None  # "desvio", "limite" ou None
    seconds_to_full: float | None


class Detector:
    def __init__(self, rules: Rules):
        self.rules = rules
        self.normal: deque[float] = deque(maxlen=WINDOW)
        self.recent: deque[tuple[float, float]] = deque(maxlen=TREND_WINDOW)
        self.outside = 0
        self.inside = 0
        self.over = 0  # amostras seguidas acima do limite
        self.active: str | None = None
        self.age = 0

    def push(self, t: float, value: float) -> Verdict:
        expected = low = high = None
        deviates = False
        if len(self.normal) >= WARMUP:
            expected, spread = baseline(list(self.normal), self.rules.floor)
            low, high = expected - THRESHOLD * spread, expected + THRESHOLD * spread
            deviates = not low <= value <= high
        kind = "limite" if value >= self.rules.limit else "desvio" if deviates else None

        self.over = self.over + 1 if kind == "limite" else 0

        if kind:
            self.outside, self.inside = self.outside + 1, 0
            # Um pico rápido não basta para promover um desvio a "limite".
            if self.over >= CONFIRM:
                self.active = "limite"
            elif self.outside >= CONFIRM and self.active is None:
                self.active = "desvio"
        else:
            self.inside, self.outside = self.inside + 1, 0
            if self.inside >= CONFIRM:
                self.active = None

        # O normal não aprende com o que é anormal. Se o episódio durar demais,
        # passa a ser o novo costume.
        self.age = self.age + 1 if self.active else 0
        if not self.recent or t - self.recent[-1][0] >= TREND_STEP:
            self.recent.append((t, value))
        forecast = self._forecast(value)
        # Subida contínua também não é "normal": sem isso a faixa acompanharia o
        # vazamento e nunca o acusaria.
        if (not kind and forecast is None) or self.age > 10 * WINDOW:
            self.normal.append(value)

        return Verdict(expected, low, high, self.active, forecast)

    def _forecast(self, value: float) -> float | None:
        if not self.rules.forecast or len(self.recent) < TREND_WINDOW:
            return None
        points = list(self.recent)[::3]
        _, rising = trend(points)
        # A velocidade vem da metade recente: a janela inteira ainda traz o trecho
        # parado de antes da subida e faria a previsão parecer muito distante.
        slope, rising_now = trend(points[len(points) // 2 :])
        if slope <= 0 or rising < 0.75 or rising_now < 0.85 or slope * (points[-1][0] - points[0][0]) < MIN_RISE:
            return None
        return max(0.0, (100.0 - value) / slope)
