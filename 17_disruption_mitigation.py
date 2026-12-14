"""Phase 17: offline, local counterfactual holding experiment.
No retraining, threshold tuning, or modification of phases 01–16.
Run from the existing project; output is isolated in PHASE_17_MITIGATION.
"""
from pathlib import Path
import hashlib
import json
import tempfile
import shutil
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
R = ROOT / 'RESULTS'
P = ROOT / 'PROCESSED_DATASETS'
OUT = ROOT / 'PHASE_17_MITIGATION'
KEYS = ['eva', 'arrival_event_id', 'departure_event_id']
DEPARTURE = ['eva', 'departure_event_id']
DELAYS = [0, 1, 2, 3, 4, 5, 10, 15, 30]
MIN_TRANSFER = 5
# Predeclared before evaluating intervention outcomes; never tuned on the test set.
SLACK_TRIGGER = 5
POLICIES = [('S0_no_hold', 0, 'none'), ('S1_all_2', 2, 'all'),
            ('S2_all_5', 5, 'all'), ('S3_slack_2', 2, 'slack'),
            ('S4_slack_5', 5, 'slack'), ('S5_risk_2', 2, 'risk'),
            ('S6_risk_5', 5, 'risk')]
CHECKS = []

def check(ok, msg):
    if not bool(ok):
        raise ValueError('CHECK FAILED: ' + msg)
    CHECKS.append(msg)
    print('PASS:', msg, flush=True)

def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()

def hold_masks(df):
    # Trigger once for a departure event, using ONLY pre-existing risk scores or timetable slack.
    return {
        'none': pd.Series(False, index=df.index),
        'all': pd.Series(True, index=df.index),
        'slack': df.groupby(DEPARTURE, sort=False)['tight'].transform('max').astype(bool),
        'risk': df.groupby(DEPARTURE, sort=False)['high'].transform('max').astype(bool),
    }

def compute(df, delay, transfer, policy, cap, trigger):
    baseline = df['transfer_minutes'] - delay < transfer
    hold = cap * trigger.astype(int)
    after = df['transfer_minutes'] - delay + hold < transfer
    saved = baseline & ~after
    detail = df[DEPARTURE + ['station_name']].copy()
    detail['hold'] = hold
    detail['saved'] = saved
    detail['baseline_missed'] = baseline
    detail['after_missed'] = after
    # Each departure counted once, not once for each candidate passenger connection.
    dep = detail.groupby(DEPARTURE, sort=False).agg(
        station_name=('station_name','first'), hold=('hold','first'),
        saved=('saved','sum')).reset_index()
    def summarize(c, d):
        b = int(c.baseline_missed.sum()); a = int(c.after_missed.sum())
        n = len(c); held = d.hold.gt(0); cost = int(d.hold.sum())
        return {'connections': n, 'unique_departures': len(d),
                'baseline_infeasible': b, 'after_infeasible': a,
                'preserved_connections': b-a,
                'reduction_pct': 100*(b-a)/b if b else np.nan,
                'after_infeasible_pct': 100*a/n,
                'held_departures': int(held.sum()), 'total_holding_minutes': cost,
                'held_without_preserved_sample_connections': int((held & d.saved.eq(0)).sum()),
                'preserved_per_100_holding_minutes': 100*(b-a)/cost if cost else np.nan}
    result = summarize(detail, dep)
    if result['after_infeasible'] > result['baseline_infeasible'] or (hold < 0).any() or (hold > cap).any():
        raise ValueError('Invalid counterfactual holding arithmetic')
    if int(saved.sum()) != result['preserved_connections'] or int(dep.saved.sum()) != int(saved.sum()):
        raise ValueError('Preserved connection aggregation mismatch')
    if not detail.groupby(DEPARTURE)['hold'].nunique().eq(1).all():
        raise ValueError('Inconsistent hold within departure')
    if result['total_holding_minutes'] != result['held_departures'] * cap:
        raise ValueError('Holding minutes must count each held departure once')
    prefix = {'policy':policy, 'arrival_delay_minutes':delay, 'minimum_transfer_minutes':transfer, 'hold_cap_minutes':cap}
    station = [dict(prefix, station_name=s, **summarize(c, dep.loc[dep.station_name.eq(s)]))
               for s,c in detail.groupby('station_name',sort=True)]
    if sum(x['preserved_connections'] for x in station) != result['preserved_connections'] or sum(x['total_holding_minutes'] for x in station) != result['total_holding_minutes']:
        raise ValueError('Station totals do not reconcile')
    return dict(prefix, **result), station

