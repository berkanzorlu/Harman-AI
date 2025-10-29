from __future__ import annotations

import platform
import socket
import uuid
from typing import Any, Dict, Optional

import requests


class LicenseClient:
    """HTTP client for Harman AI license server."""

    def __init__(self, base_url: str, license_key: str | None = None, timeout: int = 8) -> None:
        self.base_url = base_url.rstrip("/")
        self.license_key = license_key or ""
        self.timeout = timeout
        self.jwt: Optional[str] = None

    def _endpoint(self, path: str) -> str:
        return f"{self.base_url}{path}"

    @staticmethod
    def _hwid() -> str:
        node = uuid.getnode()
        return f"{platform.system()}-{platform.release()}-{node:x}"

    @staticmethod
    def _ip() -> str:
        try:
            hostname = socket.gethostname()
            return socket.gethostbyname(hostname)
        except Exception:
            return "0.0.0.0"

    def verify(self) -> Dict[str, Any]:
        if not self.license_key:
            raise ValueError("Lisans anahtarı belirtilmedi")
        payload = {
            "license_key": self.license_key,
            "hwid": self._hwid(),
            "client_version": "harman-ai-desktop/1.0.0",
        }
        response = requests.post(self._endpoint("/v1/license/verify"), json=payload, timeout=self.timeout)
        response.raise_for_status()
        data = response.json()
        self.jwt = data.get("jwt")
        license_info = data.get("license") if isinstance(data, dict) else None
        if isinstance(license_info, dict):
            key = license_info.get("key")
            if isinstance(key, str) and key:
                self.license_key = key
        return data

    def start_trial(self, display_name: Optional[str] = None) -> Dict[str, Any]:
        payload = {
            "hwid": self._hwid(),
            "client_version": "harman-ai-desktop/1.0.0",
            "display_name": display_name,
        }
        response = requests.post(self._endpoint("/v1/license/trial"), json=payload, timeout=self.timeout)
        response.raise_for_status()
        data = response.json()
        self.jwt = data.get("jwt")
        license_info = data.get("license") if isinstance(data, dict) else None
        if isinstance(license_info, dict):
            key = license_info.get("key")
            if isinstance(key, str) and key:
                self.license_key = key
        return data

    def status(self) -> Dict[str, Any]:
        headers = {"Authorization": f"Bearer {self.jwt}"} if self.jwt else {}
        response = requests.get(self._endpoint("/v1/license/status"), headers=headers, timeout=self.timeout)
        response.raise_for_status()
        return response.json()

    def revoke_device(self, hwid: str) -> Dict[str, Any]:
        headers = {"Authorization": f"Bearer {self.jwt}"} if self.jwt else {}
        response = requests.delete(self._endpoint(f"/v1/license/device/{hwid}"), headers=headers, timeout=self.timeout)
        response.raise_for_status()
        return response.json()
