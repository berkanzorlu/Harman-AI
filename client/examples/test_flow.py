"""Minimal example showing license + memory client usage."""

from assistant.licensing.license_client import LicenseClient
from assistant.memory.remote_memory import MemoryClient


def run_demo() -> None:
    base_url = "http://localhost:8000"
    license_key = "DEMO-KEY-123"

    license_client = LicenseClient(base_url=base_url, license_key=license_key)
    verification = license_client.verify()
    print("Verified license for user", verification["user_id"])

    memory_client = MemoryClient(base_url=base_url, jwt_provider=lambda: license_client.jwt or "")

    global_items = memory_client.query(scope="GLOBAL", tags=["commands"])
    print("Fetched", len(global_items.get("items", [])), "global items")

    memory_client.upsert(
        [
            {
                "scope": "USER",
                "key": "wake_word",
                "value": {"text": "Harman"},
                "tags": ["prefs"],
                "visibility": "private",
            }
        ]
    )
    print("Stored custom wake word")


if __name__ == "__main__":
    run_demo()
