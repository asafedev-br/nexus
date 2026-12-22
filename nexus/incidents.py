"""Por que travou: lê os registros do Windows e explica em português. Só leitura."""

import json
import subprocess

from .apps import AppError, powershell

# (origem contém, id): (nível, o que aconteceu, o que fazer)
KNOWN = {
    ("disk", 153): ("atencao", "Um disco precisou repetir leituras", "Faça cópia do que é importante e confira o cabo do disco."),
    ("disk", 7): ("problema", "Um disco encontrou setor defeituoso", "Faça cópia dos arquivos agora e planeje trocar o disco."),
    ("disk", 51): ("atencao", "Erro ao gravar ou ler em um disco", "Se repetir, confira o cabo e a saúde do disco."),
    ("disk", 157): ("atencao", "Um disco sumiu de repente", "Confira cabo e energia do disco, ou o cabo USB."),
    ("storahci", 129): ("problema", "A conexão com um disco foi reiniciada", "Troque o cabo ou a porta SATA. Isso costuma congelar o PC por segundos."),
    ("stornvme", 129): ("problema", "O SSD principal parou de responder e foi reiniciado", "Atualize o firmware do SSD e o BIOS."),
    ("Kernel-Power", 41): ("problema", "O PC desligou sem encerrar o Windows", "Confira tomada e cabo de força. Se repetir, veja a temperatura e teste a fonte."),
    ("WHEA", 18): ("problema", "O hardware relatou um erro grave", "Retire overclock e atualize o BIOS."),
    ("Display", 4101): ("atencao", "A placa de vídeo parou e voltou", "Atualize o driver da placa de vídeo."),
    ("Resource-Exhaustion", 2004): ("atencao", "O Windows ficou sem memória", "Feche o programa que mais consome ou aumente a memória."),
    ("Application Hang", 1002): ("atencao", "Um programa parou de responder", "Atualize ou reinstale o programa."),
    ("Application Error", 1000): ("atencao", "Um programa fechou com erro", "Atualize ou reinstale o programa."),
}

QUERY = (
    "$t=(Get-Date).AddDays(-{days});"
    "@(Get-WinEvent -FilterHashtable @{{LogName='System','Application';StartTime=$t;"
    "Id=7,18,41,51,129,153,157,1000,1002,2004,4101}} -MaxEvents 400 -ErrorAction SilentlyContinue |"
    "ForEach-Object {{@{{p=$_.ProviderName;i=$_.Id;t=[int64]($_.TimeCreated.ToUniversalTime()-[datetime]'1970-01-01').TotalSeconds;"
    "a=[string]$_.Properties[0].Value}}}}) | ConvertTo-Json -Compress"
)


def classify(events: list[dict]) -> list[dict]:
    """Junta os eventos conhecidos por tipo; ignora o resto. Graves primeiro."""
    found: dict[tuple, dict] = {}
    for event in events:
        for (source, number), (level, title, advice) in KNOWN.items():
            if number != event.get("i") or source.lower() not in str(event.get("p", "")).lower():
                continue
            # Nos erros de programa o primeiro campo é o nome dele.
            program = str(event.get("a", "")) if number in (1000, 1002) else ""
            item = found.setdefault(
                (source, number, program),
                {"level": level, "title": f"{title}: {program}" if program else title, "advice": advice, "count": 0, "last": 0},
            )
            item["count"] += 1
            item["last"] = max(item["last"], event.get("t", 0))
            break
    return sorted(found.values(), key=lambda i: (i["level"] != "problema", -i["last"]))


def investigate(days: int = 7, run=powershell) -> dict:
    try:
        text = run(QUERY.format(days=int(days))).strip()
        events = json.loads(text) if text else []
    except (OSError, ValueError, subprocess.SubprocessError, AppError):
        return {"available": False, "days": days, "items": []}
    return {"available": True, "days": days, "items": classify(events if isinstance(events, list) else [events])}