def self_test():
    # Two connections share an outgoing departure: one hold may save both, but cost is counted once.
    d = pd.DataFrame({'eva':['A','A','A'],'departure_event_id':['x','x','y'],
        'station_name':['A']*3,'transfer_minutes':[6.,8.,20.], 'tight':[True,True,False], 'high':[True,False,False]})
    mask = hold_masks(d)
    a,_ = compute(d,5,5,'test',5,mask['risk'])
    check(a['baseline_infeasible']==2 and a['after_infeasible']==0 and a['total_holding_minutes']==5 and a['held_departures']==1, 'Synthetic shared-departure test')
    b,_ = compute(d,5,5,'test',2,mask['risk'])
    check(b['preserved_connections']==1 and b['total_holding_minutes']==2,'Synthetic partial recovery test')
    z,_=compute(d,0,5,'test',5,mask['risk'])
    check(z['baseline_infeasible']==0 and z['held_without_preserved_sample_connections']==1,'Synthetic no-benefit cost test')

def plot_outputs(tab, folder):
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False})
    labels={'S0_no_hold':'No hold','S1_all_2':'All: 2 min','S2_all_5':'All: 5 min','S3_slack_2':'Slack: 2 min','S4_slack_5':'Slack: 5 min','S5_risk_2':'ML: 2 min','S6_risk_5':'ML: 5 min'}
    main=tab[tab.minimum_transfer_minutes.eq(5)]
    fig,ax=plt.subplots(figsize=(9,5.5))
    for policy,sub in main.groupby('policy',sort=False):
        ax.plot(sub.arrival_delay_minutes,sub.after_infeasible_pct,marker='o',label=labels[policy])
    ax.set(xlabel='Simulated incoming arrival delay (min)',ylabel='Infeasible candidate connections (%)',title='Local connection feasibility under fixed holding policies')
    ax.legend(ncol=2,fontsize=9); ax.grid(alpha=.2); fig.tight_layout(); fig.savefig(folder/'17_01_mitigation_scenarios.png',dpi=300); plt.close(fig)
    five=main[main.arrival_delay_minutes.eq(5)]
    fig,ax=plt.subplots(figsize=(9,5)); ax.bar([labels[x] for x in five.policy],five.preserved_connections)
    ax.set(ylabel='Candidate connections preserved',title='Simulated five-minute arrival delay: preserved connections'); ax.tick_params(axis='x',rotation=25)
    ax.bar_label(ax.containers[0],fontsize=9); fig.tight_layout(); fig.savefig(folder/'17_02_preserved_connections.png',dpi=300); plt.close(fig)
    fig,ax=plt.subplots(figsize=(8,5.5))
    for r in five.itertuples():
        ax.scatter(r.total_holding_minutes,r.preserved_connections,label=labels[r.policy],s=60)
    ax.set(xlabel='Total local departure holding minutes (event-level proxy)',ylabel='Candidate connections preserved',title='Simulated benefit versus local holding cost (5-minute delay)'); ax.legend(fontsize=9); ax.grid(alpha=.2)
    fig.tight_layout(); fig.savefig(folder/'17_03_holding_tradeoff.png',dpi=300); plt.close(fig)

