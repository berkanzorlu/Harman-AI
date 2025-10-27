"""File system helper utilities."""

from __future__ import annotations

import logging
import os
import re
import unicodedata
from pathlib import Path
from typing import Iterable, List, Optional

from . import excel as excel_tools
from .excel import ExcelUnavailable


LOGGER = logging.getLogger(__name__)

try:
    from send2trash import send2trash
except ImportError:  # pragma: no cover - optional dependency
    send2trash = None  # type: ignore


def search_files(term: str, base_path: Optional[str] = None, limit: int = 100) -> List[str]:
    """Return a list of file paths that contain the search term."""

    term = term.lower()
    base = resolve_path(base_path) if base_path else _user_home().resolve()
    matches: List[str] = []
    for path in base.rglob("*"):
        if not path.is_file():
            continue
        if term and term not in path.name.lower():
            continue
        matches.append(str(path))
        if len(matches) >= limit:
            break
    return matches


def safe_delete(path: str) -> None:
    """Move a file to the recycle bin when supported, otherwise rename it."""

    file_path = resolve_path(path)
    if not file_path.exists():
        raise FileNotFoundError(path)

    if send2trash is not None:
        send2trash(str(file_path))
        return

    # Fallback: rename inside a dedicated .trash folder.
    trash_dir = file_path.parent / ".trash"
    trash_dir.mkdir(exist_ok=True)
    file_path.rename(trash_dir / file_path.name)


def permanent_delete(path: str) -> None:
    file_path = resolve_path(path)
    if not file_path.exists():
        raise FileNotFoundError(path)
    file_path.unlink()


def _strip_concatenated_suffix(candidate: Path) -> Path:
    """Clean up paths like ``C:\\Users\\BerkanDesktop`` → ``C:\\Users\\Berkan``."""

    lowered = candidate.name.lower()
    for suffix in ("desktop", "documents", "belgeler", "downloads"):
        if lowered.endswith(suffix) and len(candidate.name) > len(suffix):
            base = candidate.name[: -len(suffix)].rstrip(" -_\\/")
            if base:
                try:
                    corrected = candidate.with_name(base)
                except ValueError:  # pragma: no cover - defensive guard
                    return candidate
                LOGGER.debug("Profil yolu düzeltildi: %s → %s", candidate, corrected)
                return corrected
    return candidate


_KNOWN_FOLDER_SUFFIXES = {
    "desktop": "Desktop",
    "documents": "Documents",
    "belgeler": "Belgeler",
    "downloads": "Downloads",
}


def _split_known_folder_segment(segment: str) -> Optional[list[str]]:
    if not segment:
        return None
    normalised = unicodedata.normalize("NFKD", segment)
    lowered = normalised.casefold()
    for suffix, replacement in _KNOWN_FOLDER_SUFFIXES.items():
        index = lowered.find(suffix)
        if index == -1:
            continue
        prefix = segment[:index].rstrip(" -_\\/")
        suffix_end = index + len(suffix)
        remainder = segment[suffix_end:].lstrip(" -_\\/")
        parts: list[str] = []
        if prefix:
            parts.append(prefix)
        parts.append(replacement)
        if remainder:
            parts.append(remainder)
        return parts
    return None


def _repair_concatenated_parts(candidate: Path) -> Path:
    text = str(candidate)
    if not text:
        return candidate
    raw_segments = re.split(r"[\\/]", text)
    if len(raw_segments) <= 1:
        split_segments = _split_known_folder_segment(text)
        if not split_segments:
            return candidate
        sep = "\\" if "\\" in text else "/"
        rebuilt_text = sep.join(split_segments)
        return Path(rebuilt_text)

    sep = "\\" if "\\" in text else "/"
    drive = ""
    if raw_segments and raw_segments[0].endswith(":"):
        drive = raw_segments.pop(0)
    segments: list[str] = []
    for part in raw_segments:
        if part == "":
            continue
        split_part = _split_known_folder_segment(part)
        if split_part:
            segments.extend(split_part)
        else:
            segments.append(part)
    if drive:
        rebuilt_text = drive + sep + sep.join(segments)
    else:
        rebuilt_text = sep.join(segments)
        if text.startswith("\\\\") or text.startswith("//"):
            rebuilt_text = sep * 2 + rebuilt_text
    return Path(rebuilt_text)


