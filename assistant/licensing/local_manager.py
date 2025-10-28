"""Local license management helpers for Harman AI.

This module prompts the user for a license key or enables a time-limited
trial. The resulting state is persisted under the Harman storage directory so
that the assistant only asks once. When a license key is provided the helper
attempts to verify it against the configured Harman Cloud service. The trial
mode expires automatically after 30 days.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from assistant.learning.knowledge import get_storage_root

TRIAL_LENGTH_DAYS = 30
LICENSE_FILENAME = "license.json"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_datetime(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        candidate = value
    elif isinstance(value, str):
        try:
            candidate = datetime.fromisoformat(value)
        except ValueError:
            return None
    else:
        return None
    if candidate.tzinfo is None:
        candidate = candidate.replace(tzinfo=timezone.utc)
    else:
        candidate = candidate.astimezone(timezone.utc)
    return candidate


@dataclass
class LicenseState:
    """Structured representation of the persisted license file."""

    status: str
    license_key: str = ""
    verified_at: Optional[str] = None
    expires_at: Optional[str] = None
    jwt: Optional[str] = None
    trial_started_at: Optional[str] = None
    user_profile: Dict[str, Any] | None = None

    @property
    def is_trial(self) -> bool:
        return self.status == "trial"

    @property
    def is_active(self) -> bool:
        if self.status not in {"active", "trial"}:
            return False
        expiry = _parse_datetime(self.expires_at)
        if expiry is None:
            return True
        return expiry >= _now()

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "status": self.status,
            "license_key": self.license_key,
        }
        if self.verified_at:
            payload["verified_at"] = self.verified_at
        if self.expires_at:
            payload["expires_at"] = self.expires_at
        if self.jwt:
            payload["jwt"] = self.jwt
        if self.trial_started_at:
            payload["trial_started_at"] = self.trial_started_at
        if self.user_profile is not None:
            payload["user_profile"] = self.user_profile
        return payload

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "LicenseState":
        return cls(
            status=str(payload.get("status", "inactive")),
            license_key=str(payload.get("license_key", "")),
            verified_at=payload.get("verified_at"),
            expires_at=payload.get("expires_at"),
            jwt=payload.get("jwt"),
            trial_started_at=payload.get("trial_started_at"),
            user_profile=payload.get("user_profile"),
        )


class LicenseManager:
    """Handles license verification and trial activation for Harman AI."""

    def __init__(self, storage_dir: Optional[Path] = None, settings: Optional[Dict[str, Any]] = None) -> None:
        self.storage_dir = Path(storage_dir) if storage_dir else get_storage_root()
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.state_path = self.storage_dir / LICENSE_FILENAME
        self.settings = settings or {}
        self.state = self._load_state()
        self._server_url: Optional[str] = self._resolve_server_url()

    # ------------------------------------------------------------------
    def _load_state(self) -> LicenseState:
        if not self.state_path.exists():
            return LicenseState(status="inactive")
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return LicenseState.from_dict(data)
        except Exception:
            pass
        return LicenseState(status="inactive")

    def _save_state(self) -> None:
        payload = self.state.to_dict()
        self.state_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # ------------------------------------------------------------------
    def ensure(self) -> LicenseState:
        """Ensure a valid license exists, prompting the user if necessary."""

        self._require_server_url()
        env_license = os.getenv("HARMAN_LICENSE_KEY")
        if env_license and (self.state.status == "inactive" or self.state.license_key != env_license):
            verified = self._verify_license(env_license)
            if verified:
                return self.state

        if self.state.is_active and self._check_status():
            return self.state

        if self.state.status != "inactive":
            self.state = LicenseState(status="inactive")

        print("Harman AI lisans doğrulaması gerekiyor.")
        print("Bir lisans anahtarınız varsa şimdi girebilirsiniz.")
        print("Boş bırakıp Enter'a basarsanız 30 günlük deneme sürümü başlatılır.")

        while True:
            try:
                value = input("Lisans anahtarı: ").strip()
            except (EOFError, KeyboardInterrupt):
                value = ""
            if value:
                if self._verify_license(value):
                    return self.state
                retry = input("Anahtar doğrulanamadı. Tekrar denemek ister misiniz? (E/h): ").strip().lower()
                if retry in {"e", "evet", "yes", "y"}:
                    continue
            else:
                confirm = input("30 günlük deneme sürümünü başlatmak istiyor musunuz? (E/h): ").strip().lower()
                if confirm in {"e", "evet", "yes", "y", ""}:
                    if self._start_trial():
                        return self.state
            print("Lütfen geçerli bir lisans anahtarı girin veya deneme sürümünü başlatın.")

    # ------------------------------------------------------------------
    def _verify_license(self, license_key: str) -> bool:
        server_url = self._require_server_url()
        self._server_url = server_url

        try:
            from client.assistant.licensing import LicenseClient
        except ImportError as exc:  # pragma: no cover - safety guard
            print(f"[HATA] Lisans istemcisi yüklenemedi: {exc}")
            return False

        try:
            client = LicenseClient(base_url=server_url, license_key=license_key)
            data = client.verify()
        except Exception as exc:
            print(f"[HATA] Lisans doğrulaması başarısız: {exc}")
            return False

        self._apply_license_response(data, fallback_key=license_key)
        print("Lisans başarıyla doğrulandı.")
        return True

    def _resolve_server_url(self) -> Optional[str]:
        env_override = os.getenv("HARMAN_LICENSE_URL")
        if env_override:
            return env_override
        license_cfg = self.settings.get("license") if isinstance(self.settings, dict) else None
        if isinstance(license_cfg, dict):
            url = license_cfg.get("server_url")
            if isinstance(url, str) and url.strip():
                return url.strip()
        settings_cfg = self.settings.get("settings") if isinstance(self.settings, dict) else None
        if isinstance(settings_cfg, dict):
            nested = settings_cfg.get("license_server_url")
            if isinstance(nested, str) and nested.strip():
                return nested.strip()
            nested_block = settings_cfg.get("license")
            if isinstance(nested_block, dict):
                nested_url = nested_block.get("server_url")
                if isinstance(nested_url, str) and nested_url.strip():
                    return nested_url.strip()
        return None

    def get_server_url(self) -> Optional[str]:
        if self._server_url:
            return self._server_url
        self._server_url = self._resolve_server_url()
        return self._server_url

    def override_server_url(self, url: Optional[str]) -> None:
        if isinstance(url, str) and url.strip():
            self._server_url = url.strip()
        elif url is None:
            self._server_url = self._resolve_server_url()

    def _require_server_url(self) -> str:
        server_url = self.get_server_url()
        if not server_url:
            print("[HATA] Lisans sunucusu yapılandırılmamış. Lütfen geliştirici panelinden 'license.server_url' değerini ayarlayın.")
            raise SystemExit(2)
        return server_url

    def _apply_license_response(self, data: Dict[str, Any], *, fallback_key: str = "", trial: bool = False) -> None:
        license_info = data.get("license", {}) if isinstance(data, dict) else {}
        user_profile = data.get("user", {}) if isinstance(data, dict) else {}
        device_info = data.get("device", {}) if isinstance(data, dict) else {}

        expires_at_iso: Optional[str] = None
        if isinstance(license_info, dict):
            expires_at_iso = license_info.get("expires_at")  # type: ignore[assignment]

        expires_dt = _parse_datetime(expires_at_iso)
        if expires_dt is not None:
            expires_at_iso = expires_dt.isoformat()

        verified_at = data.get("verified_at") if isinstance(data, dict) else None
        if not verified_at:
            verified_at = _now().isoformat()

        jwt = data.get("jwt") if isinstance(data, dict) else None

        profile_payload = {}
        if isinstance(user_profile, dict):
            profile_payload.update(user_profile)
        if isinstance(license_info, dict):
            profile_payload.setdefault("license", license_info)
        if isinstance(device_info, dict):
            profile_payload.setdefault("device", device_info)

        if data.get("user_id") and "id" not in profile_payload:
            profile_payload["id"] = data.get("user_id")
        if data.get("license_id") and "license_id" not in profile_payload:
            profile_payload["license_id"] = data.get("license_id")
        if data.get("license_status") and "license_status" not in profile_payload:
            profile_payload["license_status"] = data.get("license_status")

        status = "trial" if trial else str(data.get("license_status") or "active")
        if status not in {"trial", "active"}:
            status = "active"

        key_value = fallback_key
        if isinstance(license_info, dict):
            api_key = license_info.get("key")
            if isinstance(api_key, str) and api_key:
                key_value = api_key

        self.state = LicenseState(
            status=status,
            license_key=key_value,
            verified_at=verified_at,
            expires_at=expires_at_iso,
            jwt=jwt,
            user_profile=profile_payload or None,
            trial_started_at=verified_at if trial else None,
        )
        self._save_state()
        try:
            from assistant.memory import refresh_remote_memory

            refresh_remote_memory()
        except Exception:
            pass

    def _start_trial(self) -> bool:
        server_url = self._require_server_url()
        self._server_url = server_url

        try:
            from client.assistant.licensing import LicenseClient
        except ImportError as exc:
            print(f"[HATA] Lisans istemcisi yüklenemedi: {exc}")
            return False

        try:
            client = LicenseClient(base_url=server_url)
            data = client.start_trial()
        except Exception as exc:
            print(f"[HATA] Deneme sürümü başlatılamadı: {exc}")
            return False

        self._apply_license_response(data, fallback_key="", trial=True)
        expires = _parse_datetime(self.state.expires_at)
        if expires is None:
            expires = _now() + timedelta(days=TRIAL_LENGTH_DAYS)
            self.state.expires_at = expires.isoformat()
            self._save_state()
        print(f"Deneme sürümü {TRIAL_LENGTH_DAYS} gün boyunca aktif edildi. Bitiş tarihi: {expires.date()}")
        return True

    def _check_status(self) -> bool:
        server_url = self.get_server_url()
        if not server_url or not self.state.jwt:
            print("[HATA] Lisans durumu doğrulanamadı: sunucu adresi veya oturum belirteci eksik.")
            return False

        try:
            from client.assistant.licensing import LicenseClient

            client = LicenseClient(base_url=server_url, license_key=self.state.license_key or None)
            client.jwt = self.state.jwt
            payload = client.status()
        except Exception as exc:
            print(f"[HATA] Lisans durumu kontrolü başarısız: {exc}")
            return False

        status_value = payload.get("status") if isinstance(payload, dict) else None
        if status_value in {"revoked", "expired"}:
            self.state.status = str(status_value)
            if isinstance(payload, dict):
                expires = payload.get("expires_at")
                normalized = _parse_datetime(expires) if isinstance(expires, str) else None
                if normalized is not None:
                    self.state.expires_at = normalized.isoformat()
            self._save_state()
            print("[HATA] Lisans geçersiz hale geldi. Lütfen destekle iletişime geçin.")
            return False
        return True


def ensure_license(storage_dir: Optional[Path] = None, settings_path: Optional[Path] = None) -> LicenseState:
    """Convenience wrapper used by the voice entry point."""

    settings: Dict[str, Any] = {}
    if settings_path is not None:
        settings_file = Path(settings_path)
    else:
        settings_file = Path(__file__).resolve().parents[1] / "config" / "settings.json"
    if settings_file.exists():
        try:
            settings = json.loads(settings_file.read_text(encoding="utf-8"))
        except Exception:
            settings = {}
    manager = LicenseManager(storage_dir=storage_dir, settings=settings)
    return manager.ensure()


__all__ = ["LicenseManager", "LicenseState", "ensure_license"]
