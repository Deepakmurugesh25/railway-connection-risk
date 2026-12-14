"""Phase 19: exploratory network feature ablation on the audited 15-minute cohort.
Run in project root; never overwrite original outputs or choose models on test results.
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
from sklearn.metrics import average_precision_score, roc_auc_score, precision_recall_curve, precision_score, recall_score, f1_score, confusion_matrix, brier_score_loss
from xgboost import XGBClassifier
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

KEY=['eva','arrival_event_id','departure_event_id']
NUM=['scheduled_transfer_minutes','arrival_hour','departure_hour','day_of_week','is_weekend','is_peak_hour','hour_sin','hour_cos']
CAT=['eva','arrival_train_type','departure_train_type','platform_group']
DEG=['in_degree','out_degree','in_degree_centrality','out_degree_centrality']
CENT=['betweenness_centrality','pagerank']
FREQ=['incoming_service_frequency','outgoing_service_frequency','historical_station_events']
NET=DEG+CENT+FREQ
UP=['upstream_available','upstream_sequence_gap','upstream_scheduled_travel_minutes']
FULL=NUM+NET+UP
SPLITS=['train','validation','test']; TARGET='missed_connection'
ALG=['Logistic_Regression','Random_Forest','XGBoost']; SEED=42; JOBS=min(4,os.cpu_count() or 1)
NO_ID=[c for c in CAT if c!='eva']
# Predefined configurations, no test-guided feature selection.
CONFIG={
 'baseline':(NUM,CAT),'station_network':(NUM+NET,CAT),'upstream':(NUM+UP,CAT),'full':(FULL,CAT),
 'no_degree':([c for c in FULL if c not in DEG],CAT),
 'no_centrality':([c for c in FULL if c not in CENT],CAT),
 'no_frequency':([c for c in FULL if c not in FREQ],CAT),
 'no_upstream_available':([c for c in FULL if c!=UP[0]],CAT),
 'no_upstream_sequence':([c for c in FULL if c!=UP[1]],CAT),
 'no_upstream_travel':([c for c in FULL if c!=UP[2]],CAT),
 'baseline_no_station_id':(NUM,NO_ID),'station_network_no_station_id':(NUM+NET,NO_ID),'full_no_station_id':(FULL,NO_ID)
}
# Signed AP change: comparison minus reference. Negative for a removed feature means performance fell.
PAIRS=[('station_network','baseline'),('upstream','baseline'),('full','baseline'),('full','upstream'),('full','station_network'),
       *[(k,'full') for k in CONFIG if k.startswith('no_')],
       ('station_network_no_station_id','baseline_no_station_id'),('full_no_station_id','baseline_no_station_id'),
       ('baseline_no_station_id','baseline'),('station_network_no_station_id','station_network'),('full_no_station_id','full')]
PARAMS={'Logistic_Regression':{'C':1.0},'Random_Forest':{'n_estimators':150,'max_depth':8,'min_samples_leaf':10},'XGBoost':{'n_estimators':150,'max_depth':3,'learning_rate':.05}}

def check(ok,msg):
    if not bool(ok): raise ValueError(msg)
    print('PASS:',msg,flush=True)

def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def prepare(d,n,c):
    x=d[n+c].copy()
    for k in n: x[k]=pd.to_numeric(x[k],errors='raise').astype(float).replace([np.inf,-np.inf],np.nan)
    for k in c: x[k]=x[k].astype(object).where(x[k].notna(),np.nan)
    return x

def build(alg,n,c):
    steps=[('impute',SimpleImputer(strategy='median',keep_empty_features=True))]
    if alg==ALG[0]: steps.append(('scale',StandardScaler()))
    cat=Pipeline([('impute',SimpleImputer(strategy='constant',fill_value='Unknown')),('encode',OneHotEncoder(handle_unknown='ignore',sparse_output=False))])
    pre=ColumnTransformer([('num',Pipeline(steps),n),('cat',cat,c)],remainder='drop')
    p=PARAMS[alg]
    if alg==ALG[0]: model=LogisticRegression(**p,max_iter=3000,random_state=SEED)
    elif alg==ALG[1]: model=RandomForestClassifier(**p,random_state=SEED,n_jobs=JOBS)
    else: model=XGBClassifier(**p,objective='binary:logistic',eval_metric='logloss',tree_method='hist',subsample=.8,colsample_bytree=.8,random_state=SEED,n_jobs=JOBS)
    return Pipeline([('preprocess',pre),('model',model)])

def threshold(y,s):
    p,r,t=precision_recall_curve(y,s)
    f=np.divide(2*p[:-1]*r[:-1],p[:-1]+r[:-1],out=np.zeros(len(t)),where=(p[:-1]+r[:-1])>0)
    return float(t[np.argmax(f)]) if len(t) else .5

def metrics(y,s,t):
    if not np.isfinite(s).all() or not ((s>=0)&(s<=1)).all(): raise ValueError('Invalid risk score')
    pred=(s>=t).astype(int); tn,fp,fn,tp=confusion_matrix(y,pred,labels=[0,1]).ravel()
    return dict(connections=len(y),positive_proxy_labels=int(y.sum()),positive_rate=float(y.mean()),average_precision=average_precision_score(y,s),roc_auc=roc_auc_score(y,s),f1=f1_score(y,pred,zero_division=0),precision=precision_score(y,pred,zero_division=0),recall=recall_score(y,pred,zero_division=0),brier=brier_score_loss(y,s),tn=int(tn),fp=int(fp),fn=int(fn),tp=int(tp),threshold=t)

def fit_one(q,name,alg):
    n,c=CONFIG[name]; m=build(alg,n,c); tr=q['train']; v=q['validation']; te=q['test']
    m.fit(prepare(tr,n,c),tr[TARGET].astype(int)); vs=m.predict_proba(prepare(v,n,c))[:,1]; t=threshold(v[TARGET].astype(int),vs)
    ts=m.predict_proba(prepare(te,n,c))[:,1]; rows=[]; preds=[]
    for split,d,s in [('validation',v,vs),('test',te,ts)]:
        rows.append(dict(configuration=name,algorithm=alg,split=split,features=len(n)+len(c),**metrics(d[TARGET].astype(int),s,t)))
        pred=d[KEY+['station_name','prediction_time',TARGET]].copy(); pred['configuration']=name; pred['algorithm']=alg; pred['split']=split; pred['risk_score']=s; pred['threshold']=t; pred['predicted_label']=(s>=t).astype(int); preds.append(pred)
    return rows,preds

def compare(m):
    indexed=m.set_index(['configuration','algorithm','split']); rows=[]
    for a,b in PAIRS:
        for alg in ALG:
            for split in ['validation','test']:
                x=indexed.loc[(a,alg,split)]; y=indexed.loc[(b,alg,split)]
                rows.append(dict(comparison=a,reference=b,algorithm=alg,split=split,connections=int(x.connections),ap_comparison=x.average_precision,ap_reference=y.average_precision,delta_ap=x.average_precision-y.average_precision,delta_roc_auc=x.roc_auc-y.roc_auc,delta_f1=x.f1-y.f1))
    return pd.DataFrame(rows)

def plot(d,out):
    out.mkdir(exist_ok=True)
    def draw(pairs,title,name):
        labels=[a+' vs '+b for a,b in pairs]; fig,ax=plt.subplots(figsize=(11,max(4,0.65*len(labels)+1.9)))
        cols=['#38658a','#26837a','#9b6540']
        for i,alg in enumerate(ALG):
            v=[float(d[(d.comparison==a)&(d.reference==b)&(d.algorithm==alg)&(d.split=='test')].delta_ap.iloc[0]) for a,b in pairs]
            y=np.arange(len(labels))+(i-1)*.20; ax.scatter(v,y,label=alg.replace('_',' '),s=48,color=cols[i],zorder=3)
        ax.axvline(0,color='black',lw=1); ax.set_yticks(np.arange(len(labels)),[x.replace('_',' ') for x in labels]); ax.invert_yaxis(); ax.set_xlabel('Average precision change (comparison minus reference)'); ax.set_title(title); ax.grid(axis='x',alpha=.25); ax.legend(loc='upper center',bbox_to_anchor=(.5,-.15),ncol=3,frameon=False); fig.text(.5,.015,'Exploratory January holdout; identical connection samples, no external validation.',ha='center',fontsize=9); fig.tight_layout(rect=(0,.06,1,1)); fig.savefig(out/name,dpi=300,bbox_inches='tight'); plt.close(fig)
    draw(PAIRS[:5]+PAIRS[-5:-3],'Incremental value of network features','19_01_network_incremental_ap.png')
    draw(PAIRS[5:11]+PAIRS[-3:],'Removing features from the models','19_02_feature_ablation_ap.png')

def selftest():
    rng=np.random.default_rng(SEED); size=90
    d=pd.DataFrame({k:rng.normal(size=size) for k in FULL}); d.loc[::5,UP[1]]=np.nan
    for k in CAT: d[k]=np.where(np.arange(size)%3==0,'A','B')
    d['arrival_event_id']=[str(i) for i in range(size)]; d['departure_event_id']='B'; d['station_name']='Example'; d['prediction_time']=pd.Timestamp('2025-01-08'); d[TARGET]=np.tile([0,1],45)
    q={s:d.iloc[i*30:(i+1)*30] for i,s in enumerate(SPLITS)}
    rows=[]
    for name in CONFIG:
        r,p=fit_one(q,name,ALG[0]); assert len(r)==2 and len(p[1])==30 and r[1]['tn']+r[1]['fp']+r[1]['fn']+r[1]['tp']==30; rows.extend(r)
    for alg in ALG[1:]:
        r,p=fit_one(q,'full_no_station_id',alg); assert len(p[1])==30
    # Exercise complete comparison and plotting logic using replicated synthetic metric rows.
    m=pd.DataFrame(rows); m=pd.concat([m.assign(algorithm=a) for a in ALG]); pairs=compare(m); assert len(pairs)==len(PAIRS)*6
    with tempfile.TemporaryDirectory() as tmp: plot(pairs,Path(tmp)); assert len(list(Path(tmp).glob('*.png')))==2
    print('SELF-TEST PASSED: all 13 feature configurations, three algorithms, comparisons and both figures')

def main():
    root=Path(__file__).resolve().parent; source=root/'PHASE_18A_HORIZON_AUDIT'; out=root/'PHASE_19_NETWORK_FEATURES'
    if out.exists(): raise SystemExit('Output already exists. Preserve or rename it before rerunning.')
    files=[source/'horizon_features.parquet',source/'feature_policy.json',source/'horizon_feature_coverage.csv']
    before={str(p.relative_to(root)):digest(p) for p in files}; policy=json.loads(files[1].read_text(encoding='utf-8'))
    check(policy['baseline_numeric']==NUM and policy['baseline_categorical']==CAT and policy['historical_station_network']==NET+['network_available'] and policy['recomputed_upstream_schedule']==UP and policy['target']==TARGET,'Feature whitelist matches Phase 18A')
    for name,sha in policy['source_sha256'].items():
        p=root/'PROCESSED_DATASETS'/name; actual=digest(p); check(actual==sha,'Original source hash matches Phase 18A: '+name); before[str(p.relative_to(root))]=actual
    d=pd.read_parquet(files[0]); d=d[d.horizon_minutes.eq(15)].copy(); d['prediction_time']=pd.to_datetime(d.prediction_time)
    check(len(d)==47153 and not d.duplicated(KEY).any() and d[KEY].notna().all().all(),'Original 15-minute cohort reproduced')
    check(d[TARGET].isin([0,1]).all() and d.split.isin(SPLITS).all(),'Valid target and split labels')
    check(d.prediction_time.eq(pd.to_datetime(d.arrival_planned_time)-pd.Timedelta(minutes=15)).all(),'Prediction cutoff reproduced')
    for col in ['arrival_plan_snapshot','departure_plan_snapshot','upstream_snapshot']:
        ts=pd.to_datetime(d[col]); check(((ts<=d.prediction_time)|(ts.isna() if col=='upstream_snapshot' else False)).all(),col+' passes recorded cutoff')
    q={s:d[d.split.eq(s)].sort_values(KEY).reset_index(drop=True) for s in SPLITS}
    check([len(q[s]) for s in SPLITS]==[27663,9022,10468] and [int(q[s][TARGET].sum()) for s in SPLITS]==[3096,1103,1064],'Original sample and positive counts reproduced')
    check(q['train'].prediction_time.max()<q['validation'].prediction_time.min() and q['validation'].prediction_time.max()<q['test'].prediction_time.min(),'Chronological separation')
    check(d.groupby('eva')[NET].nunique(dropna=False).max().max()==1,'Station features are static within station identity')
    check(d.network_available.nunique(dropna=False)==1,'Constant network_available excluded from all configurations')
    check(q['train'].prediction_time.min()>=pd.Timestamp('2025-01-08'),'Prediction period follows historical network reference window (Phase 10: Jan 1–7)')
    rows=[]; preds=[]; i=0
    for name in CONFIG:
        for alg in ALG:
            i+=1; print(f'FIT {i}/39: {name} | {alg}',flush=True); r,p=fit_one(q,name,alg); rows.extend(r); preds.extend(p)
    m=pd.DataFrame(rows); predictions=pd.concat(preds,ignore_index=True); pairs=compare(m)
    check(i==39 and len(m)==78 and len(pairs)==len(PAIRS)*6,'All predefined model fits and comparisons complete')
    check(not predictions.duplicated(KEY+['configuration','algorithm','split']).any() and len(predictions)==39*(9022+10468),'Complete unique validation and test predictions')
    check(before=={name:digest(root/name) for name in before},'All input file hashes unchanged')
    with tempfile.TemporaryDirectory(prefix='phase19_',dir=root) as tmp:
        t=Path(tmp); m.to_csv(t/'network_ablation_metrics.csv',index=False); pairs.to_csv(t/'network_ablation_comparisons.csv',index=False); predictions.to_parquet(t/'network_ablation_predictions.parquet',index=False)
        diag=[]
        for s in SPLITS:
            for k in NET+UP:
                a=q[s]; diag.append(dict(split=s,feature=k,missing=int(a[k].isna().sum()),distinct=int(a[k].nunique()),max_distinct_within_station=int(a.groupby('eva')[k].nunique(dropna=False).max())))
        pd.DataFrame(diag).to_csv(t/'network_feature_diagnostics.csv',index=False)
        plot(pairs,t/'FIGURES')
        summary=dict(model_fits=39,configurations=13,metric_rows=len(m),comparison_rows=len(pairs),source_sha256=before,configurations_detail={k:{'numeric':n,'categorical':c} for k,(n,c) in CONFIG.items()},parameters=PARAMS,threshold_selection='validation maximum F1 only',scope='Exploratory re-use of January test dates. Static station features encode identity in three stations; cannot isolate a causal feature effect or claim unseen-station generalization. Upstream schedule fields from Phase 18A; original upstream graph fields omitted because they were not reconstructed there. No model selection or tuning on test. No intervention or passenger outcome claims. Constant network_available excluded.')
        (t/'network_ablation_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
        report='PHASE 19 NETWORK FEATURE ABLATION\n'+summary['scope']+'\n\nTEST COMPARISONS\n'+pairs[pairs.split.eq('test')][['comparison','reference','algorithm','delta_ap','delta_roc_auc']].to_string(index=False)+'\n'
        (t/'network_ablation_report.txt').write_text(report,encoding='utf-8')
        out.mkdir();
        for p in t.iterdir(): p.rename(out/p.name)
    print(report,flush=True); print('OUTPUT:',out,flush=True); print('PHASE 19 COMPLETED - ORIGINAL FILES UNCHANGED',flush=True)

if __name__=='__main__':
    if '--self-test' in sys.argv: selftest()
    else: main()
