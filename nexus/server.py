"""Painel local: coleta em segundo plano e envia cada leitura por WebSocket."""

import asyncio
import contextlib
import logging
import os
from pathlib import Path

from fastapi import Body, Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import apps, care, cleanup, fakedrive, health, incidents, journal, network, organize, startup, storage, system, toolbox, update_center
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
        drive_test.cancel.set()  # fechando: para o teste e deixa ele apagar os arquivos
        if drive_test.thread:
            await asyncio.to_thread(drive_test.thread.join, 4)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    app = FastAPI(title="NEXUS", lifespan=lifespan)
    # Os nomes de processos são privados: só atende pelo endereço local.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(LOCAL))

    @app.middleware("http")
    async def revalidate(request, call_next):
        # Depois de atualizar, a janela não pode mostrar a tela antiga guardada em cache.
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-cache"
        return response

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

    box = toolbox.Box()

    @app.get("/api/tools/{tool}", dependencies=guarded)
    def get_tool(tool: str):
        if tool not in toolbox.ACTIONS:
            raise HTTPException(404, "ferramenta desconhecida")
        return {"actions": toolbox.ACTIONS[tool], **box.state(tool)}

    @app.post("/api/tools/{tool}", dependencies=guarded)
    def run_tool(tool: str, action: str = Body(""), ids: list[str] = Body([]), term: str = Body("")):
        try:
            box.start(tool, action, ids, term)
        except toolbox.ToolError as error:
            raise HTTPException(400, str(error)) from error
        return {"actions": toolbox.ACTIONS[tool], **box.state(tool)}

    @app.get("/api/update")
    def get_update():
        return {**update_center.CENTER.state(), "news": update_center.news()}

    @app.post("/api/update", dependencies=guarded)
    def do_update():
        if drive_test.state.get("running") or any(state.get("running") for state in box.states.values()):
            raise HTTPException(400, "espere a tarefa em andamento terminar")
        try:
            update_center.CENTER.apply_now()
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        return update_center.CENTER.state()

    @app.post("/api/update/check", dependencies=guarded)
    def check_update():
        try:
            update_center.CENTER.check()
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        return update_center.CENTER.state()

    @app.post("/api/news/seen", dependencies=guarded)
    def seen_news():
        update_center.dismiss()
        return {}

    drive_test = fakedrive.Job()

    def testable() -> dict[str, Path]:
        """Discos onde o teste pode gravar: todos menos o do Windows."""
        windows = os.environ.get("SystemDrive", Path.home().drive) + os.sep
        return {d["name"]: Path(d["name"]) for d in system.disks() if d["name"] != windows}

    @app.post("/api/startup", dependencies=guarded)
    def do_startup(id: str = Body(), enabled: bool = Body()):
        try:
            before = next((e for e in startup.entries() if e["id"] == id), None)
            startup.set_enabled(id, enabled)
        except (ValueError, OSError) as error:
            raise HTTPException(400, str(error)) from error
        if before and before["enabled"] != enabled:
            word = "ligado" if enabled else "desligado"
            journal.add("inicializacao", f"{before['name']} {word}", {"item": id, "enabled": before["enabled"]})
        return {"enabled": enabled}

    @app.get("/api/drive")
    def get_drive():
        return {"drives": list(testable()), **drive_test.state}

    @app.post("/api/drive/test", dependencies=guarded)
    def do_drive_test(drive: str = Body(embed=True)):
        if drive not in testable():
            raise HTTPException(400, "disco fora da lista")
        try:
            drive_test.start(testable()[drive])
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        return drive_test.state

    @app.post("/api/drive/cancel", dependencies=guarded)
    def do_drive_cancel():
        drive_test.cancel.set()
        return drive_test.state

    app.mount("/", StaticFiles(directory=web, html=True), name="web")
    return app
