"""Browser automation helpers for Harman AI."""

from __future__ import annotations

import logging
import urllib.parse
import webbrowser
from typing import Optional

try:  # pragma: no cover - optional dependency
    from duckduckgo_search import DDGS
except ImportError:  # pragma: no cover - optional dependency
    DDGS = None  # type: ignore


LOGGER = logging.getLogger(__name__)


def _normalise_url(url: str) -> str:
    if not url:
        return url
    if url.startswith(("http://", "https://")):
        return url
    return "https://" + url


def open_url(target: str) -> str:
    """Open the provided URL or domain in the default browser."""

    url = _normalise_url(target.strip())
    if not url:
        raise ValueError("Açılacak adres belirtilmedi.")
    webbrowser.open_new_tab(url)
    return url


def open_google_search(query: str) -> str:
    """Open a Google search results page for the query."""

    encoded = urllib.parse.quote_plus(query)
    url = f"https://www.google.com/search?q={encoded}&hl=tr"
    webbrowser.open_new_tab(url)
    return url


def open_top_search_result(query: str) -> Optional[str]:
    """Find the best matching result for the query and open it."""

    if DDGS is None:
        LOGGER.warning("duckduckgo_search kütüphanesi mevcut değil, arama sayfası açılıyor.")
        open_google_search(query)
        return None

    try:
        with DDGS() as search:
            results = list(search.text(query, region="tr-tr", max_results=5))
    except Exception as exc:  # pragma: no cover - runtime guard
        LOGGER.warning("DuckDuckGo araması başarısız oldu: %s", exc)
        results = []
    for result in results:
        url = result.get("href") or result.get("url")
        if not url:
            continue
        opened = open_url(url)
        return opened

    LOGGER.info("Arama sonucu bulunamadı, Google sayfası açılıyor.")
    open_google_search(query)
    return None


def open_youtube_video(query: str) -> Optional[str]:
    """Open the first YouTube video that matches the query."""

    if DDGS is None:
        LOGGER.warning("duckduckgo_search eksik, YouTube arama sonuçları açılıyor.")
        open_url(f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(query)}")
        return None

    try:
        with DDGS() as search:
            results = list(search.videos(query, region="tr-tr", max_results=5))
    except Exception as exc:  # pragma: no cover - runtime guard
        LOGGER.warning("DuckDuckGo video araması başarısız oldu: %s", exc)
        results = []
    for result in results:
        url = result.get("content") or result.get("url") or result.get("href")
        if not url:
            continue
        if "youtube.com" not in url:
            url = f"https://www.youtube.com{url}" if url.startswith("/") else url
        opened = open_url(url)
        return opened

    LOGGER.info("Video sonucu bulunamadı, YouTube araması açılıyor.")
    open_url(f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(query)}")
    return None


__all__ = [
    "open_url",
    "open_google_search",
    "open_top_search_result",
    "open_youtube_video",
]

