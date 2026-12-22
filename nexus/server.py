"""Painel local: coleta em segundo plano e envia cada leitura por WebSocket."""

import asyncio
import contextlib
import logging
from pathlib import Path

from fastapi import Body, Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import apps, care, cleanup, health, incidents, network, organize, storage, system
from .engine import Engine
from .store import Store

WEB = Path(__file__).resolve().parent.parent / "web"
LOCAL = ("127.0.0.1", "localhost")


def from_panel(request: Request):
    """Só o próprio painel pode mexer em arquivos.

    Outro site aberto no navegador não consegue mandar este cabeçalho sem
    permissão, que o servidor não dá, e a origem também é conferida.
    """
    origin = request.headers.get("origin")
    if request.headers.get("x-nexus") != "painel" or (origin and origin.split("//")[-1].split(":")[0] not in LOCAL):
        raise HTTPException(403, "pedido recusado")


def create_app(collector, store: Store, interval: float = 2.0, web: Path = WEB) -> FastAPI:
    engine = Engine()
    clients: set[asyncio.Queue] = set()
    history: list[dict] = []

    async def step():
        sample = await asyncio.to_thread(collector.sample)
        before = list(engine.open.values())
        frame = engine.push(sample)
        # Grava os abertos e os que acabaram de fechar.
        store.save(sample, before + [e for e in engine.open.values() if e not in before])
        history.append(frame)
        del history[:-360]
        for queue in clients:
            queue.put_nowait(frame)

    async def loop():
        while True:
            try:
                await step()
            except Exception:  # um erro de leitura ou de disco não pode parar o monitor
                logging.getLogger("nexus").exception("falha ao coletar; tentando de novo")
            await asyncio.sleep(interval)

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        task = asyncio.create_task(loop())
        yield
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    app = FastAPI(title="NEXUS", lifespan=lifespan)
    # Os nomes de processos são privados: só atende pelo endereço local.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(LOCAL))

    @app.get("/api/history")
    def get_history():
        return {"frames": history, "events": store.events()}

    @app.get("/api/health")
    def get_health():
        return health.summarize(store.hours(), store.events(limit=1000))

    @app.websocket("/api/live")
    async def live(socket: WebSocket):
        origin = socket.headers.get("origin")
        if origin and origin.split("//")[-1].split(":")[0] not in LOCAL:
            await socket.close(code=1008)
            return
        await socket.accept()
        queue: asyncio.Queue = asyncio.Queue()
        clients.add(queue)
        try:
            while True:
                await socket.send_json(await queue.get())
        except WebSocketDisconnect:
            pass
        finally:
            clients.discard(queue)

    guarded = [Depends(from_panel)]

    @app.get("/api/info")
    def get_info():
        return system.info()  # leve: não varre pastas

    @app.get("/api/incidents")
    def get_incidents():
        return incidents.investigate()

    @app.get("/api/network")
    def get_network():
        return network.snapshot()

    @app.get("/api/storage", dependencies=guarded)
    def get_storage(root: str = ""):
        # Só a pasta do usuário ou a raiz de um disco: nunca um caminho qualquer.
        allowed = {"": Path.home()} | {d["name"]: Path(d["name"]) for d in system.disks()}
        if root not in allowed:
            raise HTTPException(400, "pasta fora da lista")
        return storage.xray(allowed[root])

    @app.get("/api/care")
    def get_care():
        return care.report()

    @app.post("/api/cleanup", dependencies=guarded)
    def do_cleanup(ids: list[str] = Body(embed=True)):
        return cleanup.clean(ids)

    @app.post("/api/organize", dependencies=guarded)
    def do_organize():
        return {"moved": organize.apply()}

    @app.post("/api/organize/undo", dependencies=guarded)
    def do_undo():
        return {"restored": organize.undo()}

    @app.get("/api/apps")
    def get_apps():
        return apps.installed()

    @app.post("/api/apps/remove", dependencies=guarded)
    def do_remove(id: str = Body(embed=True)):
        try:
            return {"removed": apps.remove(id)}
        except apps.AppError as error:
            raise HTTPException(400, str(error)) from error

    app.mount("/", StaticFiles(directory=web, html=True), name="web")
    return app
