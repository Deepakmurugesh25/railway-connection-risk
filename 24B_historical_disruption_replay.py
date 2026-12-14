"""Phase 24B: retrospective February timing replay, not an operational trial.
Run from thesis project root. No fitting, tuning or modification of earlier files.
"""
from pathlib import Path
import hashlib, json, shutil, tempfile, sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
F = ROOT/'PHASE_21B_FEBRUARY_PREPROCESSING'/'PROCESSED_DATASETS'/'passenger_connections.parquet'
P = ROOT/'PHASE_21C_TEMPORAL_VALIDATION'/'february_predictions.parquet'
POL = ROOT/'PHASE_20_INTERVENTION_OPTIMISATION'/'validation_selected_policies.csv'
OUT = ROOT/'PHASE_24B_HISTORICAL_REPLAY'
KEY = ['eva','arrival_event_id','departure_event_id']
DEP = ['eva','departure_event_id']
PRIMARY = 'C_upstream_schedule__Random_Forest'
POLICY_SHA = 'e56caab3dc0b82bda19d78d0433fcd777c46b6e4e7a8b8c209e5ba0e1278bb1d'
CHECKS=[]

def check(ok,msg):
    if not bool(ok): raise ValueError('CHECK FAILED: '+msg)
    CHECKS.append(msg); print('PASS:',msg,flush=True)

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def prepare(d):
    d=d.copy().reset_index(drop=True)
    g=d.groupby(DEP,sort=False,dropna=False)
    for c in ['station_name','departure_planned_time','final_reported_departure']:
        check(g[c].nunique(dropna=False).eq(1).all(),'One '+c+' per local departure')
    d['decision_time']=d.departure_planned_time-pd.Timedelta(minutes=5)
    check(d.prediction_time.le(d.decision_time).all(),'All sampled scores issued by scheduled decision cutoff')
    d['slack']=d.scheduled_transfer_minutes-5
    d['dep_index']=g.ngroup().to_numpy(dtype=int)
    dep=d.groupby('dep_index',sort=True).agg(station_name=('station_name','first'),eva=('eva','first'),departure_event_id=('departure_event_id','first'),min_slack=('slack','min'),max_score=('risk_score','max'),decision_time=('decision_time','first'),reported_departure=('final_reported_departure','first'))
    dep['available_at_decision']=dep.reported_departure.gt(dep.decision_time)
    check(len(dep)>0 and d.dep_index.max()+1==len(dep),'Contiguous unique departure groups')
    return d,dep

def replay(d,dep,policy):
    fam=policy['family']; cap=float(policy['hold_minutes']); mask=np.ones(len(dep),dtype=bool)
    if fam in ('slack','hybrid'): mask &= dep.min_slack.to_numpy()<=float(policy['slack_threshold'])
    if fam in ('risk','hybrid'): mask &= dep.max_score.to_numpy()>=float(policy['risk_threshold'])
    if fam=='none': mask[:]=False
    # Availability gate: no extra hold after a train was reported to have departed.
    blocked=mask & ~dep.available_at_decision.to_numpy() & (cap>0)
    holds=cap*(mask & dep.available_at_decision.to_numpy())
    local=holds[d.dep_index.to_numpy()]
    transfer=d.reported_transfer_minutes.to_numpy(float)
    base=transfer<5; after=transfer+local<5; saved=base & ~after
    if not np.array_equal(base,d.missed_connection.to_numpy()==1): raise ValueError('Source label mismatch')
    if (after & ~base).any() or base.sum()-after.sum()!=saved.sum(): raise ValueError('Invalid counterfactual arithmetic')
    if np.any(holds<0) or np.any(holds>cap): raise ValueError('Invalid hold')
    dep_saved=np.bincount(d.dep_index.to_numpy(),weights=saved,minlength=len(dep))
    def summarize(rows,departures):
        n=int(departures.sum()); b=int(base[rows].sum()); a=int(after[rows].sum()); s=int(saved[rows].sum()); cost=float(holds[departures].sum()); held=int((holds[departures]>0).sum()); budget=float(policy.get('validation_budget',np.nan)); mean=cost/n if n else np.nan
        return dict(connections=int(rows.sum()),unique_departures=n,baseline_infeasible=b,after_infeasible=a,preserved_connections=s,reduction_pct=100*s/b if b else np.nan,held_departures=held,total_holding_minutes=cost,mean_hold_per_departure=mean,held_without_preserved_sample_connections=int(((holds>0)&(dep_saved==0)&departures).sum()),departures_blocked_by_cutoff=int((blocked&departures).sum()),preserved_per_100_holding_minutes=100*s/cost if cost else np.nan,budget_exceeded=bool(mean>budget+1e-12) if np.isfinite(budget) else False)
    overall=summarize(np.ones(len(d),bool),np.ones(len(dep),bool)); station=[]
    for eva in dep.eva.unique():
        ds=dep.eva.eq(eva).to_numpy(); rs=ds[d.dep_index.to_numpy()]
        station.append(dict(eva=eva,station_name=dep.loc[ds,'station_name'].iloc[0],**summarize(rs,ds)))
    for c in ['connections','unique_departures','baseline_infeasible','after_infeasible','preserved_connections','held_departures','total_holding_minutes']:
        if not np.isclose(sum(s[c] for s in station),overall[c]): raise ValueError('Station totals mismatch: '+c)
    return overall,station

