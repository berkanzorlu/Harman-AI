"""Browser automation helpers for Harman AI."""

from __future__ import annotations

import json
import logging
import re
import urllib.parse
import webbrowser
from dataclasses import dataclass
from typing import Iterable, Optional

try:  # pragma: no cover - optional dependency
    from duckduckgo_search import DDGS
except ImportError:  # pragma: no cover - optional dependency
    DDGS = None  # type: ignore

try:  # pragma: no cover - optional dependency
    import requests
except ImportError:  # pragma: no cover - optional dependency
    requests = None  # type: ignore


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

    search = search_youtube(query)
    if search.results:
        open_url(search.results[0].url)
        return search.results[0].url

    LOGGER.info("Video sonucu bulunamadı, YouTube araması açılıyor.")
    open_url(search.search_url)
    return None


def search_youtube(query: str, max_results: int = 5) -> YouTubeSearchResult:
    """Return only YouTube results for ``query`` with speakable titles."""

    encoded = urllib.parse.quote_plus(query)
    search_url = f"https://www.youtube.com/results?search_query={encoded}&hl=tr"
    results: list[YouTubeVideo] = []

    if not query.strip():
        speakable = "YouTube'da arama yapabilmek için bir ifade belirtmelisiniz."
        return YouTubeSearchResult(results=[], speakable=speakable, search_url=search_url)

    if requests is None:
        LOGGER.debug("requests kütüphanesi mevcut değil, YouTube sonuçları indirilemedi.")
        speakable = "YouTube aramasını tarayıcıda açıyorum."
        return YouTubeSearchResult(results=[], speakable=speakable, search_url=search_url)

    try:
        response = requests.get(
            search_url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
                " AppleWebKit/537.36 (KHTML, like Gecko)"
                " Chrome/120.0 Safari/537.36",
                "Accept-Language": "tr-TR,tr;q=0.9",
            },
            timeout=10,
        )
        response.raise_for_status()
        html = response.text
    except Exception as exc:  # pragma: no cover - runtime guard
        LOGGER.warning("YouTube araması indirilemedi: %s", exc)
        speakable = "YouTube aramasını tarayıcıda açıyorum."
        return YouTubeSearchResult(results=[], speakable=speakable, search_url=search_url)

    data = _extract_yt_initial_data(html)
    if data:
        parsed = list(_iter_youtube_videos(data))
        for video in parsed:
            video_id = str(video.get("videoId") or "").strip()
            if not video_id:
                continue
            title = _extract_video_title(video)
            if not title:
                continue
            url = f"https://www.youtube.com/watch?v={video_id}"
            results.append(YouTubeVideo(title=title, url=url))
            if len(results) >= max_results:
                break

    if results:
        titles = ", ".join(video.title for video in results[: min(3, len(results))])
        speakable = f"YouTube'da şu videoları buldum: {titles}"
    else:
        speakable = "YouTube aramasını tarayıcıda açıyorum."

    return YouTubeSearchResult(results=results, speakable=speakable, search_url=search_url)


def _extract_yt_initial_data(html: str) -> Optional[dict]:
    patterns = (
        re.compile(r"ytInitialData" r"\W*=\W*(\{.*?\})\s*;</script>", re.DOTALL),
        re.compile(r"ytInitialData" r"\W*=\W*(\{.*?\})\s*;\s*</", re.DOTALL),
        re.compile(r"ytInitialData" r"\W*=\W*(\{.*?\});", re.DOTALL),
    )
    for pattern in patterns:
        match = pattern.search(html)
        if not match:
            continue
        snippet = match.group(1)
        try:
            return json.loads(snippet)
        except Exception:  # pragma: no cover - data dependent
            continue
    return None


def _iter_youtube_videos(payload: dict) -> Iterable[dict]:
    try:
        contents = (
            payload["contents"]["twoColumnSearchResultsRenderer"]["primaryContents"][
                "sectionListRenderer"
            ]["contents"]
        )
    except Exception:  # pragma: no cover - structure dependent
        return []

    videos: list[dict] = []
    for section in contents:
        item_section = section.get("itemSectionRenderer")
        if not isinstance(item_section, dict):
            continue
        for item in item_section.get("contents", []):
            video = item.get("videoRenderer")
            if isinstance(video, dict):
                videos.append(video)
    return videos


def _extract_video_title(video: dict) -> str:
    title_info = video.get("title")
    if isinstance(title_info, dict):
        runs = title_info.get("runs")
        if isinstance(runs, list):
            for run in runs:
                if isinstance(run, dict):
                    text = run.get("text")
                    if isinstance(text, str) and text.strip():
                        return text.strip()
        simple = title_info.get("simpleText")
        if isinstance(simple, str) and simple.strip():
            return simple.strip()
    return ""


__all__ = [
    "open_url",
    "open_google_search",
    "open_top_search_result",
    "open_youtube_video",
    "search_youtube",
]

@dataclass(frozen=True)
class YouTubeVideo:
    """Structured representation of a YouTube search hit."""

    title: str
    url: str


@dataclass(frozen=True)
class YouTubeSearchResult:
    """Container for YouTube search output used by the assistant."""

    results: list[YouTubeVideo]
    speakable: str
    search_url: str

