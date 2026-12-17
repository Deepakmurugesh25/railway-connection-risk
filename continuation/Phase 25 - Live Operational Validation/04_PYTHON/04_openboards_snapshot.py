"""Capture one authenticated, read-only Deutsche Bahn OpenBoards departure snapshot."""
import argparse
import datetime as dt
import hashlib
import json
import os
import urllib.error
import urllib.request
import uuid
from pathlib import Path

class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Prevent API headers being forwarded to another URL."""
    def redirect_request(self, *args, **kwargs):
        return None


BASE = "https://apis.deutschebahn.com/db-api-marketplace/apis/open-boards/v1"

parser = argparse.ArgumentParser()
parser.add_argument("--eva", default="8000152", help="Station EVA number; defaults to Hannover Hbf")
args = parser.parse_args()
if not args.eva.isdigit():
    parser.error("EVA number must contain digits only")
client_id = os.getenv("DB_CLIENT_ID")
api_key = os.getenv("DB_API_KEY")
if not client_id or not api_key:
    parser.error("Credentials must be supplied through the secure local PowerShell prompt")

requested_at = dt.datetime.now(dt.timezone.utc)
body = {
    "stopPlaceOrStation": {"evaNumbers": [args.eva]},
    "timeWindow": {"timeStart": requested_at.isoformat(timespec="seconds")},
    "maxViaStops": 3,
    "maxEntriesPerTransportType": 10,
    "languages": ["deu"],
}
request = urllib.request.Request(
    BASE + "/departures",
    data=json.dumps(body).encode("utf-8"),
    headers={
        "DB-Client-Id": client_id,
        "DB-Api-Key": api_key,
        "Accept": "application/json",
        "Content-Type": "application/json",
    },
    method="POST",
)
print("Submitting one read-only OpenBoards request...", flush=True)
try:
    with urllib.request.build_opener(NoRedirect).open(request, timeout=15) as response:
        raw = response.read()
        status = response.status
        content_type = response.headers.get("Content-Type", "")
        request_id = response.headers.get("X-Request-Id") or response.headers.get("X-Correlation-Id")
except urllib.error.HTTPError as error:
    print(f"HTTP {error.code}. Response omitted for privacy.")
    if error.code == 401:
        print("Check that both headers use the matching client ID/key pair, that the app has an active OpenBoards subscription, and that this production endpoint matches that subscription.")
    raise SystemExit(1)
except urllib.error.URLError as error:
    print(f"Connection failed: {error.reason}")
    raise SystemExit(2)

received_at = dt.datetime.now(dt.timezone.utc)
phase_root = Path(__file__).resolve().parents[1]
dest = phase_root / "02_RAW_DATA"
dest.mkdir(exist_ok=True)
name = received_at.strftime("%Y%m%dT%H%M%S%fZ") + "_" + uuid.uuid4().hex
payload_path = dest / (name + ".json")
payload_path.write_bytes(raw)
metadata = {
    "source": "Deutsche Bahn DB API Marketplace, OpenBoards",
    "endpoint": BASE + "/departures",
    "method": "POST",
    "station_eva": args.eva,
    "request_body": body,
    "requested_at_utc": requested_at.isoformat(),
    "received_at_utc": received_at.isoformat(),
    "status": status,
    "content_type": content_type,
    "request_id": request_id,
    "sha256": hashlib.sha256(raw).hexdigest(),
    "bytes": len(raw),
}
metadata_path = dest / (name + ".metadata.json")
metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"status": status, "station_eva": args.eva, "bytes": len(raw), "sha256": metadata["sha256"], "request_id": request_id, "payload": str(payload_path), "metadata": str(metadata_path)}, ensure_ascii=False, indent=2))
