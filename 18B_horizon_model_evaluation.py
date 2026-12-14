"""Phase 18B: exploratory horizon-specific ML and paired-cohort evaluation.
Original phases remain read-only. Run from the thesis project folder.
"""
from pathlib import Path
import hashlib, json, os, sys, tempfile
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (average_precision_score, roc_auc_score, precision_recall_curve,
    precision_score, recall_score, f1_score, confusion_matrix, brier_score_loss)
from xgboost import XGBClassifier
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

KEY=['eva','arrival_event_id','departure_event_id']
NUM=['scheduled_transfer_minutes','arrival_hour','departure_hour','day_of_week','is_weekend','is_peak_hour','hour_sin','hour_cos']
CAT=['eva','arrival_train_type','departure_train_type','platform_group']
UP=['upstream_available','upstream_sequence_gap','upstream_scheduled_travel_minutes']
SPLITS=['train','validation','test']
H=[15,30,45]
TARGET='missed_connection'
SEED=42
JOBS=min(4,os.cpu_count() or 1)
ALG=['Logistic_Regression','Random_Forest','XGBoost']
GROUPS={'A_baseline':NUM,'C_upstream_schedule':NUM+UP}
PARAMS={'Logistic_Regression':{'C':1.0},'Random_Forest':{'n_estimators':150,'max_depth':8,'min_samples_leaf':10},'XGBoost':{'n_estimators':150,'max_depth':3,'learning_rate':.05}}
EXPECTED={15:[27663,9022,10468],30:[9225,2909,3663],45:[1253,457,519]}

def check(ok,msg):
    if not bool(ok): raise ValueError(msg)
    print('PASS:',msg,flush=True)

def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()

def build(algorithm,group):
    steps=[('impute',SimpleImputer(strategy='median',keep_empty_features=True))]
    if algorithm=='Logistic_Regression': steps.append(('scale',StandardScaler()))
    cat=Pipeline([('impute',SimpleImputer(strategy='constant',fill_value='Unknown')),('encode',OneHotEncoder(handle_unknown='ignore',sparse_output=False))])
    pre=ColumnTransformer([('num',Pipeline(steps),GROUPS[group]),('cat',cat,CAT)],remainder='drop')
    p=PARAMS[algorithm]
    if algorithm=='Logistic_Regression': model=LogisticRegression(**p,max_iter=3000,random_state=SEED)
    elif algorithm=='Random_Forest': model=RandomForestClassifier(**p,random_state=SEED,n_jobs=JOBS)
    else: model=XGBClassifier(**p,objective='binary:logistic',eval_metric='logloss',tree_method='hist',subsample=.8,colsample_bytree=.8,random_state=SEED,n_jobs=JOBS)
    return Pipeline([('preprocess',pre),('model',model)])

def prepare(d,group):
    x=d[GROUPS[group]+CAT].copy()
    for c in GROUPS[group]: x[c]=pd.to_numeric(x[c],errors='raise').astype(float).replace([np.inf,-np.inf],np.nan)
    for c in CAT: x[c]=x[c].astype(object).where(x[c].notna(),np.nan)
    return x

def threshold(y,s):
    p,r,t=precision_recall_curve(y,s)
    if not len(t): return .5
    f=np.divide(2*p[:-1]*r[:-1],p[:-1]+r[:-1],out=np.zeros(len(t)),where=(p[:-1]+r[:-1])>0)
    return float(t[np.argmax(f)])

def evaluate(y,s,t):
    pred=(s>=t).astype(int); tn,fp,fn,tp=confusion_matrix(y,pred,labels=[0,1]).ravel()
    return dict(connections=len(y),positive_proxy_labels=int(np.sum(y)),positive_rate=float(np.mean(y)),average_precision=average_precision_score(y,s),roc_auc=roc_auc_score(y,s),f1=f1_score(y,pred,zero_division=0),precision=precision_score(y,pred,zero_division=0),recall=recall_score(y,pred,zero_division=0),brier=brier_score_loss(y,s),tn=int(tn),fp=int(fp),fn=int(fn),tp=int(tp),threshold=t)

