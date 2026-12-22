"""Lê a configuração do computador. Só leitura."""

import os
import platform
import shutil
import subprocess
import time
from pathlib import Path

import psutil

GB = 1024**3


def gpu() -> dict | None:
    """Nome, temperatura e memória da placa NVIDIA. Sem `nvidia-smi`, devolve None."""
    tool = shutil.which("nvidia-smi")
    if not tool:
        return None
    try:
        out = subprocess.run(
            [tool, "--query-gpu=name,temperature.gpu,memory.total,driver_version", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout.splitlines()[0]
        name, temp, memory, driver = (part.strip() for part in out.split(","))
        return {"name": name, "temperature": float(temp), "memory_gb": round(float(memory) / 1024), "driver": driver}
    except (OSError, subprocess.SubprocessError, IndexError, ValueError):
        return None


def cpu_name() -> str:
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    except (ImportError, OSError):
        return platform.processor() or "desconhecido"


def disks() -> list[dict]:
    found = []
    for part in psutil.disk_partitions():
        try:
            use = psutil.disk_usage(part.mountpoint)
        except OSError:  # leitor de cartão vazio, unidade de rede caída
            continue
        if use.total:
            found.append({"name": part.mountpoint, "total_gb": round(use.total / GB), "free_gb": round(use.free / GB, 1), "percent": use.percent})
    return found


def startup() -> list[str]:
    """Programas que abrem junto com o Windows (registro e pasta Inicializar)."""
    names: set[str] = set()
    try:
        import winreg

        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, r"Software\Microsoft\Windows\CurrentVersion\Run") as key:
                    for i in range(winreg.QueryInfoKey(key)[1]):
                        names.add(winreg.EnumValue(key, i)[0])
            except OSError:
                continue
    except ImportError:
        return []
    folder = Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs\Startup"
    if folder.is_dir():
        names.update(p.stem for p in folder.iterdir() if p.name.lower() != "desktop.ini")
    return sorted(names, key=str.lower)


def info() -> dict:
    memory = psutil.virtual_memory()
    return {
        "os": f"{platform.system()} {platform.release()}",
        "cpu": cpu_name(),
        "cores": psutil.cpu_count(logical=False),
        "threads": psutil.cpu_count(),
        "memory_gb": round(memory.total / GB),
        "memory_percent": memory.percent,
        "gpu": gpu(),
        "disks": disks(),
        "uptime_hours": round((time.time() - psutil.boot_time()) / 3600, 1),
        "startup": startup(),
    }
