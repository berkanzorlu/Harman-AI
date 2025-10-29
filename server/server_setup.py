"""Interactive installer for the Harman Cloud API stack.

This script provisions a fresh development environment by performing the
following steps:

1. Ensures execution inside a virtual environment (and offers to create one).
2. Installs required Python dependencies with progress feedback.
3. Collects MySQL connection information and validates connectivity.
4. Generates a populated `.env` file with secure defaults.
5. Runs database migrations (falling back to metadata creation).
6. Launches the FastAPI application with Uvicorn.

The implementation targets Windows/PowerShell usage but remains compatible
with other platforms. All major actions are logged to ``setup.log``.
"""

from __future__ import annotations

import getpass
import importlib
import logging
import os
import subprocess
import sys
import textwrap
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from colorama import Fore, Style, init as colorama_init
from rich.console import Console
from rich.panel import Panel
from tqdm import tqdm

from scripts.install_database import ensure_default_admin_by_url


# ---------------------------------------------------------------------------
# Global configuration
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR  # script is located under ``server/``
LOG_FILE = BASE_DIR / "setup.log"

# Ensure the server package can be imported regardless of the caller's CWD.
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

console = Console()
colorama_init()  # enable ANSI colouring on Windows terminals


# Configure logging early so every operation is persisted.
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)


# ---------------------------------------------------------------------------
# Helper utilities
# ---------------------------------------------------------------------------


def log_and_print(message: str, colour: str = "", *, panel: bool = False) -> None:
    """Log a message and mirror it to stdout with optional colour/panel."""

    logging.info(message)
    text = f"{colour}{message}{Style.RESET_ALL}" if colour else message
    if panel:
        console.print(Panel(text))
    else:
        console.print(text)


def run_subprocess(command: List[str], *, check: bool = True, **kwargs) -> subprocess.CompletedProcess:
    """Execute a command while logging the invocation."""

    logging.info("Running command: %s", " ".join(command))
    kwargs.setdefault("cwd", str(ROOT_DIR))
    return subprocess.run(command, check=check, **kwargs)


def ensure_virtualenv() -> None:
    """Ensure the script is executing inside the project virtual environment."""

    in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    venv_dir = ROOT_DIR / ".venv"

    if in_venv and Path(sys.prefix).resolve() == venv_dir.resolve():
        log_and_print("🧩 Virtual environment detected ✅ (.venv)", Fore.GREEN)
        return

    if in_venv:
        log_and_print(
            "⚠️ Different virtual environment detected. Continuing with current interpreter...",
            Fore.YELLOW,
        )
        return

    log_and_print("🧩 No virtual environment detected.", Fore.YELLOW)
    choice = input("Create .venv automatically? [Y/n]: ").strip().lower() or "y"
    if choice != "y":
        log_and_print(
            "❌ Setup aborted. Please activate your virtual environment and rerun.",
            Fore.RED,
        )
        sys.exit(1)

    log_and_print("🪄 Creating virtual environment...", Fore.CYAN)
    run_subprocess([sys.executable, "-m", "venv", str(venv_dir)])

    # Re-execute the current script using the virtualenv's interpreter.
    new_python = venv_dir / "Scripts" / "python.exe"
    if not new_python.exists():  # POSIX fallback
        new_python = venv_dir / "bin" / "python"

    if not new_python.exists():
        log_and_print(
            "❌ Unable to locate the new virtual environment interpreter.", Fore.RED
        )
        sys.exit(1)

    log_and_print("🔁 Re-launching installer inside .venv...", Fore.CYAN)
    os.execv(str(new_python), [str(new_python), str(Path(__file__).resolve())])


def install_dependencies(requirements: Dict[str, str]) -> None:
    """Install required packages using pip, displaying progress information."""

    log_and_print("📦 Checking dependencies...", Fore.CYAN)
    to_install: List[str] = []

    for package, module in requirements.items():
        try:
            importlib.import_module(module)
            log_and_print(f"✔ {package} already installed", Fore.GREEN)
        except ModuleNotFoundError:
            to_install.append(package)

    if not to_install:
        log_and_print("✅ All dependencies present", Fore.GREEN)
        return

    log_and_print("⚙ Installing missing packages...", Fore.CYAN)
    for package in tqdm(to_install, desc="Installing", unit="pkg"):
        try:
            run_subprocess([sys.executable, "-m", "pip", "install", package], check=True)
        except subprocess.CalledProcessError as exc:
            log_and_print(f"❌ Failed to install {package}: {exc}", Fore.RED)
            raise

    log_and_print("✅ Dependency installation complete", Fore.GREEN)

    # Refresh requirements.txt to reflect the resolved environment.
    req_path = ROOT_DIR / "requirements.txt"
    log_and_print(f"🗂 Updating {req_path.name}...", Fore.CYAN)
    with req_path.open("w", encoding="utf-8") as handle:
        freeze = subprocess.check_output([sys.executable, "-m", "pip", "freeze"], cwd=str(ROOT_DIR))
        handle.write(freeze.decode("utf-8"))


@dataclass
class MysqlCredentials:
    host: str = "localhost"
    port: int = 3306
    database: str = "harman_cloud"
    username: str = "root"
    password: str = ""


def prompt_mysql_credentials() -> MysqlCredentials:
    """Interactively gather MySQL connection details from the developer."""

    console.print("\n🧠 MySQL Configuration", style="bold")

    host = input("Host [localhost]: ").strip() or "localhost"
    port_input = input("Port [3306]: ").strip() or "3306"
    try:
        port = int(port_input)
    except ValueError:
        log_and_print("⚠️ Invalid port entered, defaulting to 3306", Fore.YELLOW)
        port = 3306
    database = input("Database [harman_cloud]: ").strip() or "harman_cloud"
    username = input("User [root]: ").strip() or "root"
    password = getpass.getpass("Password: ")

    return MysqlCredentials(host, port, database, username, password)


