"""Histórico em SQLite."""

import sqlite3
from pathlib import Path

from .model import Event, Sample

KEEP = 7 * 24 * 3600  # uma semana


class Store:
    def __init__(self, path: str | Path = ":memory:", readonly: bool = False):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript(
            "CREATE TABLE IF NOT EXISTS samples(t REAL PRIMARY KEY, cpu REAL, memoria REAL, disco REAL);"
            "CREATE TABLE IF NOT EXISTS events(metric TEXT, kind TEXT, start REAL, end REAL, title TEXT,"
            " explanation TEXT, action TEXT, PRIMARY KEY(metric, kind, start));"
            # Em tabela separada: bancos de versões anteriores continuam valendo, nos dois sentidos.
            "CREATE TABLE IF NOT EXISTS temperatures(t REAL PRIMARY KEY, temperatura REAL);"
        )
        # Episódios que ficaram abertos numa execução anterior terminam na última leitura dela.
        if readonly:
            return
        with self.db:
            self.db.execute("UPDATE events SET end = MAX(start, COALESCE((SELECT MAX(t) FROM samples), start)) WHERE end IS NULL")

    def save(self, sample: Sample, events: list[Event]) -> None:
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO samples VALUES(?,?,?,?)", (sample.t, sample.cpu, sample.memoria, sample.disco))
            if sample.temperatura is not None:
                self.db.execute("INSERT OR REPLACE INTO temperatures VALUES(?,?)", (sample.t, sample.temperatura))
            self.db.executemany(
                "INSERT OR REPLACE INTO events VALUES(?,?,?,?,?,?,?)",
                [(e.metric, e.kind, e.start, e.end, e.title, e.explanation, e.action) for e in events],
            )
            for table in ("samples", "temperatures"):
                self.db.execute(f"DELETE FROM {table} WHERE t < ?", (sample.t - KEEP,))

    def samples(self, since: float = 0) -> list[dict]:
        cursor = self.db.execute("SELECT t, cpu, memoria, disco FROM samples WHERE t >= ? ORDER BY t", (since,))
        return [dict(zip(("t", "cpu", "memoria", "disco"), row)) for row in cursor]

    def hours(self) -> list[dict]:
        """As leituras somadas por hora: o banco faz a conta, sem trazer linha a linha."""
        cursor = self.db.execute(
            "SELECT MIN(s.t) AS t, COUNT(*) AS count,"
            " AVG(cpu) AS cpu, MAX(cpu) AS cpu_max, AVG(memoria) AS memoria, MAX(memoria) AS memoria_max,"
            " AVG(disco) AS disco, MAX(disco) AS disco_max,"
            " AVG(temperatura) AS temperatura, MAX(temperatura) AS temperatura_max"
            " FROM samples s LEFT JOIN temperatures x ON x.t = s.t"
            " GROUP BY CAST(s.t / 3600 AS INTEGER) ORDER BY t"
        )
        names = [c[0] for c in cursor.description]
        return [dict(zip(names, row)) for row in cursor]

    def events(self, limit: int = 100) -> list[dict]:
        cursor = self.db.execute("SELECT * FROM events ORDER BY start DESC LIMIT ?", (limit,))
        names = [c[0] for c in cursor.description]
        return [dict(zip(names, row)) for row in cursor]