def split_frames(d):
    return {s:d[d.split.eq(s)].sort_values(KEY).reset_index(drop=True) for s in SPLITS}

def run_one(d,cohort,h,group,alg):
    q=split_frames(d)
    for s in SPLITS:
        if q[s][TARGET].nunique()!=2: raise ValueError(f'Both classes required: {cohort}/{h}/{s}')
    model=build(alg,group)
    model.fit(prepare(q['train'],group),q['train'][TARGET].astype(int))
    val=q['validation']; test=q['test']
    v=model.predict_proba(prepare(val,group))[:,1]
    t=threshold(val[TARGET].astype(int),v)
    score=model.predict_proba(prepare(test,group))[:,1]
    if not np.isfinite(score).all() or not ((score>=0)&(score<=1)).all(): raise ValueError('Invalid score')
    info=dict(cohort=cohort,horizon_minutes=h,feature_group=group,algorithm=alg)
    results=[dict(info,split='validation',**evaluate(val[TARGET].astype(int),v,t)),dict(info,split='test',**evaluate(test[TARGET].astype(int),score,t))]
    prediction=test[KEY+['station_name','prediction_time',TARGET]].copy()
    for k,value in info.items(): prediction[k]=value
    prediction['risk_score']=score; prediction['threshold']=t; prediction['predicted_label']=(score>=t).astype(int)
    return results,prediction

def subset(d,ref):
    return d.merge(ref[KEY+['split']],on=KEY+['split'],how='inner',validate='one_to_one')

def selftest():
    rng=np.random.default_rng(42); n=90
    d=pd.DataFrame({k:rng.normal(size=n) for k in NUM+UP})
    for k in CAT: d[k]='A'
    d['arrival_event_id']=[str(i) for i in range(n)]; d['departure_event_id']='B'; d['station_name']='Example'; d['prediction_time']=pd.Timestamp('2025-01-08'); d['split']=np.repeat(SPLITS,30); d[TARGET]=np.tile([0,1],45)
    d.loc[::5,'upstream_sequence_gap']=np.nan
    for alg in ALG:
        r,p=run_one(d,'synthetic',15,'C_upstream_schedule',alg)
        assert len(r)==2 and len(p)==30 and r[1]['tn']+r[1]['fp']+r[1]['fn']+r[1]['tp']==30
    print('SELF-TEST PASSED: all three algorithms, validation thresholds, test metrics and prediction export logic')

