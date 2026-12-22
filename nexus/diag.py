"""Teste de internet, troca de DNS e um benchmark simples, comparável só entre testes do NEXUS."""

import hashlib
import json
import os
import re
import socket
import tempfile
import time
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import journal, winrun
from .pc import ask, row
from .winrun import ToolError

SPEED = "https://speed.cloudflare.com"
DNS_SERVERS = {"Cloudflare": ("1.1.1.1", "1.0.0.1"), "Google": ("8.8.8.8", "8.8.4.4"), "Quad9": ("9.9.9.9", "149.112.112.112")}


def ping(host: str, run=winrun.run) -> dict:
    count = "-n" if os.name == "nt" else "-c"
    text = run(["ping", count, "6", host], 40, False)
    times = [float(t) for t in re.findall(r"(?:tempo|time)[=<]\s*(\d+(?:[.,]\d+)?)\s*ms", text.replace(",", "."))]
    if not times:
        return {"ms": None, "loss": 100, "jitter": None}
    jitter = sum(abs(a - b) for a, b in zip(times, times[1:])) / max(1, len(times) - 1)
    return {"ms": round(sum(times) / len(times)), "loss": round(100 * (6 - len(times)) / 6), "jitter": round(jitter)}


def gateway(run=winrun.powershell) -> str:
    found = ask("Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue | Sort-Object RouteMetric | Select-Object -First 1 NextHop", run)
    address = found[0].get("NextHop", "") if found else ""
    return address if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", address) else ""


def transfer(upload: bool, seconds: float = 8, opener=urllib.request.urlopen) -> float:
    """Megabits por segundo, repetindo pedidos até passar o tempo."""
    total, start = 0, time.perf_counter()
    while time.perf_counter() - start < seconds:
        if upload:
            data = bytes(250_000)
            request = urllib.request.Request(f"{SPEED}/__up", data=data, headers={"User-Agent": "NEXUS"})
            with opener(request, timeout=20) as answer:
                answer.read()
            total += len(data)
        else:
            request = urllib.request.Request(f"{SPEED}/__down?bytes=10000000", headers={"User-Agent": "NEXUS"})
            with opener(request, timeout=20) as answer:
                while block := answer.read(1 << 16):
                    total += len(block)
                    if time.perf_counter() - start >= seconds:
                        break
    return round(total * 8 / (time.perf_counter() - start) / 1e6, 1)


def resolve_ms(names=("microsoft.com", "wikipedia.org", "github.com")) -> int | None:
    start = time.perf_counter()
    try:
        for name in names:
            socket.getaddrinfo(name, 443)
    except OSError:
        return None
    return round(1000 * (time.perf_counter() - start) / len(names))


def verdict(router: dict, internet: dict) -> str:
    if internet["ms"] is None:
        return "O computador fala com o roteador, mas não com a internet: o problema é no provedor." if router.get("ms") is not None else "Sem conexão: confira o cabo ou o Wi-Fi."
    if router.get("ms") is not None and (router["ms"] > 30 or router["loss"] > 0):
        return "A demora já começa no caminho até o roteador: aproxime do Wi-Fi ou use cabo."
    if internet["ms"] > 100 or internet["loss"] > 0:
        return "O caminho até o roteador está bom; a instabilidade é do provedor."
    return "Conexão estável."


