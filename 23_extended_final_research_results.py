"""Consolidate existing research, verify saved table arithmetic and source hashes.
No model fitting, threshold tuning or changes to original results.
Run from the existing project. Produces a separate compact evidence directory.
"""
from pathlib import Path
import hashlib, json, shutil, tempfile
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'PHASE_23_EXTENDED_FINAL_RESULTS'
PRIMARY='C_upstream_schedule__Random_Forest'
FOLDERS={
 '15':'FINAL_RESEARCH_RESULTS','17':'PHASE_17_MITIGATION',
 '18A':'PHASE_18A_HORIZON_AUDIT','18B':'PHASE_18B_HORIZON_MODELS','18C':'PHASE_18C_VERIFICATION',
 '19':'PHASE_19_NETWORK_FEATURES','20':'PHASE_20_INTERVENTION_OPTIMISATION',
 '21B':'PHASE_21B_FEBRUARY_PREPROCESSING','21C':'PHASE_21C_TEMPORAL_VALIDATION',
 '22A':'PHASE_22A_STATION_CONNECTIONS','22B':'PHASE_22B_GEOGRAPHICAL_VALIDATION'}

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def audit_tables(root, check):
    def read(phase,name): return pd.read_csv(root/FOLDERS[phase]/name)
    def js(phase,name): return json.loads((root/FOLDERS[phase]/name).read_text(encoding='utf-8-sig'))
    base=js('15','final_research_summary.json')
    check(base['primary_model']==PRIMARY and base['test_connections']==10468 and base['five_minute_scenario_missed']==1922,'Phase 15 primary model and original scenario')
    m=read('17','mitigation_scenarios.csv'); h=read('18A','horizon_feature_coverage.csv'); d=read('18B','matched_horizon_comparison.csv'); a=read('19','network_ablation_metrics.csv'); t=read('20','test_policy_scenarios.csv'); v=read('21C','temporal_model_metrics.csv'); g=read('22B','geographical_model_metrics.csv'); s=read('22B','geographical_station_metrics.csv'); c=read('22A','additional_station_coverage.csv'); q=read('22B','geographical_macro_metrics.csv'); w=read('22B','geographical_without_hamburg.csv'); hc=read('18C','prediction_verification.csv')
    for phase,table,n in [('17',m,189),('18B',read('18B','horizon_model_metrics.csv'),84),('18B matched',d,12),('19',a,78),('20',t,108),('21C',v,24),('22B',g,12),('22B station',s,72)]: check(len(table)==n,f'{phase}: {n} saved rows')
    check((d.delta_ap_earlier_minus_15==0).all() and hc.matched_predictions.tolist()==[21978,3114] and hc.classification_differences.tolist()==[1,0] and (hc.max_score_difference<=1e-12).all() and hc.near_threshold_differences.tolist()==[1,0],'Matched horizon checks and near-threshold difference')
    check(h.loc[h.split.eq('test')].set_index('horizon_minutes').connections.to_dict()=={15:10468,30:3663,45:519,60:0},'Horizon coverage')
    for name,z in [('Phase 17',m),('Phase 20',t)]:
        check((z.baseline_infeasible-z.after_infeasible==z.preserved_connections).all() and (z.preserved_connections>=0).all(),name+' preservation arithmetic')
    check(np.allclose(t.mean_hold_per_departure,t.total_holding_minutes/t.unique_departures), 'Phase 20 holding costs')
    check((t.test_budget_exceeded==(t.mean_hold_per_departure>t.validation_budget+1e-12)).all(),'Phase 20 test budget flags')
    for name,z in [('Phase 21',v),('Phase 22',g),('Phase 22 station',s)]:
        check((z.true_negatives+z.false_positives+z.false_negatives+z.true_positives==z.connections).all() and (z.false_negatives+z.true_positives==z.positive_cases).all(),name+' confusion counts')
        check(np.allclose(z.accuracy,(z.true_negatives+z.true_positives)/z.connections),name+' accuracy arithmetic')
    check(g.model_name.is_unique and set(g.model_name)==set(v.model_name) and v.groupby('period').model_name.nunique().eq(12).all(),'Same 12 original model names')
    check(c.final_connections.sum()==562207 and c.positive_proxy_labels.sum()==25220 and c.eva.nunique()==6,'Additional station coverage')
    check(g.connections.eq(562207).all() and g.positive_cases.eq(25220).all(),'Geographical model cohort')
    check(v[v.period.eq('February')].connections.eq(70898).all() and v[v.period.eq('January')].connections.eq(10468).all(),'Temporal cohorts')
    agg=s.groupby('model_name')[['connections','positive_cases','true_negatives','false_positives','false_negatives','true_positives']].sum().sort_index()
    check(agg.equals(g.set_index('model_name')[agg.columns].sort_index()),'Station counts reconcile to pooled results')
    check(np.allclose(s.groupby('model_name').average_precision.mean().sort_index(),q.set_index('model_name').macro_average_precision.sort_index()),'Equal-ID macro AP reconciles')
    pv=v[v.model_name.eq(PRIMARY)].copy(); pg=g[g.model_name.eq(PRIMARY)].copy(); jan=pv[pv.period.eq('January')].iloc[0]; feb=pv[pv.period.eq('February')].iloc[0]; geo=pg.iloc[0]
    check(np.isclose(jan.average_precision,base['primary_test_ap']) and np.isclose(jan.roc_auc,base['primary_test_roc_auc']) and np.allclose([jan.threshold,feb.threshold,geo.threshold],jan.threshold),'Frozen primary threshold and original AP/AUC')
    high=t[(t.arrival_delay_minutes==5)&(t.validation_budget==3.75)].set_index('family'); hy=high.loc['hybrid']; risk=high.loc['risk']
    check(hy.preserved_connections==risk.preserved_connections==1730 and hy.total_holding_minutes==6730 and risk.total_holding_minutes==7150,'Phase 20 hybrid comparison')
    metrics=pd.concat([pv.assign(evaluation=pv.period),pg.assign(evaluation='Additional stations in February')],ignore_index=True)
    summary={'primary_model':PRIMARY,'january_test_connections':int(jan.connections),'february_original_station_connections':int(feb.connections),'february_additional_station_connections':int(geo.connections),'primary_ap':{'January':float(jan.average_precision),'February original stations':float(feb.average_precision),'February additional stations':float(geo.average_precision)},'primary_roc_auc':{'January':float(jan.roc_auc),'February original stations':float(feb.roc_auc),'February additional stations':float(geo.roc_auc)},'hybrid_five_minute_preserved':int(hy.preserved_connections),'hybrid_holding_minutes':int(hy.total_holding_minutes),'risk_holding_minutes':int(risk.total_holding_minutes),'hybrid_reduction_pct':float(hy.reduction_pct),'model_retraining_performed_by_phase23':False,'test_threshold_tuning_performed_by_phase23':False}
    return metrics, high.reset_index(), g,q,w,summary

