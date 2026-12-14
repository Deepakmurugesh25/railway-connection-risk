"""Phase 20: validation-selected local holding policies; exploratory test evaluation.
No original model fitting or source-file changes. Run from project directory.
"""
from pathlib import Path
import hashlib, json, shutil, tempfile, sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parent
P=ROOT/'PROCESSED_DATASETS'; R=ROOT/'RESULTS'; OUT=ROOT/'PHASE_20_INTERVENTION_OPTIMISATION'
KEY=['eva','arrival_event_id','departure_event_id']; DEP=['eva','departure_event_id']
DELAYS=[0,1,2,3,4,5,10,15,30]; SELECT_DELAYS=[3,5,10,15]; BUDGETS=[1.25,2.5,3.75]
CHECKS=[]
def check(ok,msg):
    if not bool(ok): raise ValueError('CHECK FAILED: '+msg)
    CHECKS.append(msg); print('PASS:',msg,flush=True)
def sha(f):
    h=hashlib.sha256()
    with f.open('rb') as s:
        for chunk in iter(lambda:s.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()

def prepare(d):
    d=d.copy().reset_index(drop=True)
    dep=d.groupby(DEP,sort=False,dropna=False).ngroup().to_numpy(dtype=int)
    n=int(dep.max())+1
    slack=np.full(n,np.inf); score=np.full(n,-np.inf)
    np.minimum.at(slack,dep,d.transfer_minutes.to_numpy(float)-5)
    np.maximum.at(score,dep,d.risk_score.to_numpy(float))
    return dict(dep=dep,n=n,slack=slack,score=score,transfer=d.transfer_minutes.to_numpy(float))

def policy(name,family,cap,slack=None,risk=None):
    return dict(policy=name,family=family,hold_minutes=cap,slack_threshold=slack,risk_threshold=risk)

def hold_vector(z,p):
    family=p['family']; mask=np.ones(z['n'],dtype=bool)
    if family in ('slack','hybrid'): mask &= z['slack']<=p['slack_threshold']
    if family in ('risk','hybrid'): mask &= z['score']>=p['risk_threshold']
    if family=='none': mask[:]=False
    return p['hold_minutes']*mask.astype(int)

def evaluate(z,p,delays=DELAYS):
    holds=hold_vector(z,p); cost=int(holds.sum()); held=int(np.count_nonzero(holds)); local=holds[z['dep']]
    rows=[]
    for delay in delays:
        base=z['transfer']-delay<5; after=z['transfer']-delay+local<5
        saved=base & ~after
        b=int(base.sum()); a=int(after.sum()); s=int(saved.sum())
        if b-a!=s or (after & ~base).any(): raise ValueError('Invalid counterfactual arithmetic')
        saved_dep=np.bincount(z['dep'],weights=saved,minlength=z['n'])
        rows.append(dict(p,arrival_delay_minutes=delay,connections=len(base),unique_departures=z['n'],baseline_infeasible=b,after_infeasible=a,preserved_connections=s,reduction_pct=100*s/b if b else np.nan,held_departures=held,total_holding_minutes=cost,mean_hold_per_departure=cost/z['n'],held_without_preserved_sample_connections=int(((holds>0)&(saved_dep==0)).sum())))
    return rows

def candidates(z,threshold):
    rows=[]
    for family in ['all','slack','risk','hybrid']:
        # A zero-hold alternative guarantees every family can satisfy each validation budget.
        rows.append(policy(f'{family}_zero',family,0,slack=5 if family in ('slack','hybrid') else None,risk=threshold if family in ('risk','hybrid') else None))
        risk_values=sorted(set([threshold]+[float(v) for v in np.quantile(z['score'],[.25,.5,.75,.9])]))
        for cap in range(1,6):
            if family=='all': rows.append(policy(f'all_{cap}',family,cap))
            elif family=='slack':
                for s in [0,2,5,10]: rows.append(policy(f'slack_{cap}_{s}',family,cap,slack=s))
            elif family=='risk':
                for j,t in enumerate(risk_values): rows.append(policy(f'risk_{cap}_{j}',family,cap,risk=t))
            else:
                for j,t in enumerate(risk_values): rows.append(policy(f'hybrid_{cap}_{j}',family,cap,slack=5,risk=t))
    return rows

def choose(z,grid):
    rows=[]
    for p in grid:
        e=evaluate(z,p,SELECT_DELAYS)
        rows.append(dict(p,validation_mean_preserved=float(np.mean([r['preserved_connections'] for r in e])),validation_total_preserved_across_scenarios=sum(r['preserved_connections'] for r in e),validation_total_holding_minutes=e[0]['total_holding_minutes'],validation_mean_hold=e[0]['mean_hold_per_departure']))
    table=pd.DataFrame(rows)
    selected=[]
    for family in ['all','slack','risk','hybrid']:
        for budget in BUDGETS:
            eligible=table[(table.family==family)&(table.validation_mean_hold<=budget+1e-12)].sort_values(['validation_mean_preserved','validation_mean_hold','hold_minutes','policy'],ascending=[False,True,True,True])
            r=eligible.iloc[0].to_dict(); r['validation_budget']=budget; selected.append(r)
    return table,pd.DataFrame(selected)

def load(split,primary,threshold):
    cols=KEY+['station_name','arrival_planned_time','departure_planned_time','prediction_time','missed_connection','split']
    d=pd.read_parquet(P/f'final_ml_{split}.parquet',columns=cols)
    pred=pd.read_parquet(R/f'ml_{split}_predictions.parquet',columns=KEY+['model_name','prediction_time','risk_score','actual_proxy_label','predicted_label','classification_threshold'])
    pred=pred[pred.model_name.eq(primary)]
    expected={'validation':9022,'test':10468}[split]
    check(len(d)==len(pred)==expected and d['split'].eq(split).all(),split+' expected rows')
    for f in [d,pred]: check(f[KEY].notna().all().all() and not f.duplicated(KEY).any(),split+' complete unique keys')
    d=d.merge(pred,on=KEY,validate='one_to_one',suffixes=('','_frozen'))
    check(len(d)==expected and d.missed_connection.eq(d.actual_proxy_label).all() and d.missed_connection.isin([0,1]).all(),split+' keys and labels reconciled')
    check(d.risk_score.between(0,1).all() and np.allclose(d.classification_threshold,threshold,rtol=0,atol=1e-12) and d.predicted_label.eq(d.risk_score.ge(threshold).astype(int)).all(),split+' frozen predictions and thresholds')
    for c in ['arrival_planned_time','departure_planned_time','prediction_time','prediction_time_frozen']:
        d[c]=pd.to_datetime(d[c]); check(d[c].notna().all(),split+' '+c+' complete')
    check(d.prediction_time.eq(d.prediction_time_frozen).all() and d.prediction_time.le(d.departure_planned_time).all(),split+' scores precede departure')
    d['transfer_minutes']=(d.departure_planned_time-d.arrival_planned_time).dt.total_seconds()/60
    check(d.transfer_minutes.between(5,60).all(),split+' transfer range')
    check(d.station_name.notna().all() and d.groupby(DEP).station_name.nunique().eq(1).all() and d.groupby(DEP).departure_planned_time.nunique().eq(1).all(),split+' local departure consistency')
    return d

def self_test():
    d=pd.DataFrame({'eva':['A']*3,'departure_event_id':['x','x','y'],'transfer_minutes':[6.,8.,20.],'risk_score':[.9,.2,.1]})
    z=prepare(d); r=evaluate(z,policy('test','risk',5,risk=.5),[5])[0]
    check(r['preserved_connections']==2 and r['total_holding_minutes']==5 and r['held_departures']==1,'Synthetic shared departure cost counted once')
    r=evaluate(z,policy('test','risk',2,risk=.5),[5])[0]
    check(r['preserved_connections']==1 and r['total_holding_minutes']==2,'Synthetic partial recovery')
    table,sel=choose(z,candidates(z,.5)); check(len(sel)==12 and (sel.validation_mean_hold<=sel.validation_budget+1e-12).all(),'Synthetic budget-constrained policy selection')

def main():
    self_test()
    if OUT.exists(): raise SystemExit('Output folder already exists; preserve the earlier run.')
    files=[P/'final_ml_validation.parquet',P/'final_ml_test.parquet',R/'ml_validation_predictions.parquet',R/'ml_test_predictions.parquet',R/'ml_model_registry.json',ROOT/'PHASE_17_MITIGATION'/'mitigation_scenarios.csv']
    before={str(f.relative_to(ROOT)):sha(f) for f in files}
    reg=json.loads(files[4].read_text(encoding='utf-8-sig')); primary=reg['best_validation_model']; threshold=float(reg['models'][primary]['threshold'])
    val=load('validation',primary,threshold); zv=prepare(val)
    grid=candidates(zv,threshold); gridmap={p['policy']:p for p in grid}
    table,sel=choose(zv,grid); check(len(sel)==12 and (sel.validation_mean_hold<=sel.validation_budget+1e-12).all(),'All 12 policies selected using validation only')
    print('VALIDATION POLICY SELECTION FROZEN',flush=True)
    test=load('test',primary,threshold); zt=prepare(test)
    check(zv['n']>0 and zt['n']==1826,'Expected test local departure count')
    check(val.prediction_time.max()<test.prediction_time.min(),'Validation precedes test chronologically')
    # Reproduce original Phase 17 comparisons with exactly the original triggers.
    benches=[policy('S0_no_hold','none',0),policy('S1_all_2','all',2),policy('S2_all_5','all',5),policy('S3_slack_2','slack',2,slack=5),policy('S4_slack_5','slack',5,slack=5),policy('S5_risk_2','risk',2,risk=threshold),policy('S6_risk_5','risk',5,risk=threshold)]
    bench=pd.DataFrame([r for p in benches for r in evaluate(zt,p)])
    prev=pd.read_csv(files[5]); prev=prev[prev.minimum_transfer_minutes.eq(5)]
    comp=bench.merge(prev,on=['policy','arrival_delay_minutes'],validate='one_to_one',suffixes=('','_17'))
    check(len(comp)==63 and all(comp[c].eq(comp[c+'_17']).all() for c in ['baseline_infeasible','after_infeasible','preserved_connections','held_departures','total_holding_minutes']),'All 63 Phase 17 primary scenario-policy results reproduced')
    rows=[]
    for s in sel.itertuples(index=False):
        for r in evaluate(zt,gridmap[s.policy]):
            rows.append(dict(r,validation_budget=s.validation_budget,validation_mean_hold=s.validation_mean_hold,validation_mean_preserved=s.validation_mean_preserved,test_budget_exceeded=r['mean_hold_per_departure']>s.validation_budget+1e-12))
    results=pd.DataFrame(rows); check(len(results)==108,'All 12 frozen selections evaluated on nine test scenarios')
    five=results[results.arrival_delay_minutes.eq(5)].copy()
    check(five.baseline_infeasible.eq(1922).all(),'Five-minute original baseline reproduced')
    notes=['Exploratory offline local holding experiment; prior test sample already analysed in earlier phases.', 'Policies selected on validation by mean preserved candidate opportunities across 3, 5, 10 and 15 minute equal-weight scenario delays; no test-based policy selection or model tuning.', 'Holding budgets are mean minutes per sampled local departure, inclusive of zero holds. They constrain validation selection; test excess is reported, not corrected.', 'Candidate policy grid: fixed holds 1–5 minutes, slack thresholds 0/2/5/10 minutes, risk thresholds from validation departure-level score quantiles and original frozen classifier threshold, hybrid uses slack <=5 AND risk cutoff. Zero hold always allowed.', 'Risk scores and timetable features are frozen. A single fixed hold per local departure uses the maximum risk or minimum scheduled slack of sampled incoming candidates. No realised labels or realised delay are used by the policy.', 'Simulated incoming delays are common to all candidates; outgoing trains initially on time. Minimum transfer 5 minutes. Benefit counts candidate opportunities, not passengers; cost is local departure holding minutes, not actual passenger or network cost.', 'No operational constraints, passenger demand, downstream propagation, real rerouting or field validation. No real-world disruption reduction claim. Test comparisons are descriptive and not independent external validation.', 'Supervisory approval and required AI/code disclosure remain necessary.']
    tmp=Path(tempfile.mkdtemp(prefix='phase20_',dir=ROOT))
    try:
        (tmp/'FIGURES').mkdir(); table.to_csv(tmp/'validation_policy_grid.csv',index=False); sel.to_csv(tmp/'validation_selected_policies.csv',index=False); results.to_csv(tmp/'test_policy_scenarios.csv',index=False); five.to_csv(tmp/'five_minute_comparison.csv',index=False); bench.to_csv(tmp/'phase17_benchmarks.csv',index=False)
        fig,ax=plt.subplots(figsize=(8,5.4));
        for family,g in five.groupby('family'):
            ax.scatter(g.mean_hold_per_departure,g.preserved_connections,label=family,s=60)
        ax.set(xlabel='Mean local holding minutes per sampled departure',ylabel='Candidate connections preserved',title='Validation-selected policies: 5-minute test delay'); ax.legend(); ax.grid(alpha=.25); fig.tight_layout(); fig.savefig(tmp/'FIGURES'/'20_01_policy_tradeoff.png',dpi=300); plt.close(fig)
        fig,ax=plt.subplots(figsize=(8,5.4));
        for family,g in five.groupby('family'):
            ax.plot(g.validation_budget,g.mean_hold_per_departure,marker='o',label=family)
        ax.plot(BUDGETS,BUDGETS,'k--',label='Budget reference'); ax.set(xlabel='Validation budget (mean minutes per departure)',ylabel='Realised test mean holding minutes',title='Holding budget transfer to test sample'); ax.legend(); ax.grid(alpha=.25); fig.tight_layout(); fig.savefig(tmp/'FIGURES'/'20_02_budget_transfer.png',dpi=300); plt.close(fig)
        check(before=={str(f.relative_to(ROOT)):sha(f) for f in files},'All six source files unchanged')
        summary=dict(primary_model=primary,original_classifier_threshold=threshold,validation_connections=len(val),test_connections=len(test),validation_policy_candidates=len(grid),selected_policies=len(sel),test_scenario_rows=len(results),checks_passed=len(CHECKS),source_sha256=before,limitations=notes)
        (tmp/'optimisation_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
        cols=['family','validation_budget','policy','preserved_connections','after_infeasible','total_holding_minutes','mean_hold_per_departure','test_budget_exceeded']; display=five[cols].round(4).to_string(index=False)
        (tmp/'optimisation_report.txt').write_text('PHASE 20 — VALIDATION-SELECTED LOCAL HOLDING POLICIES\n\n'+display+'\n\nASSUMPTIONS\n'+'\n'.join('- '+n for n in notes)+'\n\nCHECKS\n'+'\n'.join(CHECKS),encoding='utf-8')
        tmp.rename(OUT)
    finally:
        if tmp.exists(): shutil.rmtree(tmp)
    print('\nFIVE-MINUTE TEST COMPARISON\n'+display,flush=True); print('OUTPUT:',OUT,flush=True); print('PHASE 20 COMPLETED - ORIGINAL FILES UNCHANGED',flush=True)

if __name__=='__main__':
    if '--self-test' in sys.argv: self_test(); print('SELF-TEST COMPLETED')
    else: main()