def internet(report=lambda _: None, run=winrun.run, run_ps=winrun.powershell, speed=transfer, dns=resolve_ms, file: Path | None = None) -> list[dict]:
    report("medindo o roteador")
    address = gateway(run_ps)
    router = ping(address, run) if address else {"ms": None, "loss": 100, "jitter": None}
    report("medindo a internet")
    far = ping("1.1.1.1", run)
    ms = lambda p: "sem resposta" if p["ms"] is None else f"{p['ms']} ms, perda de {p['loss']}%, variação de {p['jitter']} ms"
    rows = [row("Diagnóstico", verdict(router, far), level="ok" if far["ms"] is not None else "bad"), row("Roteador", ms(router), gauge="Roteador", value=router["ms"], unit="ms", max=100), row("Internet (1.1.1.1)", ms(far), gauge="Ping", value=far["ms"], unit="ms", max=200)]
    found = dns()
    rows.append(row("Resposta do DNS", "sem resposta" if found is None else f"{found} ms"))
    for upload, label in ((False, "Download"), (True, "Upload")):
        report(f"medindo {label.lower()}")
        try:
            mbps = speed(upload)
            rows.append(row(label, f"{mbps} Mbps (servidor da Cloudflare)", gauge=label, value=mbps, unit="Mbps", max=100 if mbps <= 100 else 1000))
        except OSError:
            rows.append(row(label, "não foi possível medir", level="bad"))
    file = file or Path.home() / ".nexus" / "internet.json"
    try:
        past = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        past = []
    now = f"ping {far['ms']} ms, " + ", ".join(f"{r['label'].lower()} {r['detail'].split(' (')[0]}" for r in rows[-2:])
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps((past + [{"t": time.time(), "text": now}])[-20:]), encoding="utf-8")
    rows += [row(f"Teste de {time.strftime('%d/%m %H:%M', time.localtime(e['t']))}", e["text"]) for e in reversed(past[-4:])]
    return rows


def dns_options(run=winrun.run) -> list[dict]:
    rows = []
    for name, (first, _) in DNS_SERVERS.items():
        p = ping(first, run)
        rows.append(row(name, f"{first}, resposta em {p['ms']} ms" if p["ms"] is not None else f"{first}, sem resposta", id=name, ms=p["ms"]))
    rows.sort(key=lambda r: (r["ms"] is None, r["ms"] or 0))
    if rows and rows[0]["ms"] is not None:
        rows[0].update(badge="Mais rápido", level="ok")
    return rows


ACTIVE = "Get-NetAdapter -Physical | Where-Object Status -eq 'Up'"


PREVIOUS = (ACTIVE + " | ForEach-Object { $g=$_.InterfaceGuid; $v=foreach($p in 'Tcpip','Tcpip6'){ "
            "(Get-ItemProperty \"HKLM:\\SYSTEM\\CurrentControlSet\\Services\\$p\\Parameters\\Interfaces\\$g\" -ErrorAction SilentlyContinue).NameServer }; "
            "[pscustomobject]@{index=$_.ifIndex; servers=(($v | Where-Object { $_ }) -join ',')} }")


def change_dns(label: str, script: str, run, run_ps, log) -> None:
    before = ask(PREVIOUS, run_ps)
    run(script)
    journal.add("dns", label, {"before": before}, log)  # só anota o que de fato mudou


def set_dns(name: str, run=winrun.elevated, run_ps=winrun.powershell, log: Path | None = None) -> str:
    if name not in DNS_SERVERS:
        raise ToolError("escolha um DNS da lista")
    first, second = DNS_SERVERS[name]
    change_dns(f"DNS trocado para {name}", f"{ACTIVE} | Set-DnsClientServerAddress -ServerAddresses ('{first}','{second}'); Clear-DnsClientCache", run, run_ps, log)
    return f"DNS trocado para {name}. A Central Desfazer volta o anterior."


def reset_dns(run=winrun.elevated, run_ps=winrun.powershell, log: Path | None = None) -> str:
    change_dns("DNS no automático", f"{ACTIVE} | Set-DnsClientServerAddress -ResetServerAddresses; Clear-DnsClientCache", run, run_ps, log)
    return "DNS no automático do roteador. A Central Desfazer volta o anterior."


