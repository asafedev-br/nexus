"""Diagnóstico geral: transforma a configuração lida em recomendações claras."""

GB = 1024**3


def size(bytes_: int) -> str:
    if bytes_ >= GB:
        return f"{bytes_ / GB:.1f} GB".replace(".", ",")
    return f"{bytes_ / 1024**2:.0f} MB"


def score(items: list[dict]) -> int:
    """Nota de 0 a 100: cada problema tira 15 pontos, cada ponto de atenção tira 7."""
    cost = {"problema": 15, "atencao": 7}
    return max(0, 100 - sum(cost.get(i["level"], 0) for i in items))


def checkup(info: dict, junk: list[dict], moves: list[dict]) -> list[dict]:
    """Cada item: nível ("ok", "atencao" ou "problema"), título e o que fazer."""
    items = []

    def add(level, title, detail):
        items.append({"level": level, "title": title, "detail": detail})

    for disk in info["disks"]:
        free = 100 - disk["percent"]
        level = "problema" if free < 10 else "atencao" if free < 20 else "ok"
        advice = "Libere espaço: o Windows precisa de folga para atualizar." if level != "ok" else "Folga suficiente."
        add(level, f"Disco {disk['name']} com {disk['free_gb']:.0f} GB livres", advice)

    used = info["memory_percent"]
    level = "problema" if used >= 94 else "atencao" if used >= 80 else "ok"
    advice = "Feche o que não estiver usando. Se for sempre assim, mais memória ajuda." if level != "ok" else "Há folga para abrir mais coisas."
    add(level, f"Memória {used:.0f}% ocupada, de {info['memory_gb']} GB", advice)

    if gpu := info.get("gpu"):
        temp = gpu["temperature"]
        level = "problema" if temp >= 90 else "atencao" if temp >= 80 else "ok"
        advice = "Verifique a ventilação e a poeira do gabinete." if level != "ok" else "Temperatura tranquila."
        add(level, f"Placa de vídeo a {temp:.0f} °C", advice)

    days = info["uptime_hours"] / 24
    if days >= 7:
        add("atencao", f"Ligado há {days:.0f} dias", "Reinicie: atualizações pendentes e programas acumulados saem da frente.")
    else:
        add("ok", "Reiniciado há pouco tempo", "Nada a fazer.")

    count = len(info["startup"])
    level = "atencao" if count > 8 else "ok"
    advice = "Desligue abaixo os que você não precisa."
    add(level, f"{count} programas abrem com o Windows", advice if level != "ok" else "Quantidade razoável.")

    total = sum(j["bytes"] for j in junk)
    level = "atencao" if total >= GB else "ok"
    add(level, f"{size(total)} em arquivos temporários", "Use a limpeza abaixo." if total else "Nada parado.")

    level = "atencao" if len(moves) > 20 else "ok"
    add(level, f"{len(moves)} arquivos soltos em Downloads", "Use a organização abaixo." if moves else "Pasta em ordem.")

    order = {"problema": 0, "atencao": 1, "ok": 2}
    return sorted(items, key=lambda i: order[i["level"]])
