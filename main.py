"""
Author: Harman AI Codex Team
Purpose: Entry point for packaged Harman AI Supreme demo application.
TODOs:
    - Route command-line arguments into production orchestrator configuration.
    - Integrate logging configuration flags and diagnostics switches.
"""
from __future__ import annotations

import argparse
import logging

from core.orchestrator import bootstrap_demo_orchestrator, run_cli, run_gui


def main() -> None:
    parser = argparse.ArgumentParser(description="Harman AI Supreme Başlatıcısı")
    parser.add_argument("--cli", action="store_true", help="GUI yerine komut satırı modunu başlat")
    parser.add_argument("--mute-voice", action="store_true", help="Sesli yanıtları devre dışı bırak")
    parser.add_argument("--log-level", default="INFO", help="Log seviyesini ayarla (DEBUG, INFO, WARNING, ERROR)")
    args = parser.parse_args()

    logging.basicConfig(level=getattr(logging, args.log_level.upper(), logging.INFO))

    if args.cli:
        orchestrator = bootstrap_demo_orchestrator()
        run_cli(orchestrator)
        return

    run_gui(enable_voice=not args.mute_voice)


if __name__ == "__main__":
    main()
