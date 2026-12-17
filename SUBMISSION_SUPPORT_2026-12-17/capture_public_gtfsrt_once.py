"""Capture one public GTFS-Realtime snapshot without credentials.

This is a connectivity/data-availability probe only. It does not create
prospective validation, passenger-outcome data, or model predictions.
"""

from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from urllib.request import Request, urlopen


URL = "https://realtime.gtfs.de/realtime-free.pb"
OUT_DIR = (Path(__file__).resolve().parents[1] / "continuation" / "Phase 25 - Live Operational Validation/02_RAW_DATA")


def main() -> None:
    retrieved = datetime.now(timezone.utc)
    stamp = retrieved.strftime("%Y%m%dT%H%M%SZ")
    req = Request(URL, headers={"User-Agent": "RailwayResearch/1.0"})
    with urlopen(req, timeout=30) as response:
        status = response.status
        content_type = response.headers.get("Content-Type")
        body = response.read()
        response_headers = {
            key: response.headers.get(key)
            for key in ("ETag", "Last-Modified", "Cache-Control")
            if response.headers.get(key) is not None
        }

    if status != 200 or not body:
        raise RuntimeError(f"Public feed returned HTTP {status} with {len(body)} bytes")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    digest = sha256(body).hexdigest()
    data_path = OUT_DIR / f"gtfsde_realtime_free_{stamp}.pb"
    data_path.write_bytes(body)

    parsed = {"protobuf_parse": "not attempted"}
    try:
        from google.transit import gtfs_realtime_pb2

        feed = gtfs_realtime_pb2.FeedMessage()
        feed.ParseFromString(body)
        stop_ids: set[str] = set()
        trip_updates = 0
        service_alerts = 0
        for entity in feed.entity:
            if entity.HasField("trip_update"):
                trip_updates += 1
                for stop_update in entity.trip_update.stop_time_update:
                    if stop_update.stop_id:
                        stop_ids.add(stop_update.stop_id)
            if entity.HasField("alert"):
                service_alerts += 1
        parsed = {
            "protobuf_parse": "success",
            "feed_timestamp_unix": feed.header.timestamp if feed.header.HasField("timestamp") else None,
            "entity_count": len(feed.entity),
            "trip_update_count": trip_updates,
            "service_alert_count": service_alerts,
            "unique_stop_id_count": len(stop_ids),
            "sample_stop_ids": sorted(stop_ids)[:40],
        }
    except Exception as exc:  # Keep the raw snapshot even if parser is unavailable.
        parsed = {"protobuf_parse": "unavailable_or_failed", "error": f"{type(exc).__name__}: {exc}"}

    manifest = {
        "source_url": URL,
        "source_name": "GTFS.DE free GTFS-Realtime stream",
        "license_reference": "https://www.gtfs.de/en/realtime/",
        "retrieved_at_utc": retrieved.isoformat(),
        "http_status": status,
        "content_type": content_type,
        "byte_count": len(body),
        "sha256": digest,
        "response_headers": response_headers,
        "local_snapshot": str(data_path),
        "interpretation": "One public feed snapshot; not prospective validation and not passenger-impact evidence.",
        **parsed,
    }
    manifest_path = OUT_DIR / f"gtfsde_realtime_free_{stamp}.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
