"""Check whether live GTFS-RT trip/stop identifiers join the matching static feed."""

from __future__ import annotations

from collections import defaultdict
import csv
import io
import json
from pathlib import Path
from zipfile import ZipFile


BASE = (Path(__file__).resolve().parents[1] / "continuation" / "Phase 25 - Live Operational Validation")
FEED = BASE / "02_RAW_DATA" / "gtfsde_realtime_free_20261217T152248Z.pb"
STATIC = BASE / "02_RAW_DATA" / "gtfsde_regional_latest_20261217.zip"
TARGETS = ("Hannover Hbf", "Hildesheim Hbf", "Göttingen")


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


def read_static():
    with ZipFile(STATIC) as zf:
        tables = {}
        for table in ("stops.txt", "trips.txt", "stop_times.txt", "routes.txt"):
            member = next(name for name in zf.namelist() if name.endswith(table))
            tables[table] = list(csv.DictReader(io.StringIO(zf.read(member).decode("utf-8-sig", errors="replace"))))
    stop_names = {r.get("stop_id", ""): r.get("stop_name", "").strip() for r in tables["stops.txt"]}
    stop_to_target = {}
    target_ids = {name.casefold(): set() for name in TARGETS}
    for stop_id, name in stop_names.items():
        for target in TARGETS:
            if name.casefold() == target.casefold():
                target_ids[target.casefold()].add(stop_id)
                stop_to_target[stop_id] = target
    trip_ids = {r.get("trip_id", "") for r in tables["trips.txt"]}
    route_by_id = {r.get("route_id", ""): r for r in tables["routes.txt"]}
    stop_times_by_trip = defaultdict(list)
    for row in tables["stop_times.txt"]:
        stop_times_by_trip[row.get("trip_id", "")].append(row)
    return target_ids, stop_to_target, trip_ids, route_by_id, stop_times_by_trip


def main() -> None:
    target_ids, stop_to_target, static_trip_ids, route_by_id, stop_times_by_trip = read_static()
    data = FEED.read_bytes()
    seen = {name: {"records": 0, "trip_ids": set(), "static_trip_matches": set(), "routes": set(), "scheduled_stop_time_matches": 0} for name in TARGETS}
    unknown_trip_ids = set()

    for number, wire, entity in fields(data):
        if number != 2 or wire != 2:
            continue
        for trip_update in nested(entity, 3):
            trip_id = ""
            route_id = ""
            for d in nested(trip_update, 1):
                for dnum, dwire, dvalue in fields(d):
                    if dnum == 1 and dwire == 2:
                        trip_id = dvalue.decode("utf-8", errors="replace")
                    elif dnum == 5 and dwire == 2:
                        route_id = dvalue.decode("utf-8", errors="replace")
            for stop_update in nested(trip_update, 2):
                stop_id = ""
                stop_sequence = None
                for snum, swire, svalue in fields(stop_update):
                    if snum == 4 and swire == 2:
                        stop_id = svalue.decode("utf-8", errors="replace")
                    elif snum == 1 and swire == 0:
                        stop_sequence = svalue
                station = stop_to_target.get(stop_id)
                if station is None:
                    continue
                row = seen[station]
                row["records"] += 1
                if trip_id:
                    row["trip_ids"].add(trip_id)
                    if trip_id in static_trip_ids:
                        row["static_trip_matches"].add(trip_id)
                        if trip_id in stop_times_by_trip:
                            candidates = stop_times_by_trip[trip_id]
                            if any(
                                (stop_id and st.get("stop_id") == stop_id)
                                or (stop_sequence is not None and st.get("stop_sequence") == str(stop_sequence))
                                for st in candidates
                            ):
                                row["scheduled_stop_time_matches"] += 1
                    else:
                        unknown_trip_ids.add(trip_id)
                if route_id in route_by_id:
                    route = route_by_id[route_id]
                    row["routes"].add(route.get("route_short_name", ""))

    result = {
        "live_snapshot": str(FEED),
        "static_timetable": str(STATIC),
        "static_stop_id_count_by_pilot": {k: len(v) for k, v in target_ids.items()},
        "static_trip_count": len(static_trip_ids),
        "static_stop_time_count": sum(map(len, stop_times_by_trip.values())),
        "per_station_live_to_static_trip_alignment": {
            station: {
                "realtime_stop_update_records": values["records"],
                "unique_realtime_trip_ids": len(values["trip_ids"]),
                "trip_ids_joining_static_timetable": len(values["static_trip_matches"]),
                "trip_id_match_fraction": (
                    len(values["static_trip_matches"]) / len(values["trip_ids"])
                    if values["trip_ids"] else None
                ),
                "matched_scheduled_stop_time_records": values["scheduled_stop_time_matches"],
                "sample_static_route_short_names": sorted(x for x in values["routes"] if x)[:20],
            }
            for station, values in seen.items()
        },
        "interpretation": "Identifier-alignment audit only; no model inputs, predictions, validation metrics, or passenger effects were produced.",
    }
    out = BASE / "02_RAW_DATA" / "gtfsde_trip_alignment_audit_2026-12-17.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
