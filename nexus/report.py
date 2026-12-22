"""Resumo do histórico gravado, para ler no terminal ou colar em um chamado."""

from datetime import datetime

from .store import Store


def clock(t: float) -> str:
    return datetime.fromtimestamp(t).strftime("%d/%m %H:%M")


def report(store: Store, since: float) -> str:
    samples = store.samples(since)
    if not samples:
        return "Nenhuma leitura no período."
    lines = [f"De {clock(samples[0]['t'])} a {clock(samples[-1]['t'])}, {len(samples)} leituras.", ""]
    for key, name in (("cpu", "Processador"), ("memoria", "Memória"), ("disco", "Disco")):
        values = [s[key] for s in samples]
        lines.append(f"{name}: média {sum(values) / len(values):.0f}%, pico {max(values):.0f}%")
    events = [e for e in reversed(store.events()) if e["end"] is None or e["end"] >= since]
    lines += ["", f"Avisos: {len(events)}"]
    lines += [f"  {clock(e['start'])}  {e['title']}. {e['explanation']}" for e in events]
    return "\n".join(lines)
