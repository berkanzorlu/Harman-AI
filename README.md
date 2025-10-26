# Harman AI Supreme Scaffold

## Overview
Harman AI Supreme is a modular desktop automation assistant combining vision, speech, automation, memory, and learning subsystems. This repository provides a production-oriented scaffold with starter implementations for each module described in the system architecture.

## Repository Structure
- `core/` — Orchestration, planning, LLM integration, and reusable routines.
- `vision/` — Screen capture, OCR, UI detection, and translation helpers.
- `automation/` — Input control, macro recording, and application adapters.
- `speech/` — Speech-to-text, text-to-speech, and audio routing utilities.
- `video/` — Screen capture, transcription alignment, scene analysis, and QA.
- `memory/` — Vector storage, SQLite metadata, and retrieval-augmented interface.
- `learning/` — Experience logging, research agent, sandbox training, policy updates.
- `security/` — Permission policies, authentication gate, sandbox runner, audit logging.
- `system_agent/` — C++ Windows service communicating via gRPC schemas in `schemas/`.
- `ui/` — WPF C# components for desktop interface and permission dialogs.
- `updater/` — Version checking, module downloads, and license management.
- `tests/` — Basic smoke tests ensuring modules import successfully.

## Quick Start
1. Ensure Python 3.10+ is installed.
2. Run the helper script which creates a `.venv`, installs dependencies (when `requirements.txt` is populated), and executes smoke tests:
   ```bash
   ./scripts/setup_and_run.sh
   ```
   > Windows users can execute the script from Git Bash or WSL. Native PowerShell support will be added in a future update.

## Building Executables
- **Python Core**: Package using PyInstaller or Nuitka targeting `harman_core.exe`.
- **C# UI**: Build WPF projects with .NET 8 in Visual Studio.
- **C++ Service**: Compile `system_agent/AgentService.cpp` with MSVC and integrate gRPC bindings generated from `schemas/agent_service.proto`.
- **Installer**: Bundle components with Inno Setup to produce `HarmanAI_Setup.exe`. Include auto-updater leveraging the `updater/` package.

## Development Notes
- Follow PEP8 for Python, C++17 for C++, and .NET 8 guidelines for C#.
- Add docstrings and detailed comments when expanding modules.
- Replace stub logic with real integrations for OCR, speech models, automation hooks, and security controls.

## Future Enhancements
- Implement RAG workflows, reinforcement learning for planning, and advanced video intelligence.
- Expand automated tests, CI workflows, and telemetry instrumentation.

## License
This project is provided under the terms of the included `LICENSE` file.
