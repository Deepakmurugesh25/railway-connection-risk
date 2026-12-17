"""Read stop identifiers from a GTFS-Realtime protobuf without dependencies."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path


FEED = (Path(__file__).resolve().parents[1] / "continuation" / "Phase 25 - Live Operational Validation/02_RAW_DATA/gtfsde_realtime_free_20261217T152248Z.pb")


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


def main() -> None:
    raw = FEED.read_bytes()
    entity_count = 0
    trip_update_count = 0
    stop_ids: Counter[str] = Counter()
    feed_timestamp = None

    for number, wire, value in fields(raw):
        if number == 1 and wire == 2:  # FeedHeader.timestamp
            for hnum, hwire, hvalue in fields(value):
                if hnum == 3 and hwire == 0:
                    feed_timestamp = hvalue
        if number == 2 and wire == 2:  # FeedEntity
            entity_count += 1
            for update in nested(value, 3):  # FeedEntity.trip_update
                trip_update_count += 1
                for stop_update in nested(update, 2):  # TripUpdate.stop_time_update
                    for snum, swire, svalue in fields(stop_update):
                        if snum == 4 and swire == 2 and svalue:
                            stop_ids[svalue.decode("utf-8", errors="replace")] += 1

    result = {
        "feed_file": str(FEED),
        "feed_timestamp_unix": feed_timestamp,
        "entity_count": entity_count,
        "trip_update_count": trip_update_count,
        "unique_stop_id_count": len(stop_ids),
        "stop_ids_matching_pilot_words": {
            "hannover": {k: v for k, v in stop_ids.items() if "hannover" in k.casefold()},
            "hildesheim": {k: v for k, v in stop_ids.items() if "hildesheim" in k.casefold()},
            "goettingen": {k: v for k, v in stop_ids.items() if any(x in k.casefold() for x in ("göttingen", "goettingen"))},
        },
        "sample_stop_ids": stop_ids.most_common(30),
        "note": "GTFS-RT stop_id values are not station names; this check alone cannot establish pilot-station coverage without the matching static GTFS stops table.",
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
