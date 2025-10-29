from __future__ import annotations

from typing import Any, Dict, Optional

import requests


class EventClient:
    """Simple HTTP client for sending telemetry events to Harman Cloud."""

    def __init__(self, base_url: str, jwt: str, timeout: int = 8) -> None:
        self.base_url = base_url.rstrip("/")
        self.jwt = jwt
        self.timeout = timeout

    def _endpoint(self, path: str) -> str:
        return f"{self.base_url}{path}"

    def publish(self, event_type: str, payload: Dict[str, Any], device_hwid: Optional[str] = None) -> Dict[str, Any]:
        headers = {"Authorization": f"Bearer {self.jwt}"}
        body: Dict[str, Any] = {"type": event_type, "payload": payload}
        if device_hwid:
            body["device_hwid"] = device_hwid
        response = requests.post(self._endpoint("/v1/events"), json=body, headers=headers, timeout=self.timeout)
        response.raise_for_status()
        return response.json() if response.content else {}


__all__ = ["EventClient"]
