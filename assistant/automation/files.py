"""File system helper utilities."""

from __future__ import annotations

import os
import re
import unicodedata
import ctypes
from pathlib import Path
from typing import Iterable, List, Optional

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

    file_path = Path(path)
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
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(path)
    file_path.unlink()


def _windows_known_folder(csidl: int) -> Optional[Path]:
    if os.name != "nt":
        return None
    try:
        buffer = ctypes.create_unicode_buffer(512)
        result = ctypes.windll.shell32.SHGetFolderPathW(0, csidl, 0, 0, buffer)
    except Exception:
        return None
    if result != 0:
        return None
    value = buffer.value.strip()
    if not value:
        return None
    return Path(value)


def _user_home() -> Path:
    profile = os.environ.get("USERPROFILE")
    if profile:
        expanded = os.path.expandvars(profile)
        candidate = Path(expanded)
        if candidate.name.lower() == "desktop":
            candidate = candidate.parent
        return candidate

    drive = os.environ.get("HOMEDRIVE")
    path = os.environ.get("HOMEPATH")
    if drive and path:
        candidate = Path(os.path.join(drive, path))
        if candidate.name.lower() == "desktop":
            candidate = candidate.parent
        return candidate

    home = Path.home()
    if home.name.lower() == "desktop":
        return home.parent
    return home


def _desktop_path() -> Path:
    # Windows masaüstü klasörleri yerelleştirilse bile fiziksel klasör adı Desktop olarak kalır.
    known = _windows_known_folder(0x0010)  # CSIDL_DESKTOPDIRECTORY
    if known:
        return known
    return _user_home() / "Desktop"


def _documents_path() -> Path:
    known = _windows_known_folder(0x0005)  # CSIDL_PERSONAL
    if known:
        return known
    return _user_home() / "Documents"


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


def _finalise_path(path: Path) -> Path:
    expanded = path.expanduser()
    if os.name == "nt":
        normalised = os.path.normpath(str(expanded).replace("/", "\\"))
        return Path(normalised)
    return expanded.resolve()


def _clean_suffix(text: str) -> str:
    cleaned = text.strip()
    if not cleaned:
        return ""
    lowered = unicodedata.normalize("NFKD", cleaned).casefold()
    for suffix in (
        "ne",
        "na",
        "ye",
        "ya",
        "de",
        "da",
        "den",
        "dan",
        "te",
        "ta",
        "nde",
        "nda",
        "nden",
        "ndan",
        "nin",
        "nın",
        "nun",
        "nün",
    ):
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
        return _finalise_path(_user_home())

    expanded = os.path.expandvars(text)
    for pattern, base in _SPECIAL_LOCATION_PATTERNS:
        match = pattern.match(expanded)
        if not match:
            continue
        remainder = _clean_suffix(match.group("suffix") or "")
        if remainder:
            components = list(_tokenise_path_suffix(remainder))
            if not components:
                return _finalise_path(base)
            candidate = base
            for component in components:
                candidate = candidate / component
            return _finalise_path(candidate)
        return _finalise_path(base)

    candidate = Path(expanded).expanduser()
    if not candidate.is_absolute():
        candidate = _user_home() / candidate
    return _finalise_path(candidate)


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

