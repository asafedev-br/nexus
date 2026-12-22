"""Liga detectores e diagnóstico, guardando os episódios abertos."""

from collections import deque
from dataclasses import asdict

from .detector import RULES, TREND_WINDOW, Detector
from .diagnose import diagnose
from .model import METRICS, Event, Sample

PATIENCE = 15  # amostras


class Engine:
    def __init__(self):
        self.detectors = {m: Detector(RULES[m]) for m in METRICS}
        self.open: dict[tuple[str, str], Event] = {}
        self.events: list[Event] = []
        self.past: deque = deque(maxlen=TREND_WINDOW)  # programas de 15 min atrás
        self.quiet: dict[tuple[str, str], int] = {}

    def push(self, sample: Sample) -> dict:
        frame: dict = {"t": sample.t, "temperatura": sample.temperatura, "metrics": {}}
        self.past.append(sample.processes)
        for metric, detector in self.detectors.items():
            value = getattr(sample, metric)
            verdict = detector.push(sample.t, value)
            frame["metrics"][metric] = {
                "value": round(value, 1),
                "low": None if verdict.low is None else round(max(0.0, verdict.low), 1),
                "high": None if verdict.high is None else round(min(100.0, verdict.high), 1),
                "abnormal": verdict.abnormal,
            }
            self._track((metric, "anomalia"), verdict.abnormal, sample, verdict)
            self._track((metric, "tendencia"), "tendencia" if verdict.seconds_to_full is not None else None, sample, verdict)
        frame["processes"] = [asdict(p) for p in sample.processes]
        frame["open"] = [asdict(e) for e in self.open.values()]
        return frame

    def _track(self, key, kind, sample, verdict):
        current = self.open.get(key)
        # A previsão oscila com o ruído: só fecha depois de um tempo sem sinal.
        self.quiet[key] = 0 if kind else self.quiet.get(key, 0) + 1
        if kind is None:
            if current and (key[1] != "tendencia" or self.quiet[key] >= PATIENCE):
                current.end = sample.t
                del self.open[key]
        elif current is None or (kind == "limite" and current.kind != "limite"):
            if current:
                current.end = sample.t
            event = diagnose(key[0], kind, sample, verdict.expected, verdict.seconds_to_full, self.past[0])
            self.open[key] = event
            self.events.append(event)
