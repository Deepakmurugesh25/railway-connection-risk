"""Recheck the local supplementary copies offline, without modifying study evidence."""
from pathlib import Path
import contextlib, csv, hashlib, io, json, runpy, tempfile, zipfile

root = Path(__file__).resolve().parents[1]
folder = root / 'data/auxiliary'
original = root / 'continuation/Phase 25 - Live Operational Validation/02_RAW_DATA'
scripts = root / 'SUBMISSION_SUPPORT_2026-12-17'

def check(condition, message):
    if not condition:
        raise ValueError(message)

def read(name):
    with (folder / name).open(encoding='utf-8-sig', newline='') as fp:
        return list(csv.DictReader(fp))

def main():
    rows = read('supplement_manifest.csv')
    check(len(rows) == 3, 'Manifest size')
    for row in rows:
        path = folder / row['name']
        check(path.parent == folder and path.stat().st_size == int(row['bytes']), 'File size')
        check(hashlib.sha256(path.read_bytes()).hexdigest() == row['sha256'], 'File digest')
    series = read('Hannover_long_distance_context_2016_2024.csv')
    annual = [(int(r['year']), int(r['passenger_weighted_connection_success_pct'])) for r in series]
    check(annual == list(zip(range(2016, 2025), [88,88,85,88,89,86,83,83,81])), 'Table C.5')
    plan = folder / 'GTFS_DE_regional_20261217_no_contacts.zip'
    live = folder / 'GTFS_DE_20261217T152248Z_trip_updates.pb'
    align = runpy.run_path(str(scripts/'audit_gtfsde_trip_alignment.py'))
    cover = runpy.run_path(str(scripts/'audit_gtfsde_pilot_station_coverage.py'))
    ids, entities, trips = cover['realtime_stop_ids'](live.read_bytes())
    ref = json.loads((original/'gtfsde_regional_pilot_station_audit_2026-12-17.json').read_text('utf-8'))
    check(entities == trips == ref['realtime_trip_updates'], 'Update count')
    check(len(ids) == ref['unique_realtime_stop_ids'], 'Stop ID count')
    with zipfile.ZipFile(plan) as archive:
        stops = list(csv.DictReader(io.StringIO(archive.read('stops.txt').decode('utf-8-sig'))))
    for station, item in ref['pilot_station_coverage'].items():
        parents = {s['stop_id'] for s in stops if s['stop_name'].strip().casefold() == station.casefold()}
        present = parents | {s['stop_id'] for s in stops if s['parent_station'] in parents}
        check(len(present) == item['static_stop_and_child_count'], station)
        check(sorted(ids & present) == item['live_stop_ids_in_snapshot'], station)
    # Redirect the original diagnostic script's output to a scratch directory.
    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)
        (base/'02_RAW_DATA').mkdir()
        align['main'].__globals__.update(BASE=base, FEED=live, STATIC=plan)
        with contextlib.redirect_stdout(io.StringIO()):
            align['main']()
        name = 'gtfsde_trip_alignment_audit_2026-12-17.json'
        old = json.loads((original/name).read_text('utf-8'))
        new = json.loads((base/'02_RAW_DATA'/name).read_text('utf-8'))
        for field in ('static_stop_id_count_by_pilot','static_trip_count','static_stop_time_count','per_station_live_to_static_trip_alignment'):
            check(old[field] == new[field], field)
    print('PASS | 3 supplemental files, 120273 trip updates, 3 station coverage and alignment checks, 9 annual long-distance values. No regional passenger effect measured.')

if __name__ == '__main__':
    main()