def restore_dns(before: list[dict], run=winrun.elevated) -> None:
    scripts = []
    for item in before:
        servers = [x for x in re.split(r"[ ,]+", item.get("servers") or "") if re.fullmatch(r"[0-9A-Fa-f.:]+", x)]
        target = f"-ServerAddresses ({','.join(winrun.quote(x) for x in servers)})" if servers else "-ResetServerAddresses"
        scripts.append(f"Set-DnsClientServerAddress -InterfaceIndex {int(item['index'])} {target}")
    if scripts:
        run("; ".join(scripts))


# Referência fixa: 1000 pontos em cada teste equivalem a estes números.
REFERENCE = {"Processador": 900.0, "Todos os núcleos": 5000.0, "Memória": 6000.0, "Disco (gravar)": 900.0, "Disco (ler)": 1800.0, "Uso do dia a dia": 8.0}


def measure(size: int = 256, seconds: float = 2.0) -> dict[str, float]:
    """MB por segundo em cada teste. `size` é o arquivo de disco em MB."""
    block = os.urandom(1 << 20)
    results = {}
    done, start = 0, time.perf_counter()
    while time.perf_counter() - start < seconds:
        hashlib.sha256(block).digest()
        done += 1
    results["Processador"] = done / (time.perf_counter() - start)
    with ThreadPoolExecutor() as pool:  # o sha256 solta a trava do Python em blocos grandes
        def spin(_):
            count, begin = 0, time.perf_counter()
            while time.perf_counter() - begin < seconds:
                hashlib.sha256(block).digest()
                count += 1
            return count
        start = time.perf_counter()
        results["Todos os núcleos"] = sum(pool.map(spin, range(os.cpu_count() or 4))) / (time.perf_counter() - start)
    # Dia a dia: compactar, como ao abrir e salvar documentos.
    text = (b"relatorio de vendas do mes; cliente, produto, valor\n" * 20000)[: 1 << 20]
    done, start = 0, time.perf_counter()
    while time.perf_counter() - start < seconds:
        zlib.decompress(zlib.compress(text + block[:1 << 17]))
        done += 1
    results["Uso do dia a dia"] = done / (time.perf_counter() - start)
    source = bytearray(block * 64)
    done, start = 0, time.perf_counter()
    while time.perf_counter() - start < seconds:
        bytes(source)
        done += 64
    results["Memória"] = done / (time.perf_counter() - start)
    with tempfile.TemporaryDirectory(prefix="nexus-") as folder:
        file = Path(folder) / "teste.bin"
        start = time.perf_counter()
        with file.open("wb", buffering=0) as handle:
            for _ in range(size):
                handle.write(block)
            os.fsync(handle.fileno())
        results["Disco (gravar)"] = size / (time.perf_counter() - start)
        start = time.perf_counter()
        with file.open("rb", buffering=0) as handle:
            while handle.read(1 << 20):
                pass
        results["Disco (ler)"] = size / (time.perf_counter() - start)
    return results


def history_path() -> Path:
    return Path.home() / ".nexus" / "benchmark.json"


def benchmark(report=lambda _: None, measure=measure, file: Path | None = None) -> list[dict]:
    file = file or history_path()
    report("medindo: feche os programas pesados")
    speeds = measure()
    points = {name: round(1000 * speeds[name] / REFERENCE[name]) for name in REFERENCE}
    total = round(sum(points.values()) / len(points))
    try:
        past = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        past = []
    previous = past[-1] if past else None
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps((past + [{"t": time.time(), "total": total, "points": points}])[-20:]), encoding="utf-8")

    def line(name: str, value: int, detail: str) -> dict:
        before = (previous or {}).get("total" if name == "Nota geral" else "points")
        before = before if isinstance(before, int) else (before or {}).get(name)
        change = f" Antes: {before}." if before else ""
        return row(name, detail + change, str(value), "info")

    return [line("Nota geral", total, "Média dos testes. Sirva para comparar este computador antes e depois de uma mudança.")] + [
        line(name, points[name], f"{round(speeds[name])} MB/s.") for name in REFERENCE]
