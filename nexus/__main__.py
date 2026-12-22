import argparse
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(prog="nexus", description="Monitor com detecção de anomalias")
    commands = parser.add_subparsers(dest="command")
    serve = commands.add_parser("painel", help="abre o painel em 127.0.0.1 (padrão)")
    serve.add_argument("--porta", type=int, default=8765)
    serve.add_argument("--banco", default="nexus.db")
    commands.add_parser("terminal", help="mostra os avisos no terminal")
    summary = commands.add_parser("relatorio", help="resume o histórico gravado")
    summary.add_argument("--horas", type=float, default=24)
    summary.add_argument("--banco", default="nexus.db")
    commands.add_parser("checar", help="diagnóstico geral do computador (não altera nada)")
    demo = commands.add_parser("demo", help="gera os dados da demonstração")
    demo.add_argument("--saida", type=Path, default=Path("web/demo.json"))
    args = parser.parse_args()

    if args.command == "demo":
        from .demo import write

        write(args.saida)
        print(f"Demonstração gravada em {args.saida}")
        return

    if args.command == "checar":
        from . import care

        result = care.report()
        info = result["info"]
        print(f"{info['os']} | {info['cpu']} | {info['memory_gb']} GB")
        for item in result["checks"]:
            mark = {"problema": "[!]", "atencao": "[?]", "ok": "[ok]"}[item["level"]]
            print(f"{mark} {item['title']}. {item['detail']}")
        return

    if args.command == "relatorio":
        if not Path(args.banco).exists():
            parser.error(f"não achei {args.banco}; rode o painel primeiro")
        from .report import report
        from .store import Store

        print(report(Store(args.banco, readonly=True), time.time() - args.horas * 3600))
        return

    from .collector import Collector

    if args.command == "terminal":
        from .engine import Engine

        engine, collector, seen = Engine(), Collector(), 0
        print("Observando. Ctrl+C para sair.")
        try:
            while True:
                time.sleep(2)
                engine.push(collector.sample())
                for e in engine.events[seen:]:
                    print(f"\n{e.title}\n  {e.explanation}\n  {e.action}")
                seen = len(engine.events)
        except KeyboardInterrupt:
            return

    import uvicorn

    from .server import create_app
    from .store import Store

    port = getattr(args, "porta", 8765)
    print(f"Painel em http://127.0.0.1:{port}")
    uvicorn.run(create_app(Collector(), Store(getattr(args, "banco", "nexus.db"))), host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
