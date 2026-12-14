"""Phase 18A: cutoff-safe feature audit on the original ML cohort.
Run from thesis project root. No model fitting; original files read-only.
"""
from pathlib import Path
import hashlib
import json
import sys
import pandas as pd
import numpy as np

KEY = ['eva','arrival_event_id','departure_event_id']
NUM = ['scheduled_transfer_minutes','arrival_hour','departure_hour','day_of_week','is_weekend','is_peak_hour','hour_sin','hour_cos']
CAT = ['eva','arrival_train_type','departure_train_type','platform_group']
NET = ['in_degree','out_degree','in_degree_centrality','out_degree_centrality','betweenness_centrality','pagerank','incoming_service_frequency','outgoing_service_frequency','historical_station_events','network_available']
UP = ['upstream_available','upstream_sequence_gap','upstream_scheduled_travel_minutes']
SPLITS = ['train','validation','test']
START = {'train':'2025-01-08','validation':'2025-01-22','test':'2025-01-27'}
END = {'train':'2025-01-22','validation':'2025-01-27','test':'2025-02-01'}
HORIZONS = [15,30,45,60]

def check(ok,msg):
    if not bool(ok): raise ValueError(msg)
    print('PASS:',msg,flush=True)

def digest(path):
    with path.open('rb') as f:
        h=hashlib.sha256()
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()

def prepare_planned(p):
    p=p.copy()
    ids=p['id'].astype('string').str.extract(r'^(.*)-([0-9]+)$')
    p['trip_id']=ids[0]; p['stop_sequence']=pd.to_numeric(ids[1],errors='coerce')
    p['stop_eva']=p['eva'].astype('string')
    p['plan_snapshot']=pd.to_datetime(p['snapshot_timestamp'])
    a=pd.to_datetime(p['arrival_planned_time']); d=pd.to_datetime(p['departure_planned_time'])
    p['stop_start']=a.combine_first(d); p['stop_end']=d.combine_first(a)
    cols=['trip_id','stop_sequence','stop_eva','plan_snapshot','stop_start','stop_end']
    p=p[cols].dropna(); return p[p.stop_end>=p.stop_start].drop_duplicates()

def upstream(data,p):
    keys=['arrival_event_id','arrival_trip_id','eva','prediction_time','arrival_planned_time']
    q=data[keys].drop_duplicates().reset_index(drop=True)
    q['qid']=q.index
    q['current_sequence']=pd.to_numeric(q['arrival_event_id'].str.extract(r'-([0-9]+)$',expand=False),errors='coerce')
    j=q.merge(p,left_on='arrival_trip_id',right_on='trip_id',how='inner')
    j=j[(j.plan_snapshot<=j.prediction_time)&(j.eva!=j.stop_eva)&(j.stop_sequence<j.current_sequence)&(j.stop_end<=j.arrival_planned_time)].copy()
    j['upstream_sequence_gap']=j.current_sequence-j.stop_sequence
    j['upstream_scheduled_travel_minutes']=(j.arrival_planned_time-j.stop_end).dt.total_seconds()/60
    j=j[j.upstream_sequence_gap.eq(j.groupby('qid').upstream_sequence_gap.transform('min'))]
    j=j[j.groupby('qid').stop_eva.transform('nunique').eq(1)]
    j=j[j.plan_snapshot.eq(j.groupby('qid').plan_snapshot.transform('max'))]
    # Reject conflicting tied snapshots instead of arbitrarily selecting one.
    j=j[j.groupby('qid').upstream_scheduled_travel_minutes.transform('nunique').eq(1)]
    j=j.drop_duplicates('qid')
    if not j.empty and not j.plan_snapshot.le(j.prediction_time).all(): raise ValueError('Late upstream snapshot')
    q=q.merge(j[['qid','stop_eva','plan_snapshot','upstream_sequence_gap','upstream_scheduled_travel_minutes']],on='qid',how='left',validate='one_to_one')
    q=q.rename(columns={'stop_eva':'upstream_eva','plan_snapshot':'upstream_snapshot'})
    q['upstream_available']=q.upstream_eva.notna().astype(int)
    return data.merge(q.drop(columns=['qid','current_sequence']),on=keys,how='left',validate='many_to_one')

