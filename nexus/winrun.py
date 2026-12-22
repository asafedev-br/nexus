"""Rodar comandos do Windows: sem janela, sem shell e, quando precisa, como administrador."""

import base64
import locale
import os
import re
import subprocess
import tempfile
from pathlib import Path

HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class ToolError(Exception):
    """Mensagem pronta para mostrar à pessoa."""


def decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:  # ferramentas antigas respondem na página de código do console
        return raw.decode("cp850" if os.name == "nt" else locale.getpreferredencoding(False), "replace")


def run(args: list[str], timeout: float = 120, check: bool = True) -> str:
    try:
        done = subprocess.run(args, capture_output=True, timeout=timeout, creationflags=HIDDEN, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired as error:
        raise ToolError("o comando demorou demais e foi interrompido") from error
    except OSError as error:
        raise ToolError(f"{args[0]} não está disponível neste computador") from error
    out = decode(done.stdout)
    if check and done.returncode != 0:
        lines = (decode(done.stderr) or out).strip().splitlines()
        raise ToolError(lines[0] if lines else f"o Windows recusou o comando ({done.returncode})")
    return out


def quote(text: str) -> str:
    """Texto entre aspas simples do PowerShell, que também trata as aspas curvas como aspas."""
    return "'" + re.sub("(['\u2018\u2019\u201a\u201b])", r"\1\1", str(text)) + "'"


def powershell(script: str, timeout: float = 120) -> str:
    prefix = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ProgressPreference='SilentlyContinue'; "
    return run(["powershell", "-NoProfile", "-NonInteractive", "-Command", prefix + script], timeout)


def elevated(script: str, timeout: float = 3600, run_ps=powershell) -> str:
    """Roda o roteiro como administrador. O Windows pergunta antes, na janela dele."""
    with tempfile.TemporaryDirectory(prefix="nexus-") as folder:
        output = Path(folder) / "saida.txt"
        body = (f"$ErrorActionPreference='Stop'; try {{ & {{ {script} }} *>&1 | Out-File -Encoding utf8 {quote(output)} }} "
                f"catch {{ $_.Exception.Message | Out-File -Encoding utf8 {quote(output)}; exit 1 }}")
        encoded = base64.b64encode(body.encode("utf-16-le")).decode()
        launcher = ("try { $p = Start-Process powershell -Verb RunAs -WindowStyle Hidden -Wait -PassThru -ErrorAction Stop "
                    f"-ArgumentList '-NoProfile','-EncodedCommand','{encoded}' }} catch {{ exit 1 }}; "
                    "if ($null -eq $p) { exit 1 }; exit $p.ExitCode")
        try:
            run_ps(launcher, timeout)
        except ToolError as error:
            text = output.read_text(encoding="utf-8-sig", errors="replace").strip() if output.exists() else ""
            raise ToolError(text.splitlines()[-1] if text else "a permissão de administrador foi negada") from error
        return output.read_text(encoding="utf-8-sig", errors="replace").strip() if output.exists() else ""
