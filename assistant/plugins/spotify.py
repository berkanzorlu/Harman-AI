"""Spotify control helper (requires Spotipy + premium account)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

try:  # pragma: no cover - optional dependency
    import spotipy
    from spotipy.oauth2 import SpotifyOAuth
except ImportError:  # pragma: no cover - optional dependency
    spotipy = None  # type: ignore
    SpotifyOAuth = None  # type: ignore


class SpotifyUnavailable(RuntimeError):
    pass


@dataclass
class SpotifyController:
    client_id: str
    client_secret: str
    redirect_uri: str
    scope: str = "user-modify-playback-state user-read-playback-state"

    def _client(self):
        if spotipy is None or SpotifyOAuth is None:
            raise SpotifyUnavailable(
                "Spotipy kütüphanesi eksik. `pip install spotipy` komutunu çalıştırın ve API bilgilerini girin."
            )
        auth = SpotifyOAuth(client_id=self.client_id, client_secret=self.client_secret, redirect_uri=self.redirect_uri, scope=self.scope)
        return spotipy.Spotify(auth_manager=auth)

    def play(self, uri: Optional[str] = None) -> None:
        client = self._client()
        if uri:
            client.start_playback(uris=[uri])
        else:
            client.start_playback()

    def pause(self) -> None:
        client = self._client()
        client.pause_playback()

    def next(self) -> None:
        client = self._client()
        client.next_track()

    def previous(self) -> None:
        client = self._client()
        client.previous_track()


__all__ = ["SpotifyController", "SpotifyUnavailable"]

