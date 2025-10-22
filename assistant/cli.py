"""Command line interface for the Harman AI assistant."""

from __future__ import annotations

import argparse

from assistant.core.assistant import JarvisAssistant, UnknownCommandError
from assistant.licensing import ensure_license


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Jarvis benzeri masaüstü asistanı prototipi")
    parser.add_argument("command", nargs="*", help="Çalıştırılacak komut")
    parser.add_argument("--interactive", action="store_true", help="Etkileşimli terminal modunu başlat")
    return parser


def run_cli(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    ensure_license()
    assistant = JarvisAssistant()

    if args.interactive:
        print("Harman AI etkileşimli modu. 'exit' yazarak çıkabilirsiniz.")
        while True:
            try:
                raw = input(">> ")
            except (EOFError, KeyboardInterrupt):
                print()  # newline
                break
            if raw.strip().lower() in {"exit", "quit"}:
                break
            if not raw.strip():
                continue
            try:
                response = assistant.handle_text(raw)
            except UnknownCommandError as exc:
                print(f"Hata: {exc}")
                continue
            print(response.text)
        return 0

    if not args.command:
        parser.print_help()
        return 0

    try:
        response = assistant.handle_text(" ".join(args.command))
    except UnknownCommandError as exc:
        parser.error(str(exc))
        return 1
    else:
        print(response.text)
        return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(run_cli())

