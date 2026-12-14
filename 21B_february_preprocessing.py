"""Phase 21B: reproduce audited January preprocessing for February in isolation.
No model fitting, no changes to January files. Run from thesis project root.
"""
from pathlib import Path
import hashlib, json, os, re, subprocess, sys, tempfile

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'PHASE_21B_FEBRUARY_PREPROCESSING'
NAMES = ['04_data_cleaning_integration.py', '05_train_event_outcomes.py', '07_passenger_connection_construction.py']
EXPECTED = {'04_data_cleaning_integration.py': '88e54b4ad4284959b3949d83a8a294ce624db4763c336a8e98248be6e02a5be6', '05_train_event_outcomes.py': '3afac4065e1067542e7fa2a5a9c8bfde0f751377e42e442eecfe609d5d4f6ca0', '07_passenger_connection_construction.py': '895874baf1e43472746b480e0e93a33887c761f51ac5eec1fc94808f13485c26'}
FILES = {kind: ROOT / 'DATASETS' / 'FEBRUARY_2025' / kind.upper() / 'data-2025-02.parquet' for kind in ('plan', 'change')}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)
    print('PASS:', message, flush=True)


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def adapt(name, text, files):
    if hashlib.sha256(text.encode()).hexdigest() != EXPECTED[name]:
        raise RuntimeError('Original script differs from audited version: ' + name)
    if name == NAMES[0]:
        pattern = r'files = list\(\(root / "DATASETS"\).rglob\("\*\.parquet"\)\)\s*planned = next\(.*?\)\s*changed = next\(.*?\)\s*(?=# 2\.)'
        replacement = 'planned = Path(' + repr(str(files['plan'])) + ')\nchanged = Path(' + repr(str(files['change'])) + ')\n\n'
        text, count = re.subn(pattern, lambda _: replacement, text, flags=re.S)
        if count != 1:
            raise RuntimeError('Input-path adaptation failed')
        text = text.replace('January 2025', 'February 2025')
    if name in (NAMES[0], NAMES[2]):
        old_counts = (2, 2) if name == NAMES[0] else (1, 2)
        if (text.count("TIMESTAMP '2025-01-01'"), text.count("TIMESTAMP '2025-02-01'")) != old_counts:
            raise RuntimeError('Unexpected month boundary count: ' + name)
        text = text.replace("TIMESTAMP '2025-02-01'", "TIMESTAMP '2025-03-01'").replace("TIMESTAMP '2025-01-01'", "TIMESTAMP '2025-02-01'")
    compile(text, name, 'exec')
    return text


