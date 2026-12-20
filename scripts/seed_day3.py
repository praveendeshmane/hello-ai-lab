"""Load this lab's fictional text files via the local ingestion API."""
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000/api/v1/rag/documents"
TITLES = {
    "01_fleet_monitoring.txt": "Aurora Fleet Monitoring Policy",
    "02_release_policy.txt": "Aurora Release Policy",
    "03_support_policy.txt": "Aurora Support Policy",
}

with httpx.Client(timeout=180, trust_env=False) as client:
    for name, title in TITLES.items():
        content = (ROOT / "sample_docs" / name).read_text(encoding="utf-8")
        response = client.post(URL, json={"title": title, "content": content})
        response.raise_for_status()
        print(response.json())