def main():
    root=Path(__file__).resolve().parent; source=root/'PHASE_18A_HORIZON_AUDIT'; out=root/'PHASE_18B_HORIZON_MODELS'
    if out.exists(): raise SystemExit('Output exists; preserve or rename it before rerunning.')
    files=[source/'horizon_features.parquet',source/'feature_policy.json',source/'horizon_feature_coverage.csv']
    before={p.name:digest(p) for p in files}
    policy=json.loads(files[1].read_text(encoding='utf-8'))
    check(policy['baseline_numeric']==NUM and policy['baseline_categorical']==CAT and policy['recomputed_upstream_schedule']==UP and policy['target']==TARGET,'Predictor whitelist matches Phase 18A')
    for name,sha in policy['source_sha256'].items(): check(digest(root/'PROCESSED_DATASETS'/name)==sha,'Original source hash matches Phase 18A: '+name)
    d=pd.read_parquet(files[0]); d['prediction_time']=pd.to_datetime(d.prediction_time); d['arrival_planned_time']=pd.to_datetime(d.arrival_planned_time)
    check(set(d.horizon_minutes.unique())==set(H),'Only supported horizons included')
    check(d[KEY].notna().all().all() and not d.duplicated(KEY+['horizon_minutes']).any(),'Unique complete horizon keys')
    check(d[TARGET].isin([0,1]).all() and d.split.isin(SPLITS).all(),'Valid target and partition labels')
    check(d.prediction_time.eq(d.arrival_planned_time-pd.to_timedelta(d.horizon_minutes,unit='min')).all(),'Prediction cutoffs reproduced')
    for col in ['arrival_plan_snapshot','departure_plan_snapshot','upstream_snapshot']:
        ts=pd.to_datetime(d[col]); ok=(ts<=d.prediction_time) | (ts.isna() if col=='upstream_snapshot' else False)
        check(ok.all(),col+' passes recorded cutoff')
    check(d.groupby(KEY).split.nunique().max()==1 and d.groupby(KEY)[TARGET].nunique().max()==1,'Consistent labels and partitions across horizons')
    native={h:d[d.horizon_minutes.eq(h)].copy() for h in H}
    for h in H:
        q=split_frames(native[h]); check([len(q[s]) for s in SPLITS]==EXPECTED[h],f'{h} minute counts match audit')
        check(q['train'].prediction_time.max()<q['validation'].prediction_time.min() and q['validation'].prediction_time.max()<q['test'].prediction_time.min(),f'{h} minute chronological separation')
    jobs=[('native',h,native[h]) for h in H]
    # Compare horizons on the SAME train, validation and test keys, not only same test set.
    for h in [30,45]:
        a=subset(native[15],native[h]); b=native[h]
        check(len(a)==len(b),f'15 vs {h} matched cohort complete')
        a0=a.sort_values(KEY).reset_index(drop=True); b0=b.sort_values(KEY).reset_index(drop=True)
        check(a0[KEY+['split',TARGET]+[k for k in NUM+CAT if k not in KEY]].equals(b0[KEY+['split',TARGET]+[k for k in NUM+CAT if k not in KEY]]),f'15 vs {h}: baseline features and labels identical')
        jobs += [(f'matched_{h}',15,a),(f'matched_{h}',h,b)]
    results=[]; predictions=[]; i=0
    for cohort,h,frame in jobs:
        for group in GROUPS:
            for alg in ALG:
                i+=1; print(f'FIT {i}/42: {cohort} | {h} min | {group} | {alg}',flush=True)
                r,p=run_one(frame,cohort,h,group,alg); results.extend(r); predictions.append(p)
    metrics=pd.DataFrame(results); preds=pd.concat(predictions,ignore_index=True)
    check(len(metrics)==84 and i==42,'All 42 fixed-configuration fits and 84 metric rows completed')
    tests=metrics[metrics.split.eq('test')].copy(); differences=[]
    for h in [30,45]:
        for group in GROUPS:
            for alg in ALG:
                x=tests[(tests.cohort==f'matched_{h}')&(tests.feature_group==group)&(tests.algorithm==alg)].set_index('horizon_minutes')
                delta=float(x.loc[h,'average_precision']-x.loc[15,'average_precision'])
                differences.append(dict(earlier_horizon=h,feature_group=group,algorithm=alg,test_connections=int(x.loc[h,'connections']),ap_15=x.loc[15,'average_precision'],ap_earlier=x.loc[h,'average_precision'],delta_ap_earlier_minus_15=delta,delta_roc_auc=x.loc[h,'roc_auc']-x.loc[15,'roc_auc']))
                if group=='A_baseline':
                    check(abs(delta)<1e-8,f'Matched baseline AP invariant: {h} {alg}')
    delta=pd.DataFrame(differences)
    check(before=={p.name:digest(p) for p in files},'Phase 18A files unchanged')
    for name,sha in policy['source_sha256'].items(): check(digest(root/'PROCESSED_DATASETS'/name)==sha,'Original source remains unchanged: '+name)
    with tempfile.TemporaryDirectory(dir=root,prefix='phase18b_tmp_') as tmp:
        stage=Path(tmp)/'output'; stage.mkdir(); fig=stage/'FIGURES'; fig.mkdir()
        metrics.to_csv(stage/'horizon_model_metrics.csv',index=False); tests.to_csv(stage/'horizon_test_results.csv',index=False); preds.to_parquet(stage/'horizon_test_predictions.parquet',index=False); delta.to_csv(stage/'matched_horizon_comparison.csv',index=False)
        native_tests=tests[tests.cohort.eq('native')]
        f,ax=plt.subplots(figsize=(9,5));
        for (group,alg),q in native_tests.groupby(['feature_group','algorithm']):
            q=q.sort_values('horizon_minutes'); ax.plot(q.horizon_minutes,q.average_precision,marker='o',label=f'{group[0]} / {alg.replace("_"," ")}')
        q=native_tests[native_tests.feature_group.eq('A_baseline')&native_tests.algorithm.eq(ALG[0])].sort_values('horizon_minutes'); ax.plot(q.horizon_minutes,q.positive_rate,'k--',label='Positive rate (no-skill reference)'); ax.set(xticks=H,xlabel='Minutes before scheduled arrival',ylabel='Average precision',title='Native horizon cohorts (different samples)'); ax.grid(alpha=.2); ax.legend(fontsize=8); f.tight_layout(); f.savefig(fig/'18B_01_native_horizon_ap.png',dpi=300); plt.close(f)
        f,axes=plt.subplots(1,2,figsize=(10,4.5),sharey=True)
        for ax,h in zip(axes,[30,45]):
            q=delta[(delta.earlier_horizon==h)&(delta.feature_group=='C_upstream_schedule')]; ax.bar(q.algorithm.str.replace('_',' '),q.delta_ap_earlier_minus_15); ax.axhline(0,color='black',linewidth=1); ax.set_title(f'15 vs {h} min (n={int(q.test_connections.iloc[0]):,})'); ax.tick_params(axis='x',rotation=25); ax.grid(axis='y',alpha=.2)
        axes[0].set_ylabel('AP difference (earlier minus 15 min)'); f.suptitle('Matched cohorts: upstream schedule features'); f.tight_layout(); f.savefig(fig/'18B_02_matched_horizon_ap.png',dpi=300); plt.close(f)
        summary={'fits':42,'metrics_rows':84,'horizons_evaluated':H,'unsupported_horizon':60,'feature_groups':GROUPS,'categorical_features':CAT,'fixed_parameters':PARAMS,'seed':SEED,'threshold_rule':'Maximum validation F1; no test threshold tuning','cohort_design':'Native horizons and paired 15 vs 30/45, matching all three splits','source_sha256':before,'limitations':['Exploratory extension using previously analysed January test dates; no external validation.','15-minute models newly fitted with fixed parameters and recomputed Phase 18A features; not replacements for Phase 12 frozen models.','No live operational validation; schedule snapshot availability is a proxy.','45-minute cohort small; native cohorts differ in composition and prevalence.','No current delay updates used as predictors.','AP differences descriptive, no statistical significance or calibrated probability claims.']}
        (stage/'horizon_model_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
        (stage/'horizon_model_report.txt').write_text('PHASE 18B - EXPLORATORY HORIZON MODEL EVALUATION\n'+json.dumps(summary,indent=2)+'\n\nNATIVE TEST RESULTS\n'+native_tests.to_string(index=False)+'\n\nMATCHED COMPARISONS\n'+delta.to_string(index=False),encoding='utf-8')
        stage.rename(out)
    print('\nNATIVE TEST RESULTS\n',native_tests[['horizon_minutes','feature_group','algorithm','connections','average_precision','roc_auc','f1']].to_string(index=False),sep='')
    print('\nMATCHED UPSTREAM AP DIFFERENCES\n',delta[delta.feature_group.eq('C_upstream_schedule')][['earlier_horizon','algorithm','test_connections','delta_ap_earlier_minus_15']].to_string(index=False),sep='')
    print('\nOUTPUT:',out,'\nPHASE 18B COMPLETED - ORIGINAL MODELS UNCHANGED',flush=True)

if __name__=='__main__':
    if '--self-test' in sys.argv: selftest()
    else: main()