def fix_geo(g,q,w,path):
    z=g[['model_name','average_precision']].merge(q[['model_name','macro_average_precision']],on='model_name',validate='one_to_one').merge(w[['model_name','average_precision']],on='model_name',suffixes=('_pooled','_without_hamburg'),validate='one_to_one').set_index('model_name')
    z.index=z.index.str.replace('__',' | ',regex=False).str.replace('_',' ',regex=False)
    z.columns=['Pooled','Equal-ID macro','Excluding Hamburg']
    fig,ax=plt.subplots(figsize=(12,8)); z.plot.barh(ax=ax,color=['#386b93','#68a99e','#bd9260'],width=.8)
    ax.set_xlabel('Average precision'); ax.set_ylabel(''); ax.set_title('Geographical evaluation: pooled, macro and Hamburg-excluded AP',pad=18); ax.grid(axis='x',alpha=.2); ax.set_axisbelow(True)
    ax.legend(loc='upper center',bbox_to_anchor=(.5,-.085),ncol=3,frameon=False)
    fig.subplots_adjust(left=.36,right=.97,top=.92,bottom=.15); fig.savefig(path,dpi=300,bbox_inches='tight'); plt.close(fig)

LIMITS=[
 'Connection opportunities and timing-based proxy outcomes are not passenger counts or observed passenger waiting times.',
 'January test dates were reused in exploratory phases 17–20; results are descriptive, not independent confirmatory evidence.',
 'Holding simulations use simplified local delays and costs, without actual passenger demand, capacity, network-wide propagation or dispatcher constraints. No real-world disruption reduction demonstrated.',
 'Phase 20 budgets constrain validation selection; some test policies exceed them. No test tuning.',
 'Phase 18 earlier cutoffs have lower coverage; 45-minute results exploratory, 60 minutes unsupported. Identical matched AP is not population equivalence.',
 'Static station features can duplicate station identity; feature associations are not causal.',
 'February is one later month. Additional stations were absent from supervised January data but present in the January graph; the geographical evaluation also changes month relative to January.',
 'Two Hamburg identifiers retained separately. Hamburg dominates pooled results. Report station and macro/exclusion metrics and consider differing positive-label rates.',
 'Frozen classification threshold transfers poorly to some new stations. Do not select a replacement primary model on the external evaluation data.',
 'No claim of nationwide generalisability, calibrated probabilities, statistical superiority or actual intervention efficacy.',
 'Final research questions, scope and academic integrity compliance require supervisor/university confirmation.' ]

