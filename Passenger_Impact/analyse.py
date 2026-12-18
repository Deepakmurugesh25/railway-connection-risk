"""Secondary February timing analysis. Use Python without -O. No training or network."""
import hashlib, json, sys, subprocess
from pathlib import Path
import numpy as np
import pandas as pd
from case import case
if not __debug__:raise SystemExit('Run with assertions enabled')
base=Path(__file__).resolve().parent
root=Path(sys.argv[1]).resolve()
out=Path(sys.argv[2]).resolve()
out.mkdir(parents=True,exist_ok=True)
def digest(f):
    with open(f,'rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
rep=root/'PHASE_24B_HISTORICAL_REPLAY'
ref=json.loads((rep/'historical_replay_summary.json').read_text())
hashes={k.replace(chr(92),'/'):v for k,v in ref['source_hashes'].items()}
folder='PHASE_21B_FEBRUARY_PREPROCESSING/PROCESSED_DATASETS/'
hashes[folder+'train_event_outcomes.parquet']='2c3482c41bbd9785feda8caf3cae1db24309972c15dfd58a9ebacffe3501f933'
for f,h in hashes.items():assert digest(root/f)==h,f
def save(df,name):df.to_csv(out/(name+'.csv'),index=False,float_format='%.8f')
def dump(x,name):(out/(name+'.json')).write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
keys=['eva','arrival_event_id','departure_event_id']
dep=['eva','departure_event_id']
m='C_upstream_schedule__Random_Forest'
p=pd.read_parquet(root/'PHASE_21C_TEMPORAL_VALIDATION/february_predictions.parquet',columns=keys+['model_name','prediction_time','risk_score','missed_connection'])
p=p[p.model_name.eq(m)]
f=pd.read_parquet(root/folder/'passenger_connections.parquet')
d=p.merge(f,on=keys,validate='1:1',suffixes=('_pred',''))
assert len(d)==len(p)==70898 and (d.missed_connection==d.missed_connection_pred).all()
g=d.reported_transfer_minutes
gap=(d.final_reported_departure-d.final_reported_arrival).dt.total_seconds()/60
assert np.allclose(g,gap) and (d.missed_connection==g.lt(5)).all()
assert d.prediction_time.eq(d.arrival_planned_time-pd.Timedelta(minutes=15)).all()
pol=pd.read_csv(root/'PHASE_20_INTERVENTION_OPTIMISATION/validation_selected_policies.csv').set_index('policy').loc['slack_4_10']
assert pol.hold_minutes==4 and pol.slack_threshold==10
d['held']=d.groupby(dep).scheduled_transfer_minutes.transform('min').le(15)&(d.final_reported_departure>d.departure_planned_time-pd.Timedelta(minutes=5))
d['failed']=g.lt(5)
d['saved']=d.failed & (g+4*d.held>=5)
de=d.drop_duplicates(dep)
assert len(de)==10768 and de.held.sum()==9882 and d.failed.sum()==6624 and d.saved.sum()==3209
# Nearest earlier held stop on same incoming trip, at a different observed station.
# Carry one residual only. No cumulative propagation and no decision feedback.
held={}
for r in de[de.held].itertuples():
    held.setdefault(r.departure_trip_id,[]).append((int(r.departure_event_id.rsplit('-',1)[1]),r.eva,r.departure_planned_time,r.final_reported_departure,r.departure_event_id))
impact={}
for r in d.drop_duplicates(['eva','arrival_event_id']).itertuples():
    seq=int(r.arrival_event_id.rsplit('-',1)[1])
    prev=[t for t in held.get(r.arrival_trip_id,[]) if t[0]<seq and t[1]!=r.eva and t[2]<r.arrival_planned_time and t[3]<=r.final_reported_arrival]
    if prev:impact[(r.eva,r.arrival_event_id)]=max(prev)[4]
d['earlier_hold']=[impact.get(k,'') for k in zip(d.eva,d.arrival_event_id)]
prop=d.earlier_hold.ne('')
rows=[]
for carry in range(5):
    final=g+4*d.held-carry*prop
    for name,i in [('Pooled',d.index),*d.groupby('station_name').groups.items()]:
        failures=d.failed.loc[i]
        after=final.loc[i].lt(5)
        restored=(failures & ~after).sum()
        lost=(~failures & after).sum()
        rows.append([name,carry,len(i),prop.loc[i].sum(),failures.sum(),restored,lost,after.sum(),restored-lost,100*(restored-lost)/failures.sum()])
        assert failures.sum()-after.sum()==restored-lost
    d['gap_carry_'+str(carry)]=final
stress=pd.DataFrame(rows,columns='site carry_min pairs exposed_pairs baseline_short restored new_short remaining_short net_pairs net_pct_baseline_short'.split())
save(stress,'propagation')
from downstream import external
external(root,de,out)
hashes['PHASE_22A_STATION_CONNECTIONS/eligible_station_connections.parquet']='89360091ddc4826633782af797f15b7582a3e66649cf0720b470f7d886042191'
print(stress[stress.site=='Pooled'].to_string(index=False))
save(d.loc[prop,keys+['earlier_hold','reported_transfer_minutes','held','gap_carry_0','gap_carry_4']],'exposed')
# Block resampling by prediction date, all sites together. Descriptive only.
day=d.groupby(d.prediction_time.dt.date)[['failed','saved']].sum().reset_index()
assert len(day)==28
save(day,'daily')
samples=np.random.default_rng(20261218).integers(0,len(day),(10000,len(day)))
ratio=100*day.saved.to_numpy()[samples].sum(1)/day.failed.to_numpy()[samples].sum(1)
dump(dict(seed=20261218,replicates=10000,dates=len(day),percentiles_2_5_50_97_5=np.percentile(ratio,[2.5,50,97.5]).tolist(),scope='Day-block sensitivity of simulated restoration. No passenger inference.'),'bootstrap')
# Same category, line and complete planned downstream path. Exclude known cancellations.
cols='eva id train_type arrival_planned_path departure_line_number departure_planned_path departure_planned_time departure_cancellation_seen final_reported_departure departure_planned_status'.split()
ev=pd.read_parquet(root/folder/'train_event_outcomes.parquet',columns=cols)
ev=ev[ev.eva.isin(d.eva.unique())]
def as_path(x):return tuple(x) if x is not None else ()
incoming={(r.eva,r.id):as_path(r.arrival_planned_path) for r in ev.itertuples()}
outgoing={(r.eva,r.id):as_path(r.departure_planned_path) for r in ev.itertuples()}
def overlap(site,ar,dp):
    a,b=incoming[site,ar],outgoing[site,dp]
    if not a or not b:return 'unknown'
    return 'shared stop' if set(a).intersection(b) else 'no shared stop'
d['route']=list(map(overlap,d.eva,d.arrival_event_id,d.departure_event_id))
routes=d.groupby('route').agg(pairs=('eva','size'),short=('failed','sum'),restored=('saved','sum')).reset_index()
routes['restored_pct']=100*routes.restored/routes.short
save(routes,'route_check')
print(routes.to_string(index=False))
# Redesign sensitivity. Change the trigger, keep all sampled departures in the cost denominator.
assert set(d.route)=={'no shared stop','shared stop'}
chosen=d.scheduled_transfer_minutes.where(d.route.eq('no shared stop')).groupby([d[k] for k in dep]).transform('min').le(15)
assert not (chosen & ~d.held).any()
d['screen_hold']=chosen
d['screen_saved']=chosen & d.saved
screen=[]
for site,b in [('Pooled',d),*d.groupby('station_name')]:
    depb=b.drop_duplicates(dep)
    target=b.route.eq('no shared stop')
    screen.append([site,len(depb),int(depb.screen_hold.sum()),int(depb.screen_hold.sum()*4),float(depb.screen_hold.mean()*4),int(b.screen_saved.sum()),int(b.loc[target,'failed'].sum()),int(b.loc[target,'screen_saved'].sum()),int(b.loc[target,'saved'].sum())])
sc=pd.DataFrame(screen,columns='site departures held minutes mean_minutes all_restored target_short target_restored target_restored_original'.split())
save(sc,'screen')
print(sc.to_string(index=False))
ev=ev[ev.eva.isin(d.eva.unique()) & ev.departure_planned_time.notna()].copy()
assert not ev.duplicated(['eva','id']).any()
paths={}
opts={}
for r in ev.itertuples():
    if r.departure_planned_path is None or not len(r.departure_planned_path) or pd.isna(r.departure_line_number) or not str(r.departure_line_number).strip():continue
    k=(r.eva,r.train_type,r.departure_line_number,tuple(r.departure_planned_path))
    paths[r.eva,r.id]=k
    if r.departure_cancellation_seen or r.departure_planned_status=='c':continue
    opts.setdefault(k,[]).append((r.departure_planned_time,r.id,r.final_reported_departure))
records=[]
for r in d[d.saved].itertuples():
    k=paths.get((r.eva,r.departure_event_id))
    dend=r.departure_planned_time+pd.Timedelta(minutes=180)
    h=r.final_reported_departure+pd.Timedelta(minutes=4)
    viable=[t for t in opts.get(k,[]) if r.departure_planned_time<t[0]<=dend and t[0]>=r.final_reported_arrival+pd.Timedelta(minutes=5) and t[1].rsplit('-',1)[0] not in (r.departure_trip_id,r.arrival_trip_id)]
    first=min(viable) if viable else (pd.NaT,'',pd.NaT)
    records.append([r.station_name,r.eva,r.arrival_event_id,r.departure_event_id,r.departure_planned_time,h,first[1],first[0],first[2],(first[0]-h).total_seconds()/60,(first[2]-h).total_seconds()/60, bool(k),False])
a=pd.DataFrame(records,columns='site eva arrival_id departure_id original_plan hypothetical_held alternative_id alternative_plan alternative_report scheduled_difference_min reported_difference_min route_known edge'.split())
a['edge']=(a.original_plan+pd.Timedelta(minutes=180)>a.eva.map(ev.groupby('eva').departure_planned_time.max()))
save(a,'alternatives')
stats=[]
for name,b in [('Pooled',a),*a.groupby('site')]:
    v=b.scheduled_difference_min.dropna()
    u=b.reported_difference_min.dropna()
    stats.append([name,len(b),b.route_known.sum(),b.edge.sum(),len(v),len(b)-len(v),v.quantile(.25),v.median(),v.quantile(.75),len(u),u.median(),(u<0).sum()])
summary=pd.DataFrame(stats,columns='site restored known_path edge matched unmatched q25_min median_min q75_min reported_available reported_median_min earlier_reports'.split())
print(summary.to_string(index=False))
save(summary,'availability')
save(pd.DataFrame([[h,((a.alternative_plan-a.original_plan).dt.total_seconds()<=h*60).sum()] for h in [60,90,120,180]],columns=['window_min','matched']),'search_windows')
case(root,out)
c=json.loads((out/'hannover.json').read_text(encoding='utf8'))
assert c['original_path']==c['alternative_path'] and c['conditional_departure_difference_min']==68
# Simplified passenger-minute boundary. Use case departure opportunity and terminal scenarios separately.
save(pd.DataFrame([[residual,65-residual,4/(65-residual),16/(65-residual)] for residual in range(5)],columns=['residual_min','conditional_terminal_gain_min','break_even_per_onboard_single_hold','break_even_per_mean_load_four_holds']),'break_even')
audit=json.loads(subprocess.check_output([sys.executable,'-B',str(root/'PHASE_26_FIELD_READINESS/audit_field.py')],cwd=root/'PHASE_26_FIELD_READINESS'))
cluster=audit['cluster_audit']
assert cluster['assignments']==cluster['outcome_rows']==0 and cluster['benefit_pp'] is None
dump(dict(status=cluster['status'],assignments=0,outcomes=0,baseline_rate=None,intervention_rate=None,absolute_benefit_pp=None,relative_reduction=None,confidence_interval=None,observed_waiting_minutes_saved=None,verified_downstream_harm=None),'field')
for f in [*root.glob('data/auxiliary/*.zip'),rep/'historical_replay_summary.json',root/'PHASE_25_IRIS_PILOT_20261217/exploratory/followup.csv',root/'PHASE_26_FIELD_READINESS/audit_field.py']:
    hashes[f.relative_to(root).as_posix()]=digest(f)
dump(hashes,'inputs')