def _user_home() -> Path:
    profile = os.environ.get("USERPROFILE")
    if profile:
        expanded = os.path.expandvars(profile)
        candidate = Path(expanded)
        if candidate.name.lower() == "desktop":
            candidate = candidate.parent
        candidate = _strip_concatenated_suffix(candidate)
        candidate = _repair_concatenated_parts(candidate)
        if candidate.exists():
            return candidate

    drive = os.environ.get("HOMEDRIVE")
    path = os.environ.get("HOMEPATH")
    if drive and path:
        candidate = Path(os.path.join(drive, path))
        if candidate.name.lower() == "desktop":
            candidate = candidate.parent
        candidate = _strip_concatenated_suffix(candidate)
        candidate = _repair_concatenated_parts(candidate)
        if candidate.exists():
            return candidate

    home = Path.home()
    if home.name.lower() == "desktop":
        home = home.parent
    return _repair_concatenated_parts(_strip_concatenated_suffix(home))


def _known_folder(guid: str, fallback: Path) -> Path:
    if os.name != "nt":  # pragma: no cover - only used on Windows
        return fallback
    try:
        import ctypes
        from ctypes import byref
        from ctypes.wintypes import HANDLE, LPWSTR
        import uuid
    except Exception:  # pragma: no cover - optional availability
        return fallback

    class _GUID(ctypes.Structure):  # type: ignore[name-defined]
        _fields_ = [
            ("Data1", ctypes.c_ulong),
            ("Data2", ctypes.c_ushort),
            ("Data3", ctypes.c_ushort),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    try:
        guid_obj = uuid.UUID(guid)
        data4 = (ctypes.c_ubyte * 8).from_buffer_copy(guid_obj.bytes[8:])
        guid_struct = _GUID(
            guid_obj.time_low,
            guid_obj.time_mid,
            guid_obj.time_hi_version,
            data4,
        )
        ptr = LPWSTR()
        result = ctypes.windll.shell32.SHGetKnownFolderPath(
            byref(guid_struct),
            0,
            HANDLE(0),
            byref(ptr),
        )
        if result != 0:
            raise ctypes.WinError(result)
        try:
            return Path(ptr.value)
        finally:
            ctypes.windll.ole32.CoTaskMemFree(ptr)
    except Exception as exc:  # pragma: no cover - defensive guard
        LOGGER.debug("Bilinen klasör alınamadı (%s): %s", guid, exc)
        return fallback


def _desktop_path() -> Path:
    fallback = _user_home() / "Desktop"
    path = _known_folder("B4BFCC3A-DB2C-424C-B029-7FE99A87C641", fallback)
    path = _strip_concatenated_suffix(path)
    return _repair_concatenated_parts(path)


def _documents_path() -> Path:
    fallback = _user_home() / "Documents"
    path = _known_folder("FDD39AD0-238F-46AF-ADB4-6C85480369C7", fallback)
    path = _strip_concatenated_suffix(path)
    return _repair_concatenated_parts(path)


_SPECIAL_LOCATION_PATTERNS: list[tuple[re.Pattern[str], Path]] = [
    (
        re.compile(r"^(masaüst[üu]|masaustu|desktop)(?P<suffix>.*)$", re.IGNORECASE),
        _desktop_path(),
    ),
    (
        re.compile(r"^(belgeler|documents?)(?P<suffix>.*)$", re.IGNORECASE),
        _documents_path(),
    ),
]


_FILLER_TOKENS = {
    "bir",
    "yeni",
    "dosya",
    "dosyası",
    "dosyasını",
    "dosyayi",
    "dosyayı",
    "klasor",
    "klasörü",
    "klasoru",
    "klasörünü",
    "klasorunu",
    "oluştur",
    "olustur",
    "oluşturur",
    "olusturur",
    "oluşturmak",
    "olusturmak",
    "aç",
    "ac",
    "hazırla",
    "ekle",
    "lütfen",
}


def _clean_suffix(text: str) -> str:
    cleaned = text.strip()
    if not cleaned:
        return ""
    lowered = unicodedata.normalize("NFKD", cleaned).casefold()
    for suffix in ("ne", "na", "ye", "ya", "de", "da", "den", "dan", "te", "ta"):
        if lowered.startswith(suffix):
            cleaned = cleaned[len(suffix) :].lstrip("\\/ ,.-_")
            break
    return cleaned.lstrip("\\/ ,.-_")


def _tokenise_path_suffix(text: str) -> Iterable[str]:
    if not text:
        return []
    normalised = text.replace("\\", "/")
    segments: list[str] = []
    for raw_segment in normalised.split("/"):
        raw_segment = raw_segment.strip()
        if not raw_segment:
            continue
        words = []
        for token in raw_segment.split():
            bare = unicodedata.normalize("NFKD", token).casefold()
            bare = re.sub(r"[^0-9a-zçğıöşü]", "", bare)
            if bare in _FILLER_TOKENS:
                continue
            words.append(token.strip())
        if words:
            segments.append(" ".join(words))
    return segments


def resolve_path(path: str) -> Path:
    """Resolve user friendly path expressions (Desktop, %USERPROFILE%, etc.)."""

    text = (path or "").strip().strip('"')
    if not text:
        return _user_home().resolve()

    expanded = os.path.expandvars(text)
    for pattern, base in _SPECIAL_LOCATION_PATTERNS:
        match = pattern.match(expanded)
        if not match:
            continue
        remainder = _clean_suffix(match.group("suffix") or "")
        if remainder:
            components = list(_tokenise_path_suffix(remainder))
            if not components:
                return base.expanduser().resolve()
            candidate = base
            for component in components:
                candidate = candidate / component
            return candidate.expanduser().resolve()
        return base.expanduser().resolve()

    candidate = Path(expanded).expanduser()
    candidate = _strip_concatenated_suffix(candidate)
    candidate = _repair_concatenated_parts(candidate)
    if not candidate.is_absolute():
        candidate = _user_home() / candidate
    candidate = _strip_concatenated_suffix(candidate)
    candidate = _repair_concatenated_parts(candidate)
    try:
        resolved = candidate.resolve()
    except FileNotFoundError:  # pragma: no cover - path may not exist yet
        resolved = candidate
    resolved = _strip_concatenated_suffix(resolved)
    resolved = _repair_concatenated_parts(resolved)
    return resolved


def create_directory(path: str) -> Path:
    """Create a directory (and parents) if it does not yet exist."""

    directory = resolve_path(path)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def create_file(path: str, content: str = "", overwrite: bool = True) -> Path:
    """Create or overwrite a file with the supplied content."""

    file_path = resolve_path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    if file_path.exists() and not overwrite:
        raise FileExistsError(str(file_path))

    suffix = file_path.suffix.lower()
    if suffix in {".xlsx", ".xlsm", ".xltx", ".xltm"}:
        try:
            return excel_tools.create_workbook_from_description(str(file_path), content)
        except ExcelUnavailable as exc:
            raise RuntimeError(str(exc)) from exc

    file_path.write_text(content, encoding="utf-8")
    return file_path


def append_file(path: str, content: str) -> Path:
    """Append text content to a file, creating it when required."""

    file_path = resolve_path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with file_path.open("a", encoding="utf-8") as handle:
        handle.write(content)
    return file_path


def create_html_maintenance_site(target_directory: str) -> Path:
    """Generate a simple maintenance web site scaffold."""

    base = create_directory(target_directory)
    (base / "index.html").write_text(
        """<!DOCTYPE html>\n<html lang=\"tr\">\n<head>\n    <meta charset=\"UTF-8\" />\n    <meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\" />\n    <title>Bakımdayız</title>\n    <link rel=\"stylesheet\" href=\"styles.css\" />\n</head>\n<body>\n    <main class=\"container\">\n        <h1>Hemen Döneriz!</h1>\n        <p>Sitemiz kısa süreli bakım çalışması nedeniyle geçici olarak hizmet dışıdır.</p>\n        <button id=\"notify\">Beni haberdar et</button>\n    </main>\n    <script src=\"app.js\"></script>\n</body>\n</html>\n""",
        encoding="utf-8",
    )
    (base / "styles.css").write_text(
        """body {\n    font-family: 'Segoe UI', sans-serif;\n    background: radial-gradient(circle at top, #1f3c88, #0d1b2a);\n    color: #f8f9fa;\n    min-height: 100vh;\n    margin: 0;\n    display: flex;\n    align-items: center;\n    justify-content: center;\n}\n.container {\n    text-align: center;\n    padding: 3rem;\n    background: rgba(255, 255, 255, 0.05);\n    border-radius: 24px;\n    box-shadow: 0 16px 40px rgba(0, 0, 0, 0.3);\n}\nh1 {\n    font-size: 3rem;\n    margin-bottom: 1rem;\n}\np {\n    font-size: 1.2rem;\n    opacity: 0.85;\n}\nbutton {\n    margin-top: 2rem;\n    padding: 0.75rem 2.5rem;\n    font-size: 1rem;\n    border: none;\n    border-radius: 999px;\n    cursor: pointer;\n    background: linear-gradient(135deg, #ff6f61, #de4313);\n    color: #fff;\n    transition: transform 0.2s ease, box-shadow 0.2s ease;\n}\nbutton:hover {\n    transform: translateY(-2px);\n    box-shadow: 0 8px 20px rgba(255, 111, 97, 0.4);\n}\n""",
        encoding="utf-8",
    )
    (base / "app.js").write_text(
        """document.getElementById('notify').addEventListener('click', () => {\n    alert('Seni haberdar edeceğiz!');\n});\n""",
        encoding="utf-8",
    )
    return base


__all__ = [
    "search_files",
    "safe_delete",
    "permanent_delete",
    "resolve_path",
    "create_directory",
    "create_file",
    "append_file",
    "create_html_maintenance_site",
]