def main():
    if OUT.exists(): raise FileExistsError(f'{OUT.name} exists; preserve or rename it before rerunning')
    checks=[]
    def check(ok,msg):
        if not bool(ok): raise ValueError('VERIFICATION FAILED: '+msg)
        checks.append(msg); print('PASS:',msg,flush=True)
    for folder in FOLDERS.values(): check((ROOT/folder).is_dir(),folder+' present')
    metrics,high,g,q,w,summary=audit_tables(ROOT,check)
    # Compare historical source hashes recorded by each phase to current files.
    checked={}
    for phase,folder in FOLDERS.items():
        if phase=='15': continue
        for f in (ROOT/folder).glob('*.json'):
            info=json.loads(f.read_text(encoding='utf-8-sig'))
            for field in ('source_hashes','source_sha256'):
                mapping=info.get(field,{})
                if not isinstance(mapping,dict): continue
                for name,expected in mapping.items():
                    if not isinstance(expected,str) or len(expected)!=64: continue
                    rel=Path(name.replace('\\','/'))
                    p=ROOT/rel
                    if not p.is_file() and phase=='18A': p=ROOT/'PROCESSED_DATASETS'/rel
                    if not p.is_file() and phase=='18B': p=ROOT/FOLDERS['18A']/rel
                    if not p.is_file(): raise FileNotFoundError(f'{f.name}: {p}')
                    actual=checked.get(p)
                    if actual is None: actual=sha(p); checked[p]=actual
                    check(actual==expected,f'{phase} recorded source hash: {p.relative_to(ROOT)}')
    with tempfile.TemporaryDirectory(prefix='PHASE_23_WORK_',dir=ROOT) as temp:
        stage=Path(temp)/'output'; stage.mkdir(); figs=stage/'FIGURES'; figs.mkdir(); evidence=stage/'EVIDENCE'; evidence.mkdir(); inventory=[]; manifest=[]
        for phase,folder in FOLDERS.items():
            source=ROOT/folder; target=evidence/phase; target.mkdir()
            candidates=[p for p in source.rglob('*') if p.is_file() and p.suffix.lower() in {'.csv','.json','.txt','.py'}]
            for p in candidates:
                dest=target/p.relative_to(source); dest.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(p,dest)
                manifest.append({'source':p.relative_to(ROOT).as_posix(),'sha256':sha(p),'copy':dest.relative_to(stage).as_posix()})
        sources=[(p,False) for p in sorted((ROOT/'FIGURES_REVISED').glob('*.png'))]; check(len(sources)==27,'27 revised original figures')
        for phase in ('17','18B','19','20','21C','22B'):
            for p in sorted((ROOT/FOLDERS[phase]).rglob('*.png')):
                if p.name=='18B_02_matched_horizon_ap.png': p=ROOT/FOLDERS['18C']/'18B_02_matched_horizon_ap_REVISED.png'
                sources.append((p,p.name=='22_02_geographical_comparison.png'))
        check(len(sources)==39 and len({p.name for p,_ in sources})==39,'39 distinct final figure sources')
        for p,regenerate in sources:
            with Image.open(p) as im: im.verify()
            dest=figs/p.name
            if regenerate: fix_geo(g,q,w,dest)
            else: shutil.copy2(p,dest)
            with Image.open(dest) as im: width,height=im.size; dpi=im.info.get('dpi',(None,None)); im.verify()
            inventory.append({'figure':dest.name,'source':p.relative_to(ROOT).as_posix(),'source_sha256':sha(p),'output_sha256':sha(dest),'width_px':width,'height_px':height,'dpi_x':dpi[0],'dpi_y':dpi[1],'layout_regenerated':regenerate})
        pd.DataFrame(inventory).to_csv(stage/'figure_inventory.csv',index=False)
        pd.DataFrame(manifest).to_csv(stage/'evidence_manifest.csv',index=False)
        pd.DataFrame([{'source':p.relative_to(ROOT).as_posix(),'sha256':h} for p,h in checked.items()]).to_csv(stage/'verified_source_hashes.csv',index=False)
        metrics.to_csv(stage/'primary_model_comparison.csv',index=False); high.to_csv(stage/'five_minute_policy_comparison.csv',index=False)
        summary.update({'figures':39,'checks_passed':len(checks),'unique_recorded_sources_hashed':len(checked),'limitations':LIMITS})
        (stage/'extended_research_summary.json').write_text(json.dumps(summary,indent=2,allow_nan=False),encoding='utf-8')
        (stage/'research_limitations.txt').write_text('\n'.join(f'{i}. {l}' for i,l in enumerate(LIMITS,1))+'\n',encoding='utf-8')
        (stage/'verification_checks.txt').write_text('\n'.join('PASS: '+x for x in checks)+'\n',encoding='utf-8')
        (stage/'extended_research_report.txt').write_text('EXTENDED FINAL RESEARCH EVIDENCE\nConsolidation of saved evidence; not a new experiment or academic approval.\n\n'+json.dumps(summary,indent=2)+'\n\nPRIMARY MODEL\n'+metrics.to_string(index=False)+'\n\nFIVE-MINUTE POLICY COMPARISON (validation budget 3.75)\n'+high.to_string(index=False)+'\n',encoding='utf-8')
        stage.rename(OUT)
    print('FINAL FIGURES: 39\nOUTPUT:',OUT,flush=True)
    print('PHASE 23 COMPLETED - ORIGINAL FILES UNCHANGED - NO MODEL TRAINING',flush=True)

if __name__=='__main__': main()
