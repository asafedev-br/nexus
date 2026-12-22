"""Reparo do Windows, pontos de restauração, backup para formatar e Central Desfazer."""

import time
from pathlib import Path

from . import diag, journal, startup, tweaks, winrun
from .pc import row
from .winrun import ToolError

# id: (nome, explicação, roteiro, precisa de administrador)
REPAIRS = {
    "verificar": ("Verificar arquivos do Windows", "Só confere, não muda nada (sfc /verifyonly).", "sfc /verifyonly", True),
    "sfc": ("Consertar arquivos do Windows", "Troca arquivos do sistema estragados (sfc /scannow).", "sfc /scannow", True),
    "dism": ("Consertar a imagem do Windows", "Usado quando o sfc não dá conta (DISM RestoreHealth). Demora.", "DISM /Online /Cleanup-Image /RestoreHealth", True),
    "disco": ("Procurar erros no disco do sistema", "Verificação online, sem reiniciar (chkdsk /scan).", "chkdsk $env:SystemDrive /scan", True),
    "hora": ("Acertar a data e a hora", "Sincroniza o relógio com o servidor do Windows.", "Start-Service w32time; w32tm /resync", True),
    "dns": ("Limpar o cache de DNS", "Ajuda quando um site não abre só neste computador.", "ipconfig /flushdns", False),
    "rede": ("Reiniciar as configurações de rede", "Winsock e IP voltam ao padrão. Precisa reiniciar o PC depois.", "netsh winsock reset; netsh int ip reset", True),
}


def repairs() -> list[dict]:
    return [row(name, about, "Administrador" if admin else "", "info", id=key) for key, (name, about, _, admin) in REPAIRS.items()]


def repair(ids: list[str], run=winrun.powershell, admin=winrun.elevated, report=lambda _: None) -> str:
    if any(i not in REPAIRS for i in ids):
        raise ToolError("reparo desconhecido")
    out = []
    for key in ids:
        name, _, script, needs_admin = REPAIRS[key]
        report(f"{name}: pode levar vários minutos")
        # As ferramentas do Windows não dão erro no PowerShell: o código de saída é que conta.
        text = (admin if needs_admin else run)(f"{script}; 'NEXUS-CODIGO=' + $LASTEXITCODE", 3600)
        # Essas ferramentas escrevem o progresso em UTF-16; tirar os nulos deixa legível.
        lines = [l.strip() for l in text.replace("\x00", "").splitlines() if l.strip()]
        code = next((l.split("=", 1)[1] for l in lines if l.startswith("NEXUS-CODIGO=")), "")
        detail = " ".join([l for l in lines if not l.startswith("NEXUS-CODIGO=")][-3:])
        ended = "concluído." if code in ("", "0") else f"terminou com erro ou aviso (código {code})."
        out.append(f"{name}: {ended} {detail}".strip())
    return "\n".join(out)


def restore_points(run=winrun.elevated) -> list[dict]:
    text = run("Get-ComputerRestorePoint | ForEach-Object { '{0}|{1}' -f $_.ConvertToDateTime($_.CreationTime).ToString('dd/MM/yyyy HH:mm'), $_.Description }")
    return [row(description, when) for when, _, description in (line.partition("|") for line in reversed(text.splitlines())) if description]


# O Windows aceita um ponto por dia: se já há um recente, ele vale.
POINT = ("Enable-ComputerRestore -Drive \"$env:SystemDrive\\\"; "
         "$recent = Get-ComputerRestorePoint | Where-Object { $_.ConvertToDateTime($_.CreationTime) -gt (Get-Date).AddDays(-1) }; "
         "if (-not $recent) { Checkpoint-Computer -Description 'NEXUS' -RestorePointType MODIFY_SETTINGS -WarningVariable w; if ($w) { throw $w[0] } }")


def create_point(run=winrun.elevated) -> str:
    run(POINT)
    return "Ponto de restauração garantido: há um das últimas 24 horas."


def backup_folder(base: Path | None = None) -> Path:
    return (base or Path.home() / "Documents") / f"NEXUS-backup-{time.strftime('%Y-%m-%d-%H%M')}"


def backup(ids: list[str], base: Path | None = None, run=winrun.elevated, report=lambda _: None) -> str:
    if not ids or any(i not in ("drivers", "wifi") for i in ids):
        raise ToolError("marque o que guardar")
    folder = backup_folder(base)
    folder.mkdir(parents=True, exist_ok=True)
    scripts = []
    if "drivers" in ids:
        (folder / "drivers").mkdir(exist_ok=True)
        scripts.append(f"pnputil /export-driver * {winrun.quote(folder / 'drivers')} | Out-Null")
    if "wifi" in ids:
        (folder / "wifi").mkdir(exist_ok=True)
        scripts.append(f"netsh wlan export profile key=clear folder={winrun.quote(folder / 'wifi')} | Out-Null")
    report("copiando")
    run("; ".join(scripts))
    # Confere os arquivos: os comandos do Windows podem falhar calados.
    saved = []
    if "drivers" in ids:
        count = len(list((folder / "drivers").rglob("*.inf")))
        if not count:
            raise ToolError(f"nenhum driver foi copiado para {folder}: NÃO formate contando com este backup")
        saved.append(f"{count} drivers")
    if "wifi" in ids:
        saved.append(f"{len(list((folder / 'wifi').glob('*.xml')))} redes Wi-Fi")
    warning = " Os arquivos de Wi-Fi têm as senhas em texto legível: guarde com cuidado." if "wifi" in ids else ""
    return f"Backup salvo em {folder}: {' e '.join(saved)}. Copie para um pendrive antes de formatar.{warning}"


def changes(log: Path | None = None) -> list[dict]:
    words = {"ajuste": "Ajuste do Windows", "inicializacao": "Inicialização", "dns": "Rede"}
    return [row(e["label"], f"{words.get(e['kind'], e['kind'])}, {time.strftime('%d/%m %H:%M', time.localtime(e['t']))}", id=e["id"])
            for e in reversed(journal.read(log)) if e["kind"] != "desinstalado"]


def undo(ids: list[str], log: Path | None = None, reg=None, set_startup=startup.set_enabled, set_dns=diag.restore_dns) -> str:
    wanted = set(ids)
    done, failed = set(), []
    # Do mais novo para o mais antigo, para o valor original ser o último a voltar.
    for entry in reversed(journal.read(log)):
        if entry["id"] not in wanted:
            continue
        try:
            if entry["kind"] == "ajuste":
                tweaks.restore(entry["data"]["before"], reg)
            elif entry["kind"] == "inicializacao":
                set_startup(entry["data"]["item"], entry["data"]["enabled"])
            elif entry["kind"] == "dns":
                set_dns(entry["data"]["before"])
        except (OSError, ValueError, ToolError):
            failed.append(entry["label"])  # continua no diário; os outros seguem
            continue
        done.add(entry["id"])
    journal.drop(done, log)
    if failed:
        raise ToolError(f"{len(done)} desfeita(s), mas não consegui voltar: {', '.join(failed)}")
    return f"{len(done)} mudança(s) desfeita(s)."
