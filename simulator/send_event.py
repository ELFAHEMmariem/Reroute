"""Fire simulated travel-disruption events at the n8n webhook.  Usage: python send_event.py --all | --file events/delay_connection.json"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

import httpx

URL = os.getenv("REROUTE_WEBHOOK", "http://localhost:5678/webhook/reroute-event")
KEY = os.getenv("REROUTE_WEBHOOK_KEY", "change-me")


def send(path: Path) -> None:
    r = httpx.post(URL, json=json.loads(path.read_text(encoding="utf-8")), headers={"X-Reroute-Key": KEY}, timeout=120)
    print(f"{path.name:26} -> HTTP {r.status_code}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--file")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    files = sorted(Path(__file__).parent.joinpath("events").glob("*.json")) if a.all else [Path(a.file)] if a.file else []
    if not files:
        sys.exit("Use --all or --file <event.json>")
    for f in files:
        send(f)
        time.sleep(2)
