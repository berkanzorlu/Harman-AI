"""Spotify automation helpers wrapping the Spotipy-based plugin."""

from __future__ import annotations

import os
from typing import Optional

from assistant.plugins.spotify import SpotifyController, SpotifyUnavailable


class SpotifyConfigError(RuntimeError):
    """Raised when Spotify kimlik bilgileri eksik olduğunda."""


def _build_controller() -> SpotifyController:
    client_id = os.getenv("SPOTIFY_CLIENT_ID")
    client_secret = os.getenv("SPOTIFY_CLIENT_SECRET")
    redirect_uri = os.getenv("SPOTIFY_REDIRECT_URI")
    device_id = os.getenv("SPOTIFY_DEVICE_ID")

    if not client_id or not client_secret or not redirect_uri:
        raise SpotifyConfigError(
            "Spotify API bilgileri eksik. SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET ve SPOTIFY_REDIRECT_URI ayarlayın."
        )

    controller = SpotifyController(
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=redirect_uri,
        device_id=device_id,
    )
    return controller


def play(query: Optional[str] = None) -> str:
    controller = _build_controller()
    try:
        track = controller.play(query=query)
    except SpotifyUnavailable as exc:  # pragma: no cover - runtime guard
        raise RuntimeError(str(exc)) from exc
    if track:
        return f"Spotify'da çalınıyor: {track}"
    return "Spotify oynatma başlatıldı."


def pause() -> str:
    controller = _build_controller()
    try:
        controller.pause()
    except SpotifyUnavailable as exc:  # pragma: no cover - runtime guard
        raise RuntimeError(str(exc)) from exc
    return "Spotify duraklatıldı."


def next_track() -> str:
    controller = _build_controller()
    try:
        track = controller.next()
    except SpotifyUnavailable as exc:  # pragma: no cover - runtime guard
        raise RuntimeError(str(exc)) from exc
    if track:
        return f"Sonraki şarkı: {track}"
    return "Sonraki şarkıya geçildi."


def previous_track() -> str:
    controller = _build_controller()
    try:
        track = controller.previous()
    except SpotifyUnavailable as exc:  # pragma: no cover - runtime guard
        raise RuntimeError(str(exc)) from exc
    if track:
        return f"Önceki şarkı: {track}"
    return "Önceki şarkıya dönüldü."


def add_current_track_to_favorites() -> str:
    controller = _build_controller()
    try:
        track = controller.favorite_current()
    except SpotifyUnavailable as exc:  # pragma: no cover - runtime guard
        raise RuntimeError(str(exc)) from exc
    if track:
        return f"{track} favorilere eklendi."
    return "Favorilere eklenecek şarkı bulunamadı."


def what_is_playing() -> str:
    controller = _build_controller()
    try:
        track = controller.current()
    except SpotifyUnavailable as exc:  # pragma: no cover - runtime guard
        raise RuntimeError(str(exc)) from exc
    if track:
        return f"Şu an çalan: {track}"
    return "Şu an herhangi bir şarkı çalmıyor."


__all__ = [
    "SpotifyConfigError",
    "play",
    "pause",
    "next_track",
    "previous_track",
    "add_current_track_to_favorites",
    "what_is_playing",
]

