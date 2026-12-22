"""Junta configuração, diagnóstico, limpeza e organização num relatório só."""

from . import cleanup, organize, startup, system
from .checkup import checkup, score

GB = 1024**3


def report(places: dict | None = None, folder=None, log=None) -> dict:
    info = system.info()
    autostart = startup.entries()
    if autostart:  # o diagnóstico conta só o que de fato abre
        info["startup"] = [e["name"] for e in autostart if e["enabled"]]
    junk = cleanup.scan(places)
    moves = organize.plan(folder)
    checks = checkup(info, junk, moves)
    return {"info": info, "autostart": autostart, "score": score(checks), "checks": checks, "junk": junk, "moves": moves, "undo": organize.can_undo(log)}


def example() -> dict:
    """Máquina fictícia para a demonstração na web."""
    info = {
        "os": "Windows 11", "cpu": "Processador de exemplo", "cores": 6, "threads": 12,
        "memory_gb": 16, "memory_percent": 71.0,
        "gpu": {"name": "Placa de exemplo", "temperature": 52.0, "memory_gb": 8, "driver": "1.0"},
        "disks": [{"name": "C:\\", "total_gb": 466, "free_gb": 61.0, "percent": 86.9}],
        "uptime_hours": 214.0,
        "startup": ["Antivírus", "Chat", "Drive", "Jogos", "Música", "Nuvem", "Notas", "Reuniões", "Teclado", "Vídeo"],
    }
    junk = [
        {"id": "usuario", "label": "Temporários do seu usuário", "path": "pasta temporária", "files": 3214, "bytes": int(2.4 * GB)},
        {"id": "despejos", "label": "Relatórios de travamento de programas", "path": "CrashDumps", "files": 9, "bytes": int(0.6 * GB)},
    ]
    names = [("foto-viagem.jpg", "Imagens"), ("boleto.pdf", "Documentos"), ("instalador-jogo.exe", "Instaladores"), ("fotos.zip", "Compactados"), ("aula.mp4", "Videos")]
    moves = [{"name": f"{i + 1:02d}-{name}", "group": group, "bytes": 2_000_000} for i in range(6) for name, group in names]
    checks = checkup(info, junk, moves)
    autostart = [{"id": f"user:{name}", "name": name, "enabled": True, "editable": True} for name in info["startup"]]
    return {"info": info, "autostart": autostart, "score": score(checks), "checks": checks, "junk": junk, "moves": moves, "undo": False}
