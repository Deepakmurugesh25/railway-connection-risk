"""Post-hoc timing replay on two separate shadow batches. Local reads only, no dispatch.
Run from the thesis workspace. Dependency: original Phase 24B script, pandas, numpy, matplotlib.
"""
import json,csv,hashlib,importlib.util,sys
from pathlib import Path
import pandas as pd
import numpy as np
from datetime import datetime,timezone
from collections import Counter
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
P=ROOT/'PHASE_25_IRIS_PILOT_20261217'
X=P/'exploratory'
R=P/json.loads((P/'latest.json').read_text())['report']
sys.dont_write_bytecode=True
spec=importlib.util.spec_from_file_location('replay24',ROOT/'24B_historical_disruption_replay.py')
orig=importlib.util.module_from_spec(spec);spec.loader.exec_module(orig)
def read(p):return json.loads(p.read_text(encoding='utf8'))
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def valid(b,msg):
    if not b:raise ValueError(msg)
def verify():
    valid(R.name=='20261217T202109961361Z' and digest(R/'summary.json')=='8d88eab70c2f3cd79b44f4ccf03b4c436cef673787050bf26a75ceebe4311321','unexpected report version')
    valid(digest(X/'result.json')=='fdff82b0ea1abfa3bde7f29d9f505c067d29b4843aa8c3887e08d001b908e472','second report changed')
    valid(digest(X/'followup.csv')=='62a03aa754d65f9a88ed5ed16bd8e7c503b26b9785643fc943a1679da81984ef','second outcomes changed')
    valid(digest(R/'all_pairs.csv')==read(R/'summary.json')['sha256']['all_pairs.csv'],'primary outcomes changed')
    valid(digest(orig.POL)==orig.POLICY_SHA,'frozen policy digest mismatch')
    for lock in [P/'predictions_lock.json',X/'new_lock.json']:
        for name,h in read(lock)['sha256'].items():valid(digest(lock.parent/name)==h,'changed '+name)
    valid(read(R/'independent_check.json')['ok'],'original audit failed')
def period(batch,path,predpath,summary):
    d=pd.read_csv(path,dtype='string',keep_default_na=False)
    q=pd.read_csv(predpath,dtype='string',keep_default_na=False)
    uid=orig.KEY
    valid(len(d)==len(q)==summary['locked'] and not d.duplicated(uid).any(),'incomplete keys')
    comp=d.merge(q,on=uid,suffixes=('','_ref'),validate='one_to_one')
    valid(len(comp)==len(d),'lost pairs')
    for field in ('prediction_logged_utc','risk_score','predicted_positive','model_sha256'):
        valid(comp[field].eq(comp[field+'_ref']).all(),'locked forecast mismatch')
    d=d.loc[d.state.eq('eligible')].copy()
    valid(len(d)==summary['eligible'],'evaluated total mismatch')
    d=d.rename(columns={'station':'station_name','dp_reported_time':'final_reported_departure','ar_reported_time':'final_reported_arrival','reported_gap_minutes':'reported_transfer_minutes','actual_proxy_label':'missed_connection'})
    for k in ['arrival_planned_time','departure_planned_time','final_reported_departure','final_reported_arrival','prediction_time','prediction_logged_utc','outcome_observed_utc','latest_feature_received_utc']:
        d[k]=pd.to_datetime(d[k],utc=True,format='mixed')
    for f in ['risk_score','reported_transfer_minutes','scheduled_transfer_minutes','missed_connection']:d[f]=d[f].astype(float)
    valid((d.latest_feature_received_utc<=d.prediction_logged_utc).all() and (d.prediction_logged_utc<=d.prediction_time).all(),'input chronology')
    valid(((d.arrival_planned_time-d.prediction_time)==pd.Timedelta(minutes=15)).all(),'cutoff')
    valid((d.outcome_observed_utc>=d.final_reported_departure).all() and (d.outcome_observed_utc>=d.final_reported_arrival).all(),'later receipt')
    for prefix,start,end in [('scheduled','arrival_planned_time','departure_planned_time'),('reported','final_reported_arrival','final_reported_departure')]:
        valid(np.allclose((d[end]-d[start]).dt.total_seconds()/60,d[prefix+'_transfer_minutes'],atol=1e-10,rtol=0),'inconsistent time')
    valid(int(d.missed_connection.sum())==summary['positive'] and ((d.reported_transfer_minutes<5)==(d.missed_connection==1)).all(),'outcome consistency')
    d,dep=orig.prepare(d)
    events=d.loc[d.missed_connection==1,['station_name','arrival_number','departure_number','arrival_event_id','departure_event_id','scheduled_transfer_minutes','reported_transfer_minutes','risk_score','predicted_positive']].copy()
    events['minimum_extra_minutes_for_5']=5-events.reported_transfer_minutes
    events['within_five_minute_hold_cap']=events.minimum_extra_minutes_for_5<=5
    events.insert(0,'batch',batch)
    return d,dep,events