def self_test():
    t=pd.Timestamp('2025-02-01 08:00')
    d=pd.DataFrame({'eva':['A','A','A'],'departure_event_id':['d1','d1','d2'],'station_name':['Station A']*3,'departure_planned_time':[t]*3,'final_reported_departure':[t,t,t-pd.Timedelta(minutes=6)],'prediction_time':[t-pd.Timedelta(minutes=20)]*3,'scheduled_transfer_minutes':[6.,8.,6.],'reported_transfer_minutes':[3.,1.,3.],'missed_connection':[1,1,1],'risk_score':[.9,.2,.9]})
    d,dep=prepare(d)
    p=dict(family='all',hold_minutes=2,validation_budget=1.)
    r,s=replay(d,dep,p)
    assert r['baseline_infeasible']==3 and r['preserved_connections']==1 and r['held_departures']==1 and r['total_holding_minutes']==2 and r['departures_blocked_by_cutoff']==1 and not r['budget_exceeded']
    r,_=replay(d,dep,dict(family='hybrid',hold_minutes=5,slack_threshold=1,risk_threshold=.8,validation_budget=2.))
    assert r['preserved_connections']==2 and r['total_holding_minutes']==5 and r['budget_exceeded']
    r,_=replay(d,dep,dict(family='none',hold_minutes=0))
    assert r['preserved_connections']==0 and r['after_infeasible']==3
    print('SYNTHETIC REPLAY TESTS PASSED')