def main():
    root=Path(__file__).resolve().parent; folder=root/'PROCESSED_DATASETS'; out=root/'PHASE_18A_HORIZON_AUDIT'
    if out.exists(): raise SystemExit('Output already exists. Preserve it or rename it before rerunning.')
    paths=[folder/'final_ml_dataset.parquet',folder/'passenger_connections.parquet',folder/'regional_planned_events.parquet']
    before={str(p.name):digest(p) for p in paths}
    f=pd.read_parquet(paths[0]); c=pd.read_parquet(paths[1],columns=KEY+['arrival_plan_snapshot','departure_plan_snapshot','arrival_planned_time','departure_planned_time','missed_connection','arrival_update_snapshot','departure_update_snapshot','final_reported_arrival','final_reported_departure'])
    for x in (f,c):
        for k in KEY: x[k]=x[k].astype('string')
    for k in ['arrival_trip_id','departure_trip_id']: f[k]=f[k].astype('string')
    check(len(f)==47153 and not f.duplicated(KEY).any() and not c.duplicated(KEY).any(),'Original ML cohort and unique keys')
    # Keep original cohort metadata and only explicitly whitelisted predictors.
    meta=KEY+['station_name','arrival_trip_id','departure_trip_id','arrival_planned_time','departure_planned_time','prediction_time','split','missed_connection']
    use=list(dict.fromkeys(meta+NUM+CAT+NET))
    old=f[KEY+UP].copy()
    x=f[use].merge(c,on=KEY,how='left',validate='one_to_one',suffixes=('','_source'),indicator=True)
    check(x['_merge'].eq('both').all() and len(x)==47153,'All original ML records matched')
    for k in ['arrival_planned_time','departure_planned_time']:
        x[k]=pd.to_datetime(x[k]); check(x[k].eq(pd.to_datetime(x[k+'_source'])).all(),k+' agrees with source')
    check(x.missed_connection.eq(x.missed_connection_source).all(),'Outcome labels agree with original candidates')
    check(pd.to_datetime(x.prediction_time).eq(x.arrival_planned_time-pd.Timedelta(minutes=15)).all(),'Original 15-minute cutoff reproduced')
    for k in ['arrival_plan_snapshot','departure_plan_snapshot','arrival_update_snapshot','departure_update_snapshot','final_reported_arrival','final_reported_departure']: x[k]=pd.to_datetime(x[k])
    label_time=x[['arrival_update_snapshot','departure_update_snapshot','final_reported_arrival','final_reported_departure']].max(axis=1,skipna=False)
    check((label_time.notna() & ((x.split=='test') | (label_time<pd.to_datetime(x.split.map(END))))).all(),'Original train/validation label boundary checks reproduced')
    trip=pd.concat([x[['arrival_trip_id','split']].rename(columns={'arrival_trip_id':'trip'}),x[['departure_trip_id','split']].rename(columns={'departure_trip_id':'trip'})])
    check(trip.groupby('trip').split.nunique().max()==1,'No trip spans original splits')
    p=prepare_planned(pd.read_parquet(paths[2],columns=['id','eva','snapshot_timestamp','arrival_planned_time','departure_planned_time']))
    p=p[p.trip_id.isin(x.arrival_trip_id.unique())]
    rows=[]; frames=[]; prev=None
    for h in HORIZONS:
        t=x.arrival_planned_time-pd.Timedelta(minutes=h)
        mask=(x.arrival_plan_snapshot<=t)&(x.departure_plan_snapshot<=t)&(t>=pd.to_datetime(x.split.map(START)))&(t<pd.to_datetime(x.split.map(END)))
        if prev is not None: check(not (mask & ~prev).any(),f'{h} minute cohort nested in previous horizon')
        prev=mask
        d=x.loc[mask,use+['arrival_plan_snapshot','departure_plan_snapshot']].copy(); d['prediction_time']=t[mask]; d['horizon_minutes']=h
        if len(d):
            d=upstream(d,p)
            check(len(d)==mask.sum() and not d.duplicated(KEY).any(),f'{h} minute feature construction preserved unique records')
            check(((d.upstream_snapshot.isna())|(d.upstream_snapshot<=d.prediction_time)).all(),f'{h} minute upstream timestamps pass cutoff')
            if h==15:
                z=d.merge(old,on=KEY,suffixes=('','_old'),validate='one_to_one')
                for k in UP:
                    print('15-minute comparison:',k,'mismatches:',int((~np.isclose(pd.to_numeric(z[k]),pd.to_numeric(z[k+'_old']),equal_nan=True)).sum()),flush=True)
            frames.append(d)
        for s in SPLITS:
            a=d[d.split==s]; n=len(a); pos=int(a.missed_connection.sum())
            rows.append({'horizon_minutes':h,'split':s,'connections':n,'positive_proxy_labels':pos,'positive_rate':pos/n if n else None,'upstream_available':int(a.upstream_available.sum()) if n else 0,'upstream_coverage':float(a.upstream_available.mean()) if n else None,'test_days':a.prediction_time.dt.normalize().nunique() if s=='test' else None})
    audit=pd.DataFrame(rows)
    check(audit.loc[audit.horizon_minutes.eq(15),'connections'].tolist()==[27663,9022,10468],'15-minute original sample sizes reproduced')
    check(audit.loc[audit.horizon_minutes.eq(60),'connections'].sum()==0,'60-minute unavailability reproduced')
    check(before=={str(p.name):digest(p) for p in paths},'Original source files unchanged')
    out.mkdir()
    audit.to_csv(out/'horizon_feature_coverage.csv',index=False)
    pd.concat(frames,ignore_index=True).to_parquet(out/'horizon_features.parquet',index=False)
    (out/'feature_policy.json').write_text(json.dumps({'baseline_numeric':NUM,'baseline_categorical':CAT,'historical_station_network':NET,'recomputed_upstream_schedule':UP,'target':'missed_connection','metadata_not_predictors':['prediction_time','horizon_minutes','arrival_plan_snapshot','departure_plan_snapshot','upstream_snapshot','upstream_eva','split','station_name','arrival_event_id','departure_event_id','arrival_trip_id','departure_trip_id','arrival_planned_time','departure_planned_time'],'source_sha256':before,'scope':'Original ML cohort only; earlier cutoff subsets; train/validation/test dates retained. Historical station network from Jan 1–7 per Phase 10. Only recorded schedule snapshot availability, not verified live availability. No new models trained. Tied contradictory upstream travel times excluded. Original cohort and earlier EDA were previously examined; not external validation.'},indent=2),encoding='utf-8')
    print('\nHORIZON FEATURE COVERAGE\n',audit.to_string(index=False),sep='')
    print('\nOUTPUT:',out,'\nPHASE 18A COMPLETED - NO MODEL TRAINING',flush=True)

if __name__=='__main__':
    main()
