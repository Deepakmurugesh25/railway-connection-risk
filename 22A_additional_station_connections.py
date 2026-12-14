"""Phase 22A: additional-station connection construction using audited Phase 07.
Run from thesis project root. No model fitting or changes to original files.
"""
from pathlib import Path
import hashlib, json, os, re, subprocess, sys, tempfile

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'PHASE_22A_STATION_CONNECTIONS'
B = ROOT / 'PHASE_21B_FEBRUARY_PREPROCESSING'
F = B / 'PROCESSED_DATASETS'
P = ROOT / 'PROCESSED_DATASETS'
ORIGINAL = ROOT / '07_passenger_connection_construction.py'
EXPECTED_SCRIPT = '895874baf1e43472746b480e0e93a33887c761f51ac5eec1fc94808f13485c26'
STATIONS = {'08000049':'Braunschweig Hbf', '08000050':'Bremen Hbf',
            '08002549':'Hamburg Hbf', '08098549':'Hamburg Hbf',
            '08003200':'Kassel-Wilhelmshöhe', '08006552':'Wolfsburg Hbf'}
EXPECTED_EVENTS = {'08000049':11894,'08000050':14153,'08002549':11995,
                   '08098549':34202,'08003200':6020,'08006552':3194}
KEY = ['eva','arrival_event_id','departure_event_id']

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()

def check(ok,msg):
    if not bool(ok): raise RuntimeError(msg)
    print('PASS:',msg,flush=True)

def adapt(text,source):
    if hashlib.sha256(text.encode()).hexdigest()!=EXPECTED_SCRIPT:
        raise RuntimeError('Original Phase 07 differs from audited version')
    old='source = folder / "train_event_outcomes.parquet"'
    check(text.count(old)==1,'Original input path identified')
    text=text.replace(old,'source = Path('+repr(str(source))+')')
    pattern=r"WHERE station_name IN \(\s*'Hannover Hbf',\s*'Hildesheim Hbf'\s*\)\s*OR station_name ILIKE 'G%ttingen'"
    ids=', '.join("'"+s+"'" for s in STATIONS)
    text,count=re.subn(pattern,"WHERE LPAD(CAST(eva AS VARCHAR), 8, '0') IN ("+ids+")",text)
    check(count==1,'Only original pilot station filter replaced')
    check((text.count("TIMESTAMP '2025-01-01'"),text.count("TIMESTAMP '2025-02-01'"))==(1,2),'Original month boundaries identified')
    text=text.replace("TIMESTAMP '2025-02-01'","TIMESTAMP '2025-03-01'").replace("TIMESTAMP '2025-01-01'","TIMESTAMP '2025-02-01'")
    compile(text,'adapted_phase07.py','exec')
    return text

def select(d,jan):
    import pandas as pd
    for c in KEY+['arrival_trip_id','departure_trip_id']: d[c]=d[c].astype('string')
    times=['arrival_planned_time','departure_planned_time','arrival_plan_snapshot','departure_plan_snapshot','arrival_update_snapshot','departure_update_snapshot','final_reported_arrival','final_reported_departure']
    for c in times: d[c]=pd.to_datetime(d[c])
    check(not d.duplicated(KEY).any(),'Unique candidate connection keys')
    check(d.scheduled_transfer_minutes.between(5,60).all(),'Original 5–60 minute transfer window')
    check(d.arrival_planned_time.ge('2025-02-01').all() and d.arrival_planned_time.lt('2025-03-01').all() and d.departure_planned_time.lt('2025-03-01').all(),'February candidate boundaries')
    check(d.missed_connection.notna().eq(d.outcome_quality.eq('eligible_outcome_proxy')).all() and d.missed_connection.dropna().isin([0,1]).all(),'Binary timing-based proxy label rules')
    d['prediction_time']=d.arrival_planned_time-pd.Timedelta(minutes=15)
    available=d.arrival_plan_snapshot.le(d.prediction_time)&d.departure_plan_snapshot.le(d.prediction_time)
    within=d.prediction_time.ge('2025-02-01')&d.prediction_time.lt('2025-03-01')
    labelled=d.missed_connection.isin([0,1])&d.outcome_quality.eq('eligible_outcome_proxy')
    preliminary=available&within&labelled
    d['label_available_time']=d[times[4:]].max(axis=1,skipna=False)
    complete=d[KEY+['arrival_trip_id','departure_trip_id','label_available_time']].notna().all(axis=1)
    jan=jan.astype('string')
    trips=set(jan.arrival_trip_id.dropna())|set(jan.departure_trip_id.dropna())
    overlap=d.arrival_trip_id.isin(trips)|d.departure_trip_id.isin(trips)
    final=preliminary&complete&~overlap
    selected=d.loc[final].copy()
    selected['missed_connection']=selected.missed_connection.astype(int)
    selected['split']='additional_station_test'
    check(not pd.MultiIndex.from_frame(selected[KEY]).isin(pd.MultiIndex.from_frame(jan[KEY])).any(),'No identical January ML connection keys')
    check(not selected.arrival_trip_id.isin(trips).any() and not selected.departure_trip_id.isin(trips).any(),'No shared January ML trip IDs')
    check(selected.missed_connection.nunique()==2,'Combined additional-station sample has both classes')
    report=d.assign(labelled=labelled,preliminary=preliminary,final=final,positive=final&d.missed_connection.eq(1),overlap_removed=preliminary&complete&overlap).groupby(['eva','station_name'],dropna=False).agg(candidates=('final','size'),eligible_labels=('labelled','sum'),preliminary=('preliminary','sum'),overlapping_trip_rows_removed=('overlap_removed','sum'),final_connections=('final','sum'),positive_proxy_labels=('positive','sum')).reset_index()
    return selected,report