def validate_mysql_connection(credentials: MysqlCredentials) -> str:
    """Attempt to connect to MySQL and return a SQLAlchemy connection string."""

    import pymysql

    while True:
        try:
            pymysql.connect(
                host=credentials.host,
                port=credentials.port,
                user=credentials.username,
                password=credentials.password,
                database=credentials.database,
                connect_timeout=5,
            ).close()
            log_and_print("✅ MySQL connection successful!", Fore.GREEN)
            break
        except Exception as exc:  # pragma: no cover - network errors
            log_and_print(f"❌ Connection failed: {exc}", Fore.RED)
            retry = input("Try again? [Y/n]: ").strip().lower() or "y"
            if retry != "y":
                log_and_print("Setup aborted by user.", Fore.RED)
                sys.exit(1)
            credentials = prompt_mysql_credentials()

    return (
        f"mysql+pymysql://{credentials.username}:{credentials.password}"
        f"@{credentials.host}:{credentials.port}/{credentials.database}"
    )


def write_env_file(database_url: str) -> None:
    """Create or update the ``.env`` file with the selected configuration."""

    env_path = ROOT_DIR / ".env"
    secret = os.urandom(8).hex()

    if env_path.exists():
        choice = input(".env already exists. Overwrite? [y/N]: ").strip().lower() or "n"
        if choice != "y":
            log_and_print("Skipping .env update.", Fore.YELLOW)
            return

    content = textwrap.dedent(
        f"""
        SERVER_SECRET={secret}
        DATABASE_URL={database_url}
        ACCESS_TOKEN_EXPIRE_MINUTES=60
        RATE_LIMIT_LICENSE=10
        RATE_LIMIT_MEMORY=60
        """
    ).strip()

    env_path.write_text(content + "\n", encoding="utf-8")
    log_and_print(f"✅ .env created at {env_path}", Fore.GREEN)


def run_migrations(database_url: str) -> None:
    """Execute Alembic migrations, falling back to metadata creation."""

    log_and_print("⚙️ Initializing database...", Fore.CYAN)
    env = os.environ.copy()
    env["DATABASE_URL"] = database_url

    try:
        run_subprocess([sys.executable, "-m", "alembic", "upgrade", "head"], env=env)
        log_and_print("✅ Alembic migrations applied", Fore.GREEN)
        return
    except subprocess.CalledProcessError as exc:
        log_and_print(f"⚠️ Alembic failed ({exc}). Falling back to metadata creation...", Fore.YELLOW)

    # Fallback to SQLAlchemy metadata creation.
    os.environ.setdefault("DATABASE_URL", database_url)
    try:
        from app.db.session import engine
        from app import models  # noqa: F401 - ensure model registration
        from app.models.base import Base

        Base.metadata.create_all(bind=engine)
        log_and_print("✅ Tables created via SQLAlchemy", Fore.GREEN)
    except Exception as exc:  # pragma: no cover - runtime errors
        log_and_print(f"❌ Database initialization failed: {exc}", Fore.RED)
        raise


def launch_api() -> None:
    """Start the FastAPI application using Uvicorn."""

    log_and_print("🚀 Starting Harman Cloud API at http://127.0.0.1:8000", Fore.CYAN)
    try:
        run_subprocess(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--reload", "--host", "127.0.0.1", "--port", "8000"],
            check=True,
        )
    except KeyboardInterrupt:  # pragma: no cover - manual stop
        log_and_print("Server stopped by user.", Fore.YELLOW)


def main() -> None:
    console.print("\n" + "─" * 60)
    console.print("💠 HARMAN CLOUD API INSTALLER", style="bold cyan")
    console.print("─" * 60)

    ensure_virtualenv()

    requirements = {
        "fastapi": "fastapi",
        "uvicorn": "uvicorn",
        "sqlalchemy": "sqlalchemy",
        "alembic": "alembic",
        "pymysql": "pymysql",
        "python-dotenv": "dotenv",
        "passlib[bcrypt]": "passlib",
        "pydantic": "pydantic",
        "email-validator": "email_validator",
        "colorama": "colorama",
        "rich": "rich",
        "tqdm": "tqdm",
    }
    install_dependencies(requirements)

    credentials = prompt_mysql_credentials()
    database_url = validate_mysql_connection(credentials)
    write_env_file(database_url)
    run_migrations(database_url)

    admin_creds = ensure_default_admin_by_url(database_url)
    if admin_creds:
        email, password = admin_creds
        message = "\n".join(
            [
                "Varsayılan yönetici hesabı oluşturuldu:",
                f"  E-posta : {email}",
                f"  Parola  : {password}",
                "İlk girişten sonra parolayı değiştirmeniz önerilir.",
            ]
        )
        log_and_print(message, Fore.CYAN, panel=True)

    console.print("\n" + "─" * 60)
    console.print("Press Ctrl+C to stop the server.", style="dim")
    console.print("─" * 60 + "\n")

    launch_api()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log_and_print("Setup interrupted by user.", Fore.YELLOW)
    except Exception as exc:  # pragma: no cover - broad fallback
        log_and_print(f"❌ Setup failed: {exc}", Fore.RED)
        console.print(f"Please check {LOG_FILE} for details.", style="bold red")
        sys.exit(1)
