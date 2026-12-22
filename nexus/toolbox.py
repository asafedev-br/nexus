"""O catálogo de ferramentas que o painel mostra e o executor de tarefas demoradas.

Cada ferramenta tem o mesmo formato: uma lista de linhas e algumas ações sobre
as linhas marcadas. Assim uma tela só desenha todas.
"""

import logging
import os
import threading
from pathlib import Path

from . import diag, duplicates, extras, journal, pc, programs, recovery, tweaks
from .pc import row
from .winrun import ToolError

# (id, nome, precisa marcar linhas, pede confirmação)
def action(key: str, label: str, select: bool = False, confirm: bool = False) -> dict:
    return {"id": key, "label": label, "select": select, "confirm": confirm}


class Box:
    def __init__(self) -> None:
        self.found: dict = {}  # o que a última busca achou, para a ação conferir
        self.states: dict[str, dict] = {}
        self.threads: dict[str, threading.Thread] = {}
        self.lock = threading.Lock()

    # --- listas ---
    def rows(self, tool: str, term: str, report) -> list[dict]:
        if tool == "ajustes":
            rows = []
            for key, (group, name, about, _) in sorted(tweaks.TWEAKS.items(), key=lambda t: t[1][0]):
                on = tweaks.applied(key)
                rows.append(row(name, f"{group}. {about}", "Já está assim" if on else group, "ok" if on else "", id=key,
                                profiles=[p for p, keys in tweaks.PROFILES.items() if key in keys]))
            return rows
        if tool == "corrigir":
            return extras.problems(report)
        if tool == "restaurar":
            found = self.found[tool] = extras.backups()
            return extras.backup_rows(found)
        if tool == "sobras":
            found = self.found[tool] = extras.leftovers(extras.removed_programs(), programs.installed())
            return found
        if tool == "boot":
            report("aguardando a permissão de administrador")
            return extras.boot_times()
        if tool == "novos":
            report("procurando no Windows Update")
            return extras.new_drivers()
        if tool == "desligar":
            return extras.delays()
        if tool == "removidos":
            return extras.removed_apps()
        if tool == "duplicados":
            report("comparando arquivos")
            groups = self.found[tool] = duplicates.find()
            return [row(p.name, str(p.parent), f"grupo {n}", "", id=str(p), size=p.stat().st_size)
                    for n, group in enumerate(groups[:100], 1) for p in group]
        if tool == "instalar":
            if term:
                report("procurando no winget")
                return [row(p["name"], f"{p['id']}, versão {p['version']}", id=p["id"]) for p in programs.search(term)]
            return [row(name, package, kit, "", id=package) for kit, items in programs.KITS.items() for package, name in items]
        if tool == "atualizar":
            report("perguntando ao winget")
            return [row(p["name"], f"{p['version']} para {p['available']}", id=p["id"]) for p in programs.upgrades()]
        if tool == "desinstalar":
            found = self.found[tool] = programs.installed()
            return [row(p["name"], p["publisher"], id=p["id"], size=p["size"]) for p in found]
        if tool == "internet":
            return diag.internet(report)
        if tool == "dns":
            report("testando os servidores")
            return diag.dns_options()
        if tool == "benchmark":
            return diag.benchmark(report)
        if tool == "reparar":
            return recovery.repairs()
        if tool == "pontos":
            report("aguardando a permissão de administrador")
            return recovery.restore_points()
        if tool == "desfazer":
            return recovery.changes()
        if tool == "backup":
            return [row("Drivers instalados", "Para devolver depois de formatar.", id="drivers"),
                    row("Redes Wi-Fi salvas", "Inclui as senhas, em texto legível.", id="wifi")]
        simple = {"ficha": pc.summary, "saude": pc.disk_health, "otimizar": pc.volumes, "drivers": pc.drivers, "bateria": pc.battery, "win11": pc.windows11}
        return simple[tool]()

    # --- ações ---
    def act(self, tool: str, key: str, ids: list[str], report) -> str:
        if (tool, key) == ("ajustes", "aplicar"):
            for tweak in self.known(ids, tweaks.TWEAKS):
                tweaks.apply(tweak)
            return f"{len(ids)} ajuste(s) aplicados. Alguns aparecem depois de sair e entrar na conta."
        if (tool, key) == ("ajustes", "voltar"):
            entries = [e for e in journal.read() if e["kind"] == "ajuste"]
            labels = {tweaks.TWEAKS[i][1] for i in self.known(ids, tweaks.TWEAKS)}
            chosen = [e["id"] for e in entries if e["label"] in labels]
            if not chosen:
                raise ToolError("o NEXUS não aplicou esses ajustes, então não há o que voltar")
            return recovery.undo(chosen)
        if (tool, key) == ("duplicados", "lixeira"):
            return f"{duplicates.remove(ids, self.found.get('duplicados', []))} arquivo(s) na Lixeira."
        if (tool, key) == ("instalar", "instalar"):
            return programs.each(ids, "install", report=report)
        if (tool, key) == ("atualizar", "atualizar"):
            return programs.each(ids, "upgrade", report=report)
        if (tool, key) == ("desinstalar", "desinstalar"):
            found = self.found.get("desinstalar", [])
            message = programs.uninstall(ids, found, report=report)
            still = {p["id"] for p in programs.installed()}
            for program in found:
                if program["id"] in ids and program["id"] not in still:
                    journal.add("desinstalado", program["name"], {"name": program["name"]})
            return message
        if (tool, key) == ("otimizar", "otimizar"):
            return pc.optimize(ids)
        if (tool, key) == ("drivers", "update"):
            os.startfile("ms-settings:windowsupdate")  # pragma: no cover
            return "Abri o Windows Update."  # pragma: no cover
        if (tool, key) == ("dns", "trocar"):
            if len(ids) != 1:
                raise ToolError("marque um só servidor")
            return diag.set_dns(ids[0])
        if (tool, key) == ("dns", "automatico"):
            return diag.reset_dns()
        if (tool, key) == ("reparar", "executar"):
            return recovery.repair(ids, report=report)
        if (tool, key) == ("pontos", "criar"):
            return recovery.create_point()
        if (tool, key) == ("desfazer", "desfazer"):
            return recovery.undo(ids)
        if (tool, key) == ("backup", "salvar"):
            return recovery.backup(ids, report=report)
        if (tool, key) == ("corrigir", "corrigir"):
            return extras.fix(ids, report=report)
        if (tool, key) == ("novos", "instalar"):
            return extras.install_drivers(ids, report=report)
        if (tool, key) == ("drivers", "video"):
            return extras.video_site()
        if (tool, key) == ("restaurar", "restaurar"):
            return extras.restore_backup(ids, self.found.get("restaurar", []), report=report)
        if (tool, key) == ("sobras", "lixeira"):
            known = {r["id"] for r in self.found.get("sobras", [])}
            for folder in self.known(ids, known):
                duplicates.recycle(Path(folder))
            return f"{len(ids)} pasta(s) na Lixeira."
        if (tool, key) == ("desligar", "agendar"):
            return extras.shutdown_later(ids)
        if (tool, key) == ("desligar", "cancelar"):
            return extras.cancel_shutdown()
        if (tool, key) == ("removidos", "loja"):
            return extras.open_store(ids)
        if (tool, key) == ("pontos", "assistente"):
            os.startfile("rstrui.exe")  # pragma: no cover
            return "Abri a Restauração do Sistema do Windows."  # pragma: no cover
        raise ToolError("ação desconhecida")

    @staticmethod
    def known(ids: list[str], catalog) -> list[str]:
        if any(i not in catalog for i in ids):
            raise ToolError("item desconhecido")
        return ids

    # --- execução ---
    def state(self, tool: str) -> dict:
        return self.states.get(tool) or {"running": False}

    def start(self, tool: str, key: str = "", ids: list[str] | None = None, term: str = "") -> dict:
        """Sem `key`, busca a lista; com `key`, faz a ação. Uma tarefa por ferramenta."""
        if tool not in ACTIONS:
            raise ToolError("ferramenta desconhecida")
        with self.lock:
            if self.state(tool)["running"]:
                raise ToolError("espere a tarefa em andamento terminar")
            before = self.states.get(tool) or {}
            state = {"running": True, "step": "", "rows": before.get("rows"), "message": "", "error": ""}
            self.states[tool] = state
        report = lambda step: state.update(step=step)

        def work():
            try:
                if key:
                    state["message"] = self.act(tool, key, ids or [], report)
                else:
                    state["rows"] = self.rows(tool, term, report)
            except ToolError as error:
                state["error"] = str(error)
            except Exception as error:  # a tarefa nunca some sem resposta
                logging.getLogger("nexus").exception("falha na ferramenta %s", tool)
                state["error"] = f"não deu certo ({type(error).__name__})"
            finally:
                state["running"] = False

        self.threads[tool] = threading.Thread(target=work, daemon=True)
        self.threads[tool].start()
        return state


