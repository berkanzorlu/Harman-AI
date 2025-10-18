"""Spotify control helper (requires Spotipy + premium account)."""

from __future__ import annotations

import os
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


def _format_track(payload: Optional[dict]) -> Optional[str]:
    if not payload:
        return None
    track = payload.get("item") if isinstance(payload, dict) else None
    if not isinstance(track, dict):
        track = payload if isinstance(payload, dict) else None
    if not track:
        return None
    name = track.get("name") or ""
    artists = track.get("artists") or []
    if artists and isinstance(artists, list):
        artist_names = ", ".join(str(artist.get("name", "")) for artist in artists if isinstance(artist, dict))
    else:
        artist_names = ""
    if artist_names:
        return f"{name} – {artist_names}"
    return str(name)


@dataclass
class SpotifyController:
    client_id: str
    client_secret: str
    redirect_uri: str
    device_id: Optional[str] = None
    scope: str = (
        "user-modify-playback-state "
        "user-read-playback-state "
        "user-read-currently-playing "
        "user-library-modify"
    )

    def _client(self):
        if spotipy is None or SpotifyOAuth is None:
            raise SpotifyUnavailable(
                "Spotipy kütüphanesi eksik. `pip install spotipy` komutunu çalıştırın ve API bilgilerini girin."
            )
        cache_path = os.getenv("SPOTIFY_TOKEN_CACHE", ".spotify_cache")
        auth = SpotifyOAuth(
            client_id=self.client_id,
            client_secret=self.client_secret,
            redirect_uri=self.redirect_uri,
            scope=self.scope,
            open_browser=True,
            cache_path=cache_path,
        )
        return spotipy.Spotify(auth_manager=auth)

    def play(self, query: Optional[str] = None) -> Optional[str]:
        client = self._client()
        device = self.device_id
        track_label: Optional[str] = None
        if query:
            results = client.search(q=query, type="track", limit=1)
            tracks = (results or {}).get("tracks", {})
            items = tracks.get("items") if isinstance(tracks, dict) else []
            if items:
                track = items[0]
                uri = track.get("uri")
                if uri:
                    track_label = _format_track(track)
                    client.start_playback(device_id=device, uris=[uri])
                    return track_label
        client.start_playback(device_id=device)
        playback = client.current_playback()
        track_label = _format_track(playback)
        return track_label

    def pause(self) -> None:
        client = self._client()
        client.pause_playback(device_id=self.device_id)

    def next(self) -> Optional[str]:
        client = self._client()
        client.next_track(device_id=self.device_id)
        playback = client.current_playback()
        return _format_track(playback)

    def previous(self) -> Optional[str]:
        client = self._client()
        client.previous_track(device_id=self.device_id)
        playback = client.current_playback()
        return _format_track(playback)

    def favorite_current(self) -> Optional[str]:
        client = self._client()
        playback = client.current_playback()
        track = playback.get("item") if isinstance(playback, dict) else None
        track_id = track.get("id") if isinstance(track, dict) else None
        if track_id:
            client.current_user_saved_tracks_add([track_id])
        return _format_track(playback)

    def current(self) -> Optional[str]:
        client = self._client()
        playback = client.current_playback()
        return _format_track(playback)


__all__ = ["SpotifyController", "SpotifyUnavailable"]