def main():
    print('PHASE 17: LOCAL COUNTERFACTUAL DISRUPTION MITIGATION',flush=True)
    self_test()
    if OUT.exists():
        raise SystemExit('PHASE_17_MITIGATION already exists. Preserve it; do not overwrite previous experiments.')
    files=[R/'passenger_journey_risk_assessment.parquet',R/'ml_test_predictions.parquet',R/'ml_model_registry.json',R/'journey_delay_scenarios.csv',P/'final_ml_test.parquet']
    for f in files:
        if not f.is_file(): raise FileNotFoundError(f)
    before={str(f.relative_to(ROOT)):sha(f) for f in files}
    reg=json.loads(files[2].read_text(encoding='utf-8-sig'))
    primary=reg['best_validation_model']; threshold=float(reg['models'][primary]['threshold'])
    check(0<=threshold<=1,'Frozen validation-selected threshold available')
    df=pd.read_parquet(files[0]); pred=pd.read_parquet(files[1]); pred=pred.loc[pred.model_name.eq(primary)]
    test=pd.read_parquet(files[4],columns=KEYS+['prediction_time'])
    check(len(df)==len(pred)==len(test)==10468,'Identical expected test sample size')
    for name,x in [('risk',df),('predictions',pred),('test',test)]:
        check(x[KEYS].notna().all().all() and not x.duplicated(KEYS).any(),name+' connection keys complete and unique')
    df=df.merge(pred[KEYS+['risk_score','predicted_label','actual_proxy_label']],on=KEYS,validate='one_to_one',suffixes=('','_frozen'))
    df=df.merge(test,on=KEYS,validate='one_to_one',suffixes=('','_test'))
    check(len(df)==10468,'All test and frozen prediction keys reconcile')
    check(df.risk_score.between(0,1).all() and np.allclose(df.risk_score,df.risk_score_frozen,rtol=0,atol=1e-12),'Risk scores unchanged')
    check(df.actual_proxy_label.eq(df.actual_proxy_label_frozen).all() and df.actual_proxy_label.isin([0,1]).all() and int(df.actual_proxy_label.sum())==1064,'Historical proxy labels unchanged (not used by policies)')
    df['high']=df.risk_score.ge(threshold)
    check(df.high.astype(int).eq(df.predicted_label_frozen).all() and df.high.astype(int).eq(df.high_risk_flag).all(),'High-risk trigger reproduces frozen classification')
    for c in ['arrival_planned_time','departure_planned_time','prediction_time','prediction_time_test']:
        df[c]=pd.to_datetime(df[c]); check(df[c].notna().all(),c+' complete')
    check(df.prediction_time.eq(df.prediction_time_test).all() and df.prediction_time.le(df.departure_planned_time).all(),'Existing prediction timestamps precede departure')
    df['transfer_minutes']=(df.departure_planned_time-df.arrival_planned_time).dt.total_seconds()/60
    check(df.transfer_minutes.between(5,60).all(),'Scheduled transfer intervals within Phase 14 range')
    check(df.station_name.notna().all() and df.groupby(DEPARTURE).station_name.nunique().eq(1).all(),'Each local departure assigned to one station')
    check(df.groupby(DEPARTURE).departure_planned_time.nunique().eq(1).all(),'Each local departure has consistent scheduled timestamp')
    df['tight']=df.transfer_minutes.sub(MIN_TRANSFER).le(SLACK_TRIGGER)
    masks=hold_masks(df)
    prior=pd.read_csv(files[3]); check(set(prior.arrival_delay_minutes)==set(DELAYS),'Original scenario grid available')
    records=[]; stations=[]
    # 3 and 7 minute alternatives are sensitivity assumptions. The sample stays fixed,
    # and policies keep the original five-minute slack trigger; no post-hoc retuning.
    for minimum in [5,3,7]:
        for delay in DELAYS:
            for policy,cap,kind in POLICIES:
                rec, st=compute(df,delay,minimum,policy,cap,masks[kind]); records.append(rec); stations.extend(st)
    tab=pd.DataFrame(records); station=pd.DataFrame(stations)
    base=tab[(tab.policy=='S0_no_hold') & (tab.minimum_transfer_minutes==5)]
    comp=base.merge(prior,on='arrival_delay_minutes',validate='one_to_one')
    check(len(comp)==9 and comp.baseline_infeasible.eq(comp.simulated_missed_connections).all(),'All nine original Phase 14 baseline counts exactly reproduced')
    five=tab[(tab.arrival_delay_minutes==5)&(tab.minimum_transfer_minutes==5)]
    check(five.baseline_infeasible.eq(1922).all(),'Five-minute baseline: 1,922 infeasible opportunities')
    check(len(tab)==189 and len(station)==189*df.station_name.nunique(),'All predefined scenarios and station summaries evaluated')
    notes=[
        'Offline local counterfactual experiment. Every incoming candidate is assigned the same scenario delay; all outgoing departures begin on schedule.',
        'No hold: zero; All: fixed 2/5-minute hold for every sampled departure; Slack: fixed 2/5-minute hold if at least one sampled connection has scheduled slack <=5 minutes; ML: fixed 2/5-minute hold if at least one sampled connection exceeds or equals the frozen validation-selected classification threshold.',
        'Trigger uses original planned transfer times or frozen risk scores, never the realised label or simulated required hold. Decisions and threshold were not tuned to these simulation outcomes.',
        'One local hold per (station identifier, departure event identifier); the same hold applies to all sampled incoming candidates at that departure. Multiple stations on a train route are NOT linked operationally.',
        'Benefit is a count of preserved candidate transfer opportunities, NOT actual passengers. Cost is sum of local holding minutes across sampled departure events, NOT passenger delay or a network-wide operating cost.',
        'Held without preserved sample connections does not mean objectively unnecessary in practice: unsampled passengers and other effects are unknown.',
        'Sensitivity uses the same selected test sample at minimum transfer assumptions 3, 5, 7 minutes; slack-trigger classification remains fixed at original 5-minute assumption.',
        'No network delay propagation, dispatch feasibility, safety/headway, rolling stock, demand, capacity, downstream delay costs, or full rerouting model. No real-world effectiveness claim.',
        'The existing test set was already analysed in phases 13–16; this is a retrospective exploratory policy analysis, not fresh independent validation. No statistical significance or causal field claim.',
        'Later alternatives were analysed in Phase 14; their validity after multiple holds is not established, so this phase does not reuse departure gaps as mitigation savings.',
        'Supervisor approval of expanded scope and any required AI/code disclosure remain necessary.'
    ]
    tmp=Path(tempfile.mkdtemp(prefix='phase17_',dir=ROOT))
    try:
        (tmp/'FIGURES').mkdir(); tab.to_csv(tmp/'mitigation_scenarios.csv',index=False); station.to_csv(tmp/'mitigation_station_scenarios.csv',index=False); five.to_csv(tmp/'mitigation_five_minute_comparison.csv',index=False)
        plot_outputs(tab,tmp/'FIGURES')
        check(before=={str(f.relative_to(ROOT)):sha(f) for f in files},'All five source files remain byte-for-byte unchanged')
        summary={'primary_model':primary,'frozen_threshold':threshold,'test_connections':len(df),'unique_local_departures':int(df[DEPARTURE].drop_duplicates().shape[0]),'high_risk_connections':int(df.high.sum()),'policies':len(POLICIES),'scenario_policy_rows':len(tab),'checks_passed':len(CHECKS),'source_sha256':before,'limitations':notes}
        (tmp/'mitigation_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
        cols=['policy','baseline_infeasible','after_infeasible','preserved_connections','reduction_pct','held_departures','total_holding_minutes']
        table=five[cols].round(2).to_string(index=False)
        (tmp/'mitigation_report.txt').write_text('PHASE 17 — LOCAL HOLDING SIMULATION\n\n'+table+'\n\nASSUMPTIONS AND LIMITATIONS\n'+'\n'.join('- '+x for x in notes)+'\n\nCHECKS\n'+'\n'.join(CHECKS),encoding='utf-8')
        tmp.rename(OUT)
    finally:
        if tmp.exists(): shutil.rmtree(tmp)
    print('\nFIVE-MINUTE SCENARIO\n'+table,flush=True)
    print('\nOUTPUT:',OUT,flush=True)
    print('NO MODEL RETRAINING OR TEST THRESHOLD TUNING',flush=True)
    print('PHASE 17 COMPLETED — SIMULATED LOCAL EFFECTS ONLY',flush=True)

if __name__=='__main__':
    import sys
    if '--self-test' in sys.argv:
        self_test()
        print('SELF-TEST COMPLETED')
    else:
        main()