def main():
    import pandas as pd
    if OUT.exists(): raise RuntimeError('Output exists; preserve or rename it before rerunning: '+str(OUT))
    source=F/'train_event_outcomes.parquet'
    summary_path=B/'february_preprocessing_summary.json'
    jan_path=P/'final_ml_dataset.parquet'
    net_path=P/'station_network_features.parquet'
    temporal_path=ROOT/'PHASE_21C_TEMPORAL_VALIDATION'/'temporal_validation_summary.json'
    sources=[source,summary_path,jan_path,net_path,temporal_path,ORIGINAL]
    before={str(p.relative_to(ROOT)):sha(p) for p in sources}
    feb=json.loads(summary_path.read_text(encoding='utf-8-sig'))
    temporal=json.loads(temporal_path.read_text(encoding='utf-8-sig'))
    check(all(sha(ROOT/k)==v for k,v in feb['source_hashes'].items()),'Phase 21B source hashes reproduced')
    check(all(sha(ROOT/k)==v for k,v in temporal['source_hashes'].items()),'Phase 21C source hashes reproduced')
    events=pd.read_parquet(source,columns=['eva','station_name']); events['eva']=events.eva.astype('string').str.zfill(8)
    check(len(events)==feb['processed_rows']['train_event_outcomes.parquet'],'February event count agrees with Phase 21B')
    observed=events.loc[events.eva.isin(STATIONS)].groupby('eva').size().to_dict()
    check(observed==EXPECTED_EVENTS,'All six station identifiers reproduce the availability-check event counts')
    print(events.loc[events.eva.isin(STATIONS)].groupby(['eva','station_name']).size().to_string(),flush=True)
    jan=pd.read_parquet(jan_path,columns=KEY+['arrival_trip_id','departure_trip_id'])
    check(set(STATIONS).isdisjoint(set(jan.eva.astype('string').str.zfill(8))),'All selected station IDs excluded from January supervised cohort')
    net=pd.read_parquet(net_path,columns=['eva']); check(set(STATIONS)<=set(net.eva.astype('string').str.zfill(8)),'All six IDs represented in frozen January network')
    stage=Path(tempfile.mkdtemp(prefix='PHASE_22A_WORK_',dir=ROOT))
    try:
        (stage/'PROCESSED_DATASETS').mkdir()
        dest=stage/'adapted_phase07.py'; dest.write_text(adapt(ORIGINAL.read_text(encoding='utf-8-sig'),source),encoding='utf-8')
        env=dict(os.environ,PYTHONIOENCODING='utf-8',PYTHONUTF8='1')
        with (stage/'connection_construction_log.txt').open('w',encoding='utf-8') as log:
            with subprocess.Popen([sys.executable,'-u',str(dest)],cwd=stage,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace') as proc:
                for line in proc.stdout: print(line.rstrip(),flush=True); log.write(line)
                check(proc.wait()==0,'Adapted Phase 07 completed')
        d=pd.read_parquet(stage/'PROCESSED_DATASETS'/'passenger_connections.parquet')
        check(set(d.eva.astype('string').str.zfill(8))<=set(STATIONS) and len(d)>0,'Only selected station identifiers present in candidates')
        selected,report=select(d,jan)
        report.to_csv(stage/'additional_station_coverage.csv',index=False)
        selected.to_parquet(stage/'eligible_station_connections.parquet',index=False)
        check(all(sha(ROOT/k)==v for k,v in before.items()),'Original scripts and input datasets unchanged')
        info={'station_ids':STATIONS,'station_event_counts':observed,'candidate_connections':len(d),'eligible_proxy_connections':int(d.missed_connection.notna().sum()),'final_connections':len(selected),'positive_proxy_labels':int(selected.missed_connection.sum()),'model_retraining_performed':False,'source_hashes':before,'limitations':['EVA identifiers retained separately, including two Hamburg Hbf identifiers; not six distinct physical stations.','Stations absent from supervised January sample but included in historical graph.','Outcomes are timing-based connection proxies, not observed passenger trips.','Additional stations are selected for availability; model evaluation not yet performed.']}
        (stage/'station_preprocessing_summary.json').write_text(json.dumps(info,indent=2,ensure_ascii=False),encoding='utf-8')
        print('\nADDITIONAL STATION COVERAGE\n'+report.to_string(index=False),flush=True)
        print('TOTAL CANDIDATES:',len(d),'FINAL CONNECTIONS:',len(selected),'POSITIVE LABELS:',int(selected.missed_connection.sum()),flush=True)
        stage.rename(OUT)
        print('OUTPUT:',OUT,flush=True)
        print('PHASE 22A COMPLETED - ORIGINAL FILES UNCHANGED - NO MODEL TRAINING',flush=True)
    except Exception:
        print('PARTIAL OUTPUTS:',stage,flush=True); raise

if __name__=='__main__': main()
