"""Read-only frozen-model audit and reviewed live feature scoring (no training)."""
import argparse, hashlib, json, math
from datetime import datetime, timezone
from pathlib import Path
import joblib, numpy as np, pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score, f1_score
NAME='C_upstream_schedule__Random_Forest'
FILE=NAME+'.joblib'
FEATURES='scheduled_transfer_minutes arrival_hour departure_hour day_of_week is_weekend is_peak_hour hour_sin hour_cos upstream_available upstream_sequence_gap upstream_scheduled_travel_minutes eva arrival_train_type departure_train_type platform_group'.split()
KEY=['eva','arrival_event_id','departure_event_id']

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def require(ok,msg):
    if not ok: raise ValueError(msg)
def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def prepare(x,n,c):
    x=x[n+c].copy(); x[n]=x[n].apply(pd.to_numeric,errors='raise').astype(float)
    x[c]=x[c].apply(lambda v:v.astype('string').astype(object).where(v.notna(),np.nan))
    return x

def audit(root,copy):
    reg=read(root/'RESULTS/ml_model_registry.json'); require(reg['best_validation_model']==NAME,'Unexpected primary model')
    s=reg['models'][NAME]; n=s['numeric_features']; c=s['categorical_features']; t=s['threshold']
    require(n+c==FEATURES,'Feature order mismatch'); require(abs(t-0.18959134120963123)<1e-12,'Threshold mismatch')
    original=root/'MODELS'/FILE; require(sha(original)==sha(copy),'Model copy hash mismatch')
    require(sha(copy)=='007a960730145f82f6fadb25cd87ed6c8b79948f70656f5a3376ec538a36e228','Unexpected model bytes')
    m=joblib.load(copy); require(list(m.feature_names_in_)==FEATURES and list(m.classes_)==[0,1],'Model schema mismatch')
    x=pd.read_parquet(root/'PROCESSED_DATASETS/final_ml_test.parquet'); b=pd.read_parquet(root/'RESULTS/ml_test_predictions.parquet'); b=b[b.model_name==NAME]
    a=x[KEY+[reg['target']]].copy(); a['score']=m.predict_proba(prepare(x,n,c))[:,1]
    z=a.merge(b,on=KEY,validate='one_to_one'); require(len(z)==len(a)==len(b)==10468,'Test cohort mismatch')
    y=z[reg['target']].astype(int); q=z.score
    checks={'actual_labels':np.array_equal(y,z.actual_proxy_label),'threshold':np.allclose(z.classification_threshold,t,rtol=0,atol=1e-12),'scores':np.allclose(q,z.risk_score,rtol=0,atol=1e-10),'predicted_labels':np.array_equal((q>=t).astype(int),z.predicted_label)}
    require(all(checks.values()),'Stored predictions do not match')
    return m,n,c,t,{'matched':len(z),'sha256':sha(copy),'checks':{k:bool(v) for k,v in checks.items()},'average_precision':average_precision_score(y,q),'roc_auc':roc_auc_score(y,q),'f1':f1_score(y,q>=t),'features':FEATURES}

def score(m,n,c,t,x):
    # Input is a separately reviewed normalized opportunity table, not a raw API response.
    require(len(x)>0,'No records'); require(not x.duplicated(KEY).any(),'Duplicate connection key')
    require(x[KEY].notna().all().all(),'Missing connection key')
    require(x.mapping_reviewed.eq('yes').all(),'Mapping must be reviewed against source and original code')
    for col in ['captured_utc','arrival_planned_utc','departure_planned_utc']:
        require(x[col].astype(str).str.contains(r'(?:Z|[+-]\d\d:\d\d)$',regex=True).all(),'Explicit timestamp offset required')
    a=pd.to_datetime(x.arrival_planned_utc,utc=True); d=pd.to_datetime(x.departure_planned_utc,utc=True); cap=pd.to_datetime(x.captured_utc,utc=True)
    require((cap<=a-pd.Timedelta(minutes=15)).all(),'Prediction cutoff missed')
    require((x.arrival_trip_id.notna() & x.departure_trip_id.notna() & x.arrival_trip_id.ne(x.departure_trip_id)).all(),'Distinct journeys required')
    minutes=(d-a).dt.total_seconds()/60; require(minutes.between(5,60).all(),'Outside original transfer bounds')
    require(np.allclose(minutes,x.scheduled_transfer_minutes,rtol=0,atol=1e-8),'Transfer mismatch')
    require(x.upstream_available.isin([0,1]).all(),'Invalid upstream availability')
    u=x.upstream_available.eq(1); require(x.loc[u,['upstream_sequence_gap','upstream_scheduled_travel_minutes']].notna().all().all(),'Missing upstream values')
    require(x.loc[~u,['upstream_sequence_gap','upstream_scheduled_travel_minutes']].isna().all().all(),'Unavailable upstream must be null')
    require((x.loc[u,'upstream_sequence_gap']>=1).all() and (x.loc[u,'upstream_scheduled_travel_minutes']>=0).all(),'Invalid upstream values')
    require(x[[v for v in FEATURES if v not in ['upstream_sequence_gap','upstream_scheduled_travel_minutes']]].notna().all().all(),'Missing required predictors')
    require(x.arrival_train_type.isin(['RE','RB','S','ME','NWB','ENO','erx','WFB']).all() and x.departure_train_type.isin(['RE','RB','S','ME','NWB','ENO','erx','WFB']).all(),'Outside original regional service scope')
    require(x.platform_group.isin(['Same','Different','Unknown']).all(),'Invalid platform group')
    require(x.arrival_hour.between(0,23).all() and x.departure_hour.between(0,23).all() and x.day_of_week.between(0,6).all(),'Invalid calendar predictors')
    require(x.is_weekend.eq(x.day_of_week.ge(5).astype(int)).all() and x.is_peak_hour.eq((x.arrival_hour.between(7,9)|x.arrival_hour.between(16,18)).astype(int)).all(),'Calendar flag mismatch')
    require(np.allclose(x.hour_sin,np.sin(2*np.pi*x.arrival_hour/24),rtol=0,atol=1e-8) and np.allclose(x.hour_cos,np.cos(2*np.pi*x.arrival_hour/24),rtol=0,atol=1e-8),'Cyclic feature mismatch')
    q=m.predict_proba(prepare(x,n,c))[:,1]; result=x[KEY+['captured_utc','arrival_planned_utc','departure_planned_utc']].copy(); result['risk_score']=q; result['threshold']=t; result['alert']=(q>=t).astype(int); return result

def main():
    p=argparse.ArgumentParser(); p.add_argument('--root',type=Path,required=True); p.add_argument('--copy',type=Path,required=True); p.add_argument('--features',type=Path); args=p.parse_args()
    m,n,c,t,report=audit(args.root,args.copy)
    out=Path(__file__).parent/'runs'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ'); out.mkdir(parents=True,exist_ok=False)
    (out/'audit.json').write_text(json.dumps(report,indent=2)); print(json.dumps(report,indent=2))
    if args.features:
        x=pd.read_csv(args.features,dtype={k:str for k in KEY}); score(m,n,c,t,x).to_csv(out/'candidate_alerts.csv',index=False)
        print('Candidate alerts only; no observed outcomes or benefit estimates.')
    print('Evidence:',out)
if __name__=='__main__': main()
