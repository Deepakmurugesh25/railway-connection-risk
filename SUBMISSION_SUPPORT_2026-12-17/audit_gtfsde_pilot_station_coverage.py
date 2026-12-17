"""Download the free GTFS.DE regional timetable and audit pilot stop coverage."""

from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import csv
import io
import json
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile


URL = "https://download.gtfs.de/germany/rv_free/latest.zip"
FEED_PATH = (Path(__file__).resolve().parents[1] / "continuation" / "Phase 25 - Live Operational Validation/02_RAW_DATA/gtfsde_realtime_free_20261217T152248Z.pb")
OUT_DIR = FEED_PATH.parent
TARGET_NAMES = ("Hannover Hbf", "Hildesheim Hbf", "Göttingen")


def read_varint(data: bytes, pos: int) -> tuple[int, int]:
    value = 0
    shift = 0
    while True:
        if pos >= len(data) or shift >= 70:
            raise ValueError("Invalid protobuf varint")
        byte = data[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if not (byte & 0x80):
            return value, pos
        shift += 7


def fields(data: bytes):
    pos = 0
    while pos < len(data):
        tag, pos = read_varint(data, pos)
        number, wire = tag >> 3, tag & 7
        if number == 0:
            raise ValueError("Invalid protobuf field number 0")
        if wire == 0:
            value, pos = read_varint(data, pos)
        elif wire == 1:
            value = data[pos : pos + 8]
            pos += 8
        elif wire == 2:
            length, pos = read_varint(data, pos)
            value = data[pos : pos + length]
            pos += length
        elif wire == 5:
            value = data[pos : pos + 4]
            pos += 4
        else:
            raise ValueError(f"Unsupported protobuf wire type {wire}")
        if pos > len(data):
            raise ValueError("Truncated protobuf field")
        yield number, wire, value


def nested(data: bytes, field_number: int):
    return [value for number, wire, value in fields(data) if number == field_number and wire == 2]


def realtime_stop_ids(data: bytes) -> tuple[set[str], int, int]:
    stop_ids: set[str] = set()
    entity_count = 0
    trip_update_count = 0
    for number, wire, value in fields(data):
        if number == 2 and wire == 2:
            entity_count += 1
            for update in nested(value, 3):
                trip_update_count += 1
                for stop_update in nested(update, 2):
                    for snum, swire, svalue in fields(stop_update):
                        if snum == 4 and swire == 2 and svalue:
                            stop_ids.add(svalue.decode("utf-8", errors="replace"))
    return stop_ids, entity_count, trip_update_count


def main() -> None:
    retrieved = datetime.now(timezone.utc)
    req = Request(URL, headers={"User-Agent": "RailwayResearch/1.0"})
    with urlopen(req, timeout=60) as response:
        status = response.status
        content_type = response.headers.get("Content-Type")
        body = response.read()
        last_modified = response.headers.get("Last-Modified")

    if status != 200 or not body:
        raise RuntimeError(f"Static feed returned HTTP {status} with {len(body)} bytes")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    digest = sha256(body).hexdigest()
    zip_path = OUT_DIR / "gtfsde_regional_latest_20261217.zip"
    zip_path.write_bytes(body)

    with ZipFile(io.BytesIO(body)) as zf:
        stops_name = next((name for name in zf.namelist() if name.endswith("stops.txt")), None)
        if stops_name is None:
            raise RuntimeError("The static GTFS archive has no stops.txt")
        raw_stops = zf.read(stops_name).decode("utf-8-sig", errors="replace")
        rows = list(csv.DictReader(io.StringIO(raw_stops)))

    name_by_id = {row.get("stop_id", ""): row.get("stop_name", "") for row in rows}
    parent_by_id = {row.get("stop_id", ""): row.get("parent_station", "") for row in rows}
    active_stop_ids, entity_count, trip_update_count = realtime_stop_ids(FEED_PATH.read_bytes())

    targets = {}
    for target in TARGET_NAMES:
        station_ids = {sid for sid, name in name_by_id.items() if name.strip().casefold() == target.casefold()}
        covered_ids = station_ids | {
            sid for sid, parent in parent_by_id.items() if parent in station_ids
        }
        active = sorted(covered_ids & active_stop_ids)
        targets[target] = {
            "static_matching_stop_ids": sorted(station_ids),
            "static_stop_and_child_count": len(covered_ids),
            "live_stop_id_count_in_snapshot": len(active),
            "live_stop_ids_in_snapshot": active[:30],
        }

    manifest = {
        "source_url": URL,
        "source_page": "https://www.gtfs.de/en/feeds/de_rv/",
        "license_reference": "https://www.gtfs.de/en/feeds/",
        "retrieved_at_utc": retrieved.isoformat(),
        "http_status": status,
        "content_type": content_type,
        "last_modified": last_modified,
        "byte_count": len(body),
        "sha256": digest,
        "local_static_file": str(zip_path),
        "stops_table": stops_name,
        "static_stop_rows": len(rows),
        "realtime_snapshot": str(FEED_PATH),
        "realtime_entities": entity_count,
        "realtime_trip_updates": trip_update_count,
        "unique_realtime_stop_ids": len(active_stop_ids),
        "pilot_station_coverage": targets,
        "interpretation": "Coverage audit only. It does not derive all 15 frozen predictors, score the model, or evaluate passenger impact.",
    }
    manifest_path = OUT_DIR / "gtfsde_regional_pilot_station_audit_2026-12-17.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
