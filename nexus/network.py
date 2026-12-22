"""Rede agora: velocidade e quais programas estão conectados. Só leitura."""

import time

import psutil


def snapshot(wait: float = 1.0) -> dict:
    before = psutil.net_io_counters()
    time.sleep(wait)
    after = psutil.net_io_counters()
    seconds = wait or 1.0
    count: dict[str, int] = {}
    try:
        for connection in psutil.net_connections(kind="inet"):
            if connection.status != psutil.CONN_ESTABLISHED or not connection.pid:
                continue
            # Conversa dentro do próprio computador não é uso de rede.
            if connection.raddr and connection.raddr.ip in ("127.0.0.1", "::1"):
                continue
            try:
                name = psutil.Process(connection.pid).name()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
            count[name] = count.get(name, 0) + 1
    except psutil.AccessDenied:
        pass
    return {
        "down": max(0, after.bytes_recv - before.bytes_recv) / seconds,
        "up": max(0, after.bytes_sent - before.bytes_sent) / seconds,
        "programs": [{"name": n, "connections": c} for n, c in sorted(count.items(), key=lambda i: -i[1])[:10]],
    }
