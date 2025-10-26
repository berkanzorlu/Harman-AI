"""Application management helpers for Windows automation."""

from __future__ import annotations

import csv
import io
import logging
import os
import platform
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, Iterator, List, Optional, Sequence

try:  # pragma: no cover - Windows only dependency
    import winreg
except ImportError:  # pragma: no cover - platform guard
    winreg = None  # type: ignore


LOGGER = logging.getLogger(__name__)


def _ensure_windows() -> None:
    if platform.system() != "Windows":
        raise NotImplementedError("Uygulama yönetimi yalnızca Windows üzerinde desteklenir.")


def launch_application(target: str, arguments: Optional[Iterable[str]] = None) -> None:
    """Launch an executable, shortcut or document.

    Parameters
    ----------
    target:
        Path or registered application name to open.
    arguments:
        Optional argument list appended to the command.
    """

    _ensure_windows()

    arguments = list(arguments or [])
    LOGGER.debug("Uygulama açma isteği alındı: target=%s, args=%s", target, arguments)
    path = Path(target)
    if path.exists():
        LOGGER.debug("Doğrudan dosya açılıyor: %s", path)
        os.startfile(str(path))  # type: ignore[attr-defined]
        return

    resolved = shutil.which(target)
    if resolved:
        LOGGER.debug("PATH üzerinde yürütülebilir bulundu: %s", resolved)
        try:
            subprocess.Popen([resolved, *arguments])
            return
        except OSError as exc:  # pragma: no cover - runtime guard
            raise RuntimeError(f"{target} başlatılırken sistem hatası: {exc}") from exc

    for candidate in find_application_candidates(target, limit=1):
        LOGGER.debug("Kısayol adayı bulundu: %s", candidate)
        try:
            os.startfile(str(candidate))  # type: ignore[attr-defined]
            return
        except OSError as exc:  # pragma: no cover - runtime guard
            raise RuntimeError(f"{candidate} açılamadı: {exc}") from exc

    ps_args: list[str] = ["powershell", "-NoLogo", "-NoProfile", "-Command"]
    escaped_target = target.replace("'", "''")
    if arguments:
        escaped_args = ",".join(f"'" + arg.replace("'", "''") + "'" for arg in arguments)
        script = f"Start-Process -FilePath '{escaped_target}' -ArgumentList {escaped_args}"
    else:
        script = f"Start-Process -FilePath '{escaped_target}'"
    LOGGER.debug("PowerShell ile başlatma denemesi: %s", script)
    result = subprocess.run(
        [*ps_args, script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    if result.returncode != 0:
        message = result.stderr.strip() or result.stdout.strip() or f"{target} çalıştırılamadı"
        LOGGER.debug("PowerShell üzerinden başlatma başarısız: %s", message)
        raise RuntimeError(message)


def find_application_candidates(query: str, limit: int = 20) -> List[Path]:
    """Search common Windows locations for shortcuts or executables matching ``query``."""

    _ensure_windows()

    query_lower = query.strip().lower()
    if not query_lower:
        return []

    LOGGER.debug("Uygulama adayları aranıyor: %s (limit=%s)", query_lower, limit)

    results: List[Path] = []

    def _collect(base: Optional[str], relative: str, pattern: str) -> None:
        if not base:
            return
        root = Path(base) / relative
        if not root.exists():
            return
        try:
            for candidate in root.rglob(pattern):
                if query_lower in candidate.stem.lower():
                    results.append(candidate)
                    if len(results) >= limit:
                        return
        except OSError:
            return

    start_menu_paths = [
        (os.getenv("PROGRAMDATA"), "Microsoft/Windows/Start Menu/Programs", "*.lnk"),
        (os.getenv("APPDATA"), "Microsoft/Windows/Start Menu/Programs", "*.lnk"),
    ]
    for base, relative, pattern in start_menu_paths:
        _collect(base, relative, pattern)
        if len(results) >= limit:
            return results

    program_dirs = [
        os.getenv("PROGRAMFILES"),
        os.getenv("PROGRAMFILES(X86)"),
        os.getenv("LOCALAPPDATA"),
    ]
    for base in program_dirs:
        _collect(base, "", "*.exe")
        if len(results) >= limit:
            break

    unique: List[Path] = []
    seen = set()
    for candidate in results:
        try:
            key = candidate.resolve().as_posix().lower()
        except OSError:
            key = str(candidate).lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(candidate)
    LOGGER.debug("%d aday bulundu", len(unique))
    return unique


@dataclass
class ProcessTerminationResult:
    success: bool
    image: Optional[str] = None
    message: Optional[str] = None


@dataclass
class InstalledProgram:
    name: str
    uninstall_command: str
    quiet_uninstall_command: Optional[str] = None
    registry_path: Optional[str] = None


def _iter_uninstall_entries() -> Iterator[InstalledProgram]:
    if winreg is None:
        return iter(())

    uninstall_roots = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]

    def _enum_values(handle: "winreg.HKEYType") -> dict[str, str]:  # type: ignore[name-defined]
        values: dict[str, str] = {}
        index = 0
        while True:
            try:
                value = winreg.EnumValue(handle, index)
            except OSError:
                break
            values[str(value[0])] = str(value[1])
            index += 1
        return values

    def _walk(root: "winreg.HKEYType", sub_path: str) -> Iterator[InstalledProgram]:  # type: ignore[name-defined]
        try:
            with winreg.OpenKey(root, sub_path) as key:
                sub_count, _, _ = winreg.QueryInfoKey(key)
                for idx in range(sub_count):
                    try:
                        sub_name = winreg.EnumKey(key, idx)
                        with winreg.OpenKey(key, sub_name) as subkey:
                            values = _enum_values(subkey)
                    except OSError:
                        continue
                    display = values.get("DisplayName")
                    if not display:
                        continue
                    uninstall = values.get("QuietUninstallString") or values.get("UninstallString")
                    if not uninstall:
                        continue
                    yield InstalledProgram(
                        name=display,
                        uninstall_command=uninstall,
                        quiet_uninstall_command=values.get("QuietUninstallString"),
                        registry_path=f"{sub_path}\\{sub_name}",
                    )
        except OSError:
            return  # pragma: no cover - registry path missing

    def _generator() -> Iterator[InstalledProgram]:
        for root, path in uninstall_roots:
            yield from _walk(root, path)

    return _generator()


def uninstall_application(program_name: str) -> str:
    """Uninstall the first program whose display name contains ``program_name``."""

    _ensure_windows()

    if winreg is None:
        raise RuntimeError("winreg modülü mevcut değil, kayıt defterine erişilemiyor.")

    query = program_name.strip().lower()
    if not query:
        raise RuntimeError("Kaldırmak istediğiniz program adını belirtmelisiniz.")

    LOGGER.debug("Program kaldırma isteği: %s", query)
    candidates: List[InstalledProgram] = []
    for entry in _iter_uninstall_entries():
        if query in entry.name.lower():
            candidates.append(entry)
    if not candidates:
        raise RuntimeError(f"'{program_name}' adına sahip bir program bulunamadı.")

    chosen = candidates[0]
    command = chosen.quiet_uninstall_command or chosen.uninstall_command
    command = command.strip()
    if not command:
        raise RuntimeError(f"{chosen.name} için kaldırma komutu bulunamadı.")

    expanded = os.path.expandvars(command)
    LOGGER.debug("Kaldırma komutu yürütülüyor: %s", expanded)

    timestamp = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    log_hint = f"{chosen.registry_path or 'bilinmeyen_yol'}@{timestamp}"

    try:
        completed = subprocess.run(
            ["cmd.exe", "/c", expanded],
            capture_output=True,
            text=False,
            creationflags=_CREATE_NO_WINDOW,
        )
    except OSError as exc:  # pragma: no cover - runtime guard
        raise RuntimeError(f"Kaldırma komutu başlatılamadı: {exc}") from exc

    stdout = (completed.stdout or b"").decode("utf-8", errors="ignore").strip()
    stderr = (completed.stderr or b"").decode("utf-8", errors="ignore").strip()
    LOGGER.debug(
        "Program kaldırma sonucu: exit=%s, stdout=%s, stderr=%s, registry=%s",
        completed.returncode,
        stdout,
        stderr,
        log_hint,
    )

    if completed.returncode != 0:
        message = stderr or stdout or f"Çıkış kodu {completed.returncode}"
        raise RuntimeError(f"{chosen.name} kaldırılırken hata oluştu: {message}")

    return f"{chosen.name} başarıyla kaldırıldı."


def _list_process_images() -> List[str]:
    result = subprocess.run(
        ["tasklist", "/FO", "CSV"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    if result.returncode != 0:
        return []
    reader = csv.reader(io.StringIO(result.stdout))
    next(reader, None)
    images: List[str] = []
    for row in reader:
        if not row:
            continue
        images.append(row[0].strip())
    return images


def _normalise_identifier(identifier: str) -> str:
    return identifier.strip().strip('"').strip()


def _candidate_images(identifier: str) -> List[str]:
    base = _normalise_identifier(identifier)
    if not base:
        return []
    candidates: List[str] = []
    raw = base
    if raw.lower().endswith(".exe"):
        candidates.append(raw)
        raw = raw[:-4]
    else:
        candidates.append(f"{raw}.exe")
        candidates.append(raw)

    collapsed = raw.replace(" ", "")
    if collapsed and collapsed not in candidates:
        candidates.append(collapsed)
        candidates.append(f"{collapsed}.exe")

    tokens = [token for token in raw.replace("-", " ").split() if token]
    for token in tokens:
        if token not in candidates:
            candidates.append(token)
        exe_token = f"{token}.exe"
        if exe_token not in candidates:
            candidates.append(exe_token)

    return [candidate for candidate in candidates if candidate]


def _is_process_running(image: str, images: Optional[Sequence[str]] = None) -> bool:
    lookup = image.lower()
    pool = images if images is not None else _list_process_images()
    return any(item.lower() == lookup for item in pool)


def terminate_process(identifier: str) -> ProcessTerminationResult:
    """Terminate a process by name or PID with verification."""

    _ensure_windows()

    LOGGER.debug("Süreç sonlandırma isteği: %s", identifier)

    try:
        int(identifier)
        args = ["taskkill", "/PID", identifier, "/F"]
        LOGGER.debug("PID ile kapatma: %s", args)
        result = subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
        )
        success = result.returncode == 0
        message = result.stderr.strip() or result.stdout.strip() or None
        LOGGER.debug("PID kapatma sonucu: success=%s, message=%s", success, message)
        return ProcessTerminationResult(success=success, image=None, message=message)
    except ValueError:
        pass

    images = _list_process_images()
    LOGGER.debug("%d süreç listelendi", len(images))
    candidates = _candidate_images(identifier)
    LOGGER.debug("Denenecek süreç adayları: %s", candidates)
    attempted: List[str] = []
    for candidate in candidates:
        matched = None
        for image in images:
            if image.lower() == candidate.lower():
                matched = image
                break
        if matched is None:
            continue
        attempted.append(matched)
        result = subprocess.run(
            ["taskkill", "/IM", matched, "/F"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
        )
        success = result.returncode == 0 and not _is_process_running(matched)
        LOGGER.debug(
            "Süreç kapatma denemesi: image=%s, return=%s, success=%s",
            matched,
            result.returncode,
            success,
        )
        if success:
            return ProcessTerminationResult(success=True, image=matched)

    if attempted:
        LOGGER.debug("Süreç kapatılamadı, son denenen: %s", attempted[-1])
        return ProcessTerminationResult(
            success=False,
            image=attempted[-1],
            message="İşlem kapatılamadı, farklı bir ad deneyin.",
        )

    # Last resort attempt with the original identifier
    result = subprocess.run(
        ["taskkill", "/IM", identifier, "/F"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    success = result.returncode == 0
    message = result.stderr.strip() or result.stdout.strip() or None
    LOGGER.debug(
        "Orijinal kimlikle kapatma sonucu: identifier=%s, success=%s, message=%s",
        identifier,
        success,
        message,
    )
    return ProcessTerminationResult(success=success, image=None, message=message)


__all__ = [
    "launch_application",
    "terminate_process",
    "find_application_candidates",
    "uninstall_application",
    "ProcessTerminationResult",
    "InstalledProgram",
]

