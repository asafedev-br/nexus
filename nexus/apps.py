"""Remoção consciente de aplicativos que vêm com o Windows.

Só entra na lista o que está no catálogo abaixo, com a explicação do que é. Nada
de Defender, Update, Firewall, drivers, .NET, Visual C++, WebView2 ou Store. A
remoção vale só para o usuário atual e o que sair pode voltar pela Microsoft Store.
"""

import json
import subprocess
import time
from pathlib import Path

# pacote: (nome, o que é, quando manter)
CATALOG = {
    "Microsoft.BingNews": ("Notícias", "Manchetes da Microsoft.", "Se você lê notícias por ele."),
    "Microsoft.BingWeather": ("Clima", "Previsão do tempo.", "Se consulta o tempo por ele."),
    "Microsoft.GetHelp": ("Obter Ajuda", "Atalho para o suporte da Microsoft.", "Se usa o suporte guiado."),
    "Microsoft.Getstarted": ("Dicas", "Apresentação do Windows.", "Se ainda está aprendendo o sistema."),
    "Microsoft.MicrosoftSolitaireCollection": ("Paciência", "Jogos de cartas com anúncios.", "Se você joga."),
    "Microsoft.WindowsFeedbackHub": ("Hub de Comentários", "Envia opiniões para a Microsoft.", "Se participa do Windows Insider."),
    "Microsoft.MicrosoftOfficeHub": ("Microsoft 365", "Vitrine da assinatura do Office. Não é o Word nem o Excel.", "Se abre seus documentos por ele."),
    "Clipchamp.Clipchamp": ("Clipchamp", "Editor de vídeo.", "Se edita vídeos nele."),
    "Microsoft.PowerAutomateDesktop": ("Power Automate", "Automação de tarefas.", "Se criou fluxos nele."),
    "Microsoft.WindowsMaps": ("Mapas", "Mapas do Windows.", "Se usa mapas offline."),
    "Microsoft.People": ("Pessoas", "Agenda de contatos antiga.", "Se guarda contatos nela."),
    "Microsoft.MixedReality.Portal": ("Realidade Misturada", "Só serve com óculos de realidade virtual.", "Se tem óculos compatível."),
    "Microsoft.Microsoft3DViewer": ("Visualizador 3D", "Abre modelos 3D.", "Se trabalha com modelos 3D."),
    "Microsoft.SkypeApp": ("Skype", "Serviço de chamadas encerrado pela Microsoft.", "Se quer ver conversas antigas."),
    "Microsoft.Copilot": ("Copilot", "Assistente de IA da Microsoft.", "Se você usa."),
    "Microsoft.ZuneVideo": ("Filmes e TV", "Player de vídeo da loja.", "Se é o seu player."),
    "7EE7776C.LinkedInforWindows": ("LinkedIn", "Atalho do site.", "Se usa pelo aplicativo."),
}


class AppError(Exception):
    pass


def powershell(command: str) -> str:
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
        capture_output=True, text=True, timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode != 0:
        raise AppError((result.stderr or "o Windows recusou o comando").strip().splitlines()[0])
    return result.stdout


def log_path() -> Path:
    return Path.home() / ".nexus" / "aplicativos.json"


def installed(run=powershell) -> list[dict]:
    """Os itens do catálogo que estão instalados. Fora do Windows, lista vazia."""
    try:
        found = set(run("Get-AppxPackage | ForEach-Object Name").split())
    except (OSError, subprocess.SubprocessError, AppError):
        return []
    return [
        {"id": package, "name": name, "about": about, "keep": keep}
        for package, (name, about, keep) in CATALOG.items()
        if package in found
    ]


def remove(package: str, run=powershell, log: Path | None = None) -> str:
    """Remove um aplicativo por vez. O nome só vale se estiver no catálogo."""
    if package not in CATALOG:
        raise AppError("esse aplicativo não está na lista segura")
    run(f"$ErrorActionPreference='Stop'; Get-AppxPackage -Name '{package}' | Remove-AppxPackage")
    log = log or log_path()
    log.parent.mkdir(parents=True, exist_ok=True)
    history = json.loads(log.read_text(encoding="utf-8")) if log.exists() else []
    history.append({"id": package, "name": CATALOG[package][0], "t": time.time()})
    log.write_text(json.dumps(history, ensure_ascii=False), encoding="utf-8")
    return CATALOG[package][0]