def main():
    if OUT.exists(): raise FileExistsError(str(OUT)+' already exists; preserve or rename it before rerunning')
    before={str(f.relative_to(ROOT)):sha(f) for f in [F,P,POL]}
    check(before[str(POL.relative_to(ROOT))]==POLICY_SHA,'Frozen Phase 20 policy CSV matches audited export byte-for-byte')
    policies=pd.read_csv(POL)
    check(len(policies)==12 and not policies.duplicated(['family','validation_budget']).any() and set(policies.family)=={'all','slack','risk','hybrid'} and set(policies.validation_budget)=={1.25,2.5,3.75},'Original 12 policy-budget combinations')
    check(policies.hold_minutes.between(0,5).all() and policies.loc[policies.family.isin(['slack','hybrid']),'slack_threshold'].notna().all() and policies.loc[policies.family.isin(['risk','hybrid']),'risk_threshold'].between(0,1).all(),'Policy parameters valid')
    cols=KEY+['station_name','arrival_planned_time','departure_planned_time','arrival_plan_snapshot','departure_plan_snapshot','final_reported_arrival','final_reported_departure','scheduled_transfer_minutes','reported_transfer_minutes','outcome_quality','missed_connection']
    d=pd.read_parquet(F,columns=cols)
    p=pd.read_parquet(P,columns=KEY+['model_name','prediction_time','missed_connection','risk_score','threshold','predicted_label'])
    p=p[p.model_name.eq(PRIMARY)].copy()
    for x in [d,p]:
        x[KEY]=x[KEY].astype('string')
        check(x[KEY].notna().all().all() and not x.duplicated(KEY).any(),'Complete unique keys in source')
    check(len(p)==70898,'Expected February primary prediction cohort')
    d=p.merge(d,on=KEY,validate='one_to_one',suffixes=('','_source'))
    check(len(d)==70898 and d.missed_connection.eq(d.missed_connection_source).all() and d.missed_connection.isin([0,1]).all() and int(d.missed_connection.sum())==6624,'Exact February labels and keys reconciled')
    check(d.outcome_quality.eq('eligible_outcome_proxy').all(),'Original outcome-quality filter retained')
    check(d.risk_score.between(0,1).all() and d.threshold.between(0,1).all() and d.threshold.nunique()==1 and d.predicted_label.eq(d.risk_score.ge(d.threshold).astype(int)).all(),'Frozen prediction scores and classifier threshold consistent')
    times=['arrival_planned_time','departure_planned_time','arrival_plan_snapshot','departure_plan_snapshot','final_reported_arrival','final_reported_departure','prediction_time']
    for c in times:
        d[c]=pd.to_datetime(d[c]); check(d[c].notna().all(),c+' complete')
    check(d.prediction_time.eq(d.arrival_planned_time-pd.Timedelta(minutes=15)).all() and d.arrival_plan_snapshot.le(d.prediction_time).all() and d.departure_plan_snapshot.le(d.prediction_time).all(),'Original 15-minute prediction cutoff and plan availability')
    check(d.prediction_time.ge('2025-02-01').all() and d.prediction_time.lt('2025-03-01').all(),'February prediction window retained')
    # DuckDB DATE_DIFF second counts second boundaries; mirror the original label construction.
    for prefix,start,end in [('scheduled','arrival_planned_time','departure_planned_time'),('reported','final_reported_arrival','final_reported_departure')]:
        calc=(d[end].dt.floor('s')-d[start].dt.floor('s')).dt.total_seconds()/60
        check(np.allclose(calc,d[prefix+'_transfer_minutes'],rtol=0,atol=1e-9),'Recomputed '+prefix+' transfer times match source')
    check(d.scheduled_transfer_minutes.between(5,60).all(),'Original 5–60 minute scheduled transfer window')
    check(d.reported_transfer_minutes.lt(5).astype(int).eq(d.missed_connection).all(),'Historical reported timing baseline reproduces all 6,624 proxy failures')
    d,dep=prepare(d)
    baseline=dict(policy='recorded_no_extra_hold',family='none',hold_minutes=0,slack_threshold=np.nan,risk_threshold=np.nan,validation_budget=np.nan)
    fields=list(baseline)
    rows=[]; stations=[]
    for p in [baseline]+policies[fields].to_dict('records'):
        r,s=replay(d,dep,p); rows.append(dict(p,**r)); stations.extend(dict(p,**q) for q in s)
    r=pd.DataFrame(rows); s=pd.DataFrame(stations)
    check(len(r)==13 and len(s)==13*d.eva.nunique() and r.baseline_infeasible.eq(6624).all(),'All frozen policies and recorded baseline evaluated')
    check(r.iloc[0].preserved_connections==0 and r.iloc[0].total_holding_minutes==0,'No-extra-hold baseline unchanged')
    notes=[
        'Retrospective historical reported timing replay, not a prospective or causal field evaluation. Reported final timings are proxies, not independently observed actual arrival/departure times.',
        'Original February pilot-station evaluation cohort only (70,898 labelled opportunities); not a fresh holdout for model assessment because February was already analysed in Phase 21. Additional stations are not evaluated in this phase.',
        'All 12 Phase 20 policies and parameters were selected using January validation under synthetic scenarios and are frozen before this replay. No February policy selection, fitting or threshold tuning.',
        'Policy decisions use the maximum frozen risk score and/or minimum scheduled transfer slack across sampled candidates for each local departure. Scores are issued at least five minutes before scheduled departure. A reported departure at or before that decision time is excluded from holding. This gate assumes departure status could be observed operationally at decision time.',
        'The candidate cohort is selected retrospectively using label availability and quality. Complete deployment-time candidate coverage and real-time data availability have not been established. The replay is conditional on the selected cohort.',
        'The recorded baseline includes any historical delays or interventions already present. Additional fixed minutes are added to the reported departure, with incoming timings unchanged. No operational feasibility, dispatch authority, platform conflicts, network propagation or passenger counts are modelled.',
        'Benefit is a count of timing-based connection opportunities, not passengers or causal savings. Cost is additional local holding minutes, counted once per station/departure identifier. A train may appear at several stations; network-wide effects are not modelled.',
        'Budget is the January validation target, not a guaranteed February constraint. Violations are reported without changing policies. No claim of real-world passenger disruption reduction is supported.'
    ]
    stage=Path(tempfile.mkdtemp(prefix='phase24b_',dir=ROOT))
    try:
        r.to_csv(stage/'historical_policy_metrics.csv',index=False); s.to_csv(stage/'historical_station_metrics.csv',index=False)
        fig,ax=plt.subplots(figsize=(8,5))
        for fam,g in r.groupby('family'):
            ax.scatter(g.total_holding_minutes,g.preserved_connections,label=fam,s=55)
        ax.set(xlabel='Additional local departure holding minutes',ylabel='Connection opportunities preserved',title='February reported-timing replay: frozen policies'); ax.grid(alpha=.2); ax.legend(loc='upper left',bbox_to_anchor=(1.01,1)); fig.tight_layout(); fig.savefig(stage/'24_01_historical_policy_tradeoff.png',dpi=300,bbox_inches='tight'); plt.close(fig)
        fig,axes=plt.subplots(1,2,figsize=(11,6),sharey=True)
        q=r[r.family.ne('none')].reset_index(drop=True); labels=q.policy.tolist(); y=np.arange(len(q))
        axes[0].barh(y,q.reduction_pct); axes[0].set_yticks(y,labels); axes[0].set_xlabel('Proxy failures preserved (%)'); axes[0].invert_yaxis()
        axes[1].barh(y,q.mean_hold_per_departure,label='February mean'); axes[1].scatter(q.validation_budget,y,marker='|',s=170,color='black',label='January budget'); axes[1].set_xlabel('Mean additional hold (minutes)'); axes[1].legend(loc='upper center',bbox_to_anchor=(.5,-.10)); fig.suptitle('Historical replay: benefits and holding budgets'); fig.tight_layout(); fig.savefig(stage/'24_02_historical_budget_comparison.png',dpi=300,bbox_inches='tight'); plt.close(fig)
        check(all(sha(ROOT/k)==v for k,v in before.items()),'All three source files remain byte-for-byte unchanged')
        summary=dict(cohort='February original pilot stations',connections=len(d),positive_proxy_labels=int(d.missed_connection.sum()),unique_local_departures=len(dep),departures_already_reported_at_cutoff=int((~dep.available_at_decision).sum()),frozen_policies=12,evaluations=len(r),station_evaluations=len(s),checks_passed=len(CHECKS),source_hashes=before,limitations=notes)
        (stage/'historical_replay_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
        (stage/'historical_replay_report.txt').write_text('PHASE 24B: HISTORICAL REPORTED-TIMING REPLAY\n\n'+r.to_string(index=False)+'\n\nLIMITATIONS\n'+'\n'.join('- '+x for x in notes)+'\n\nCHECKS\n'+'\n'.join('PASS: '+x for x in CHECKS),encoding='utf-8')
        stage.rename(OUT)
    except Exception:
        shutil.rmtree(stage,ignore_errors=True); raise
    print(r[['policy','baseline_infeasible','after_infeasible','preserved_connections','reduction_pct','total_holding_minutes','budget_exceeded']].to_string(index=False))
    print('OUTPUT:',OUT)
    print('PHASE 24B COMPLETED - HISTORICAL REPLAY ONLY - NO MODEL TRAINING')

if __name__=='__main__':
    if '--self-test' in sys.argv: self_test()
    else: main()
