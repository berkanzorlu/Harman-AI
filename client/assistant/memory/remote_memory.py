from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

import requests


class MemoryClient:
    def __init__(self, base_url: str, jwt_provider: Callable[[], str], timeout: int = 8) -> None:
        self.base_url = base_url.rstrip("/")
        self.jwt_provider = jwt_provider
        self.timeout = timeout

    def _headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self.jwt_provider()}"}

    def _endpoint(self, path: str) -> str:
        return f"{self.base_url}{path}"

    def query(
        self,
        scope: str,
        keys: Optional[List[str]] = None,
        tags: Optional[List[str]] = None,
        limit: int = 100,
        after: Optional[int] = None,
    ) -> Dict[str, Any]:
        params: Dict[str, Any] = {"scope": scope, "limit": limit}
        if keys:
            params["keys"] = ",".join(keys)
        if tags:
            params["tags"] = ",".join(tags)
        if after is not None:
            params["after"] = after
        response = requests.get(self._endpoint("/v1/memory/query"), params=params, headers=self._headers(), timeout=self.timeout)
        response.raise_for_status()
        return response.json()

    def upsert(self, items: List[Dict[str, Any]]) -> Dict[str, Any]:
        payload = {"items": items}
        response = requests.post(self._endpoint("/v1/memory/upsert"), json=payload, headers=self._headers(), timeout=self.timeout)
        response.raise_for_status()
        return response.json()