def main():
    verify()
    policies=pd.read_csv(orig.POL)
    valid(len(policies)==12 and policies.policy.is_unique and policies.hold_minutes.between(0,5).all(),'policy set')
    base=dict(policy='recorded_no_extra_hold',family='none',hold_minutes=0,slack_threshold=np.nan,risk_threshold=np.nan,validation_budget=np.nan)
    records,stations,events=[],[],[]
    for name,file,scores,stats in [('primary',R/'all_pairs.csv',P/'predictions.csv',read(R/'summary.json')['all']),('exploratory',X/'followup.csv',X/'new_predictions.csv',read(X/'result.json')['overall'])]:
        d,dep,failures=period(name,file,scores,stats)
        events.append(failures)
        for pol in [base]+policies[list(base)].to_dict('records'):
            overall,site=orig.replay(d,dep,pol)
            # Independent per-departure loop mirrors the frozen trigger and reconciles total costs.
            saved=cost=held=0
            for _,g in d.groupby(orig.DEP):
                fam=pol['family']
                eligible=(fam!='none' and g.final_reported_departure.iloc[0]>g.decision_time.iloc[0])
                if fam in ['hybrid','slack']:eligible &= g.scheduled_transfer_minutes.min()-5<=pol['slack_threshold']
                if fam in ['hybrid','risk']:eligible &= g.risk_score.max()>=pol['risk_threshold']
                minutes=pol['hold_minutes'] if eligible else 0
                held+=int(minutes>0)
                cost+=minutes
                saved+=sum(gap<5 and gap+minutes>=5 for gap in g.reported_transfer_minutes)
            valid((held,cost,saved)==(overall['held_departures'],overall['total_holding_minutes'],overall['preserved_connections']),'cross-check failed')
            valid(saved<=int(failures.within_five_minute_hold_cap.sum()),'impossible improvement')
            records.append(dict(batch=name,**pol,**overall))
            stations.extend(dict(batch=name,**pol,**s) for s in site)
    verify()
    frames={'policy_results.csv':pd.DataFrame(records),'station_results.csv':pd.DataFrame(stations),'short_transfers.csv':pd.concat(events,ignore_index=True)}
    for fn,frame in frames.items():
        frame.to_csv(HERE/fn,index=False,mode='x')
    check=dict(executed_utc=datetime.now(timezone.utc).isoformat(),scope='Exploratory post-hoc simulation of reported transfer times. No dispatch and no measured passenger effects.',
        policy_evaluations=len(records),station_evaluations=len(stations),passenger_effect=None,order='Separate cohorts. Each batch contains one no-extra-hold reference and twelve frozen policies.',
        sha256={str(f.relative_to(ROOT)):digest(f) for f in [orig.POL,Path(orig.__file__),P/'predictions.csv',X/'new_predictions.csv',R/'all_pairs.csv',X/'followup.csv',Path(__file__)]+[HERE/k for k in frames]})
    with (HERE/'audit.json').open('x',encoding='utf8') as fp:json.dump(check,fp,indent=2)
    print(frames['policy_results.csv'][['batch','policy','preserved_connections','held_departures','total_holding_minutes','budget_exceeded']].to_string(index=False))
    print(frames['short_transfers.csv'][['batch','arrival_number','departure_number','reported_transfer_minutes','minimum_extra_minutes_for_5']].to_string(index=False))
if __name__=='__main__':main()