ACTIONS: dict[str, list[dict]] = {
    "ajustes": [action("aplicar", "Aplicar marcados", True, True), action("voltar", "Voltar como era", True)],
    "duplicados": [action("lixeira", "Mandar para a Lixeira", True, True)],
    "instalar": [action("instalar", "Instalar marcados", True, True)],
    "atualizar": [action("atualizar", "Atualizar marcados", True, True)],
    "desinstalar": [action("desinstalar", "Desinstalar marcados", True, True)],
    "ficha": [],
    "saude": [],
    "otimizar": [action("otimizar", "Otimizar marcados", True, True)],
    "drivers": [action("video", "Driver de vídeo no site oficial"), action("update", "Abrir o Windows Update")],
    "corrigir": [action("corrigir", "Corrigir marcados", True, True)],
    "restaurar": [action("restaurar", "Devolver o backup marcado", True, True)],
    "sobras": [action("lixeira", "Mandar para a Lixeira", True, True)],
    "boot": [],
    "novos": [action("instalar", "Instalar marcados", True, True)],
    "desligar": [action("agendar", "Agendar o marcado", True, True), action("cancelar", "Cancelar o agendamento")],
    "removidos": [action("loja", "Procurar na Microsoft Store", True)],
    "bateria": [],
    "win11": [],
    "internet": [],
    "dns": [action("trocar", "Usar o DNS marcado", True, True), action("automatico", "Voltar ao automático", False, True)],
    "benchmark": [],
    "reparar": [action("executar", "Executar marcados", True, True)],
    "pontos": [action("criar", "Criar ponto agora"), action("assistente", "Voltar para um ponto")],
    "desfazer": [action("desfazer", "Desfazer marcados", True, True)],
    "backup": [action("salvar", "Salvar backup", True)],
}