def main():
    if OUT.exists():
        raise RuntimeError('Output already exists; preserve or rename it before rerunning: ' + str(OUT))
    import pyarrow.parquet as pq
    import duckdb
    import pandas as pd
    for kind, columns, rows, size in [('plan', 26, 2010079, 65249055), ('change', 41, 3705154, 60084958)]:
        path = FILES[kind]
        require(path.is_file(), str(path))
        meta = pq.ParquetFile(path)
        require(path.stat().st_size == size and meta.metadata.num_rows == rows and len(meta.schema_arrow.names) == columns, kind + ' file matches previously checked size, rows and column count')
    sources = {n: (ROOT/n).read_text(encoding='utf-8-sig') for n in NAMES}
    adapted = {n: adapt(n, sources[n], FILES) for n in NAMES}
    require(True, 'Original preprocessing scripts match the audited versions; adapted copies compile')
    before = {str(p.relative_to(ROOT)): sha(p) for p in list(FILES.values()) + [ROOT/n for n in NAMES]}
    stage = Path(tempfile.mkdtemp(prefix='PHASE_21B_WORK_', dir=ROOT))
    print('ISOLATED WORK DIRECTORY:', stage, flush=True)
    try:
        for n in NAMES:
            dest = stage / n
            dest.write_text(adapted[n], encoding='utf-8')
            env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
            print('\nRUNNING:', n, flush=True)
            with (stage / (Path(n).stem + '_log.txt')).open('w', encoding='utf-8') as log:
                with subprocess.Popen([sys.executable, '-u', str(dest)], cwd=stage, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace') as proc:
                    for line in proc.stdout:
                        print(line.rstrip(), flush=True)
                        log.write(line)
                    if proc.wait() != 0:
                        raise RuntimeError('Preprocessing failed: ' + n)
        processed = stage / 'PROCESSED_DATASETS'
        counts = {n: pq.ParquetFile(processed/n).metadata.num_rows for n in ['regional_planned_events.parquet','integrated_railway_events.parquet','train_event_outcomes.parquet','passenger_connections.parquet']}
        require(all(v > 0 for v in counts.values()), 'All four February processed datasets are nonempty')
        require(counts['regional_planned_events.parquet'] == counts['train_event_outcomes.parquet'], 'One outcome row per consolidated regional event (count check)')
        d = pd.read_parquet(processed/'passenger_connections.parquet', columns=['eva','arrival_event_id','departure_event_id','station_name','arrival_planned_time','departure_planned_time','arrival_plan_snapshot','departure_plan_snapshot','outcome_quality','missed_connection','scheduled_transfer_minutes'])
        require(not d.duplicated(['eva','arrival_event_id','departure_event_id']).any(), 'Unique candidate connection keys')
        a = pd.to_datetime(d.arrival_planned_time); dep = pd.to_datetime(d.departure_planned_time)
        require((a.ge('2025-02-01') & a.lt('2025-03-01') & dep.lt('2025-03-01')).all(), 'February-only candidate time boundaries')
        require(d.scheduled_transfer_minutes.between(5,60).all(), 'Original 5-60 minute transfer window')
        eligible = d.outcome_quality.eq('eligible_outcome_proxy')
        require(d.missed_connection.notna().eq(eligible).all() and d.loc[eligible,'missed_connection'].isin([0,1]).all(), 'Label availability and binary proxy outcomes')
        cutoff = a - pd.Timedelta(minutes=15)
        available = pd.to_datetime(d.arrival_plan_snapshot).le(cutoff) & pd.to_datetime(d.departure_plan_snapshot).le(cutoff)
        preliminary = eligible & available & cutoff.ge('2025-02-01')
        summary = {'processed_rows':counts,'eligible_proxy_connections':int(eligible.sum()),'positive_proxy_connections':int(d.missed_connection.eq(1).sum()),'both_schedules_available_at_15_minutes':int(available.sum()),'preliminary_eligible_and_available':int(preliminary.sum()),'preliminary_positive_proxy_labels':int((preliminary & d.missed_connection.eq(1)).sum()),'source_hashes':before,'duckdb_version':duckdb.__version__,'model_retraining_performed':False,'limitations':'Preliminary availability only; January-frozen graph, feature reconstruction and model evaluation not performed. Historical proxy labels are not observed passenger trips.'}
        d.assign(eligible=eligible, preliminary=preliminary, positive=d.missed_connection.eq(1)).groupby('station_name',dropna=False).agg(candidates=('eligible','size'),eligible=('eligible','sum'),preliminary=('preliminary','sum'),positive=('positive','sum')).to_csv(stage/'february_station_coverage.csv')
        require(all(sha(ROOT/p)==v for p,v in before.items()), 'Input datasets and original scripts unchanged')
        (stage/'february_preprocessing_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
        (stage/'february_preprocessing_report.txt').write_text(json.dumps(summary,indent=2),encoding='utf-8')
        stage.rename(OUT)
        print(json.dumps({k:v for k,v in summary.items() if k!='source_hashes'},indent=2),flush=True)
        print('OUTPUT:', OUT, flush=True)
        print('PHASE 21B COMPLETED - ORIGINAL FILES UNCHANGED - NO MODEL TRAINING',flush=True)
    except Exception:
        print('FAILED; isolated partial outputs retained at:',stage,flush=True)
        raise

if __name__ == '__main__':
    main()
