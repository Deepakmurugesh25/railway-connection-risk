"""Phase 22B: frozen January models on February stations absent from supervised training.
Uses the already verified Phase 21C feature and metric functions. No retraining.
"""
from pathlib import Path
import hashlib, importlib.util, json, tempfile, sys
import numpy as np
import pandas as pd
import joblib

ROOT=Path(__file__).resolve().parent
P=ROOT/'PROCESSED_DATASETS'; R=ROOT/'RESULTS'
A=ROOT/'PHASE_22A_STATION_CONNECTIONS'
F=ROOT/'PHASE_21B_FEBRUARY_PREPROCESSING'/'PROCESSED_DATASETS'
T=ROOT/'PHASE_21C_TEMPORAL_VALIDATION'
OUT=ROOT/'PHASE_22B_GEOGRAPHICAL_VALIDATION'
KEY=['eva','arrival_event_id','departure_event_id']
TARGET='missed_connection'
EXPECTED={'08000049':(14205,1361),'08000050':(29630,2788),'08002549':(19634,2409),'08003200':(5306,468),'08006552':(722,164),'08098549':(492710,18030)}
HAMBURG={'08002549','08098549'}
HELPER_SHA='b556e791f3be61dbab274773b1dcf61069e633186d9065abbe51af7ad8587094'

def check(ok,msg):
    if not bool(ok): raise RuntimeError(msg)
    print('PASS:',msg,flush=True)

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()

def load(p): return json.loads(p.read_text(encoding='utf-8-sig'))

def helper():
    p=ROOT/'21C_temporal_validation.py'
    check(sha(p)==HELPER_SHA,'Phase 21C helper matches audited script')
    spec=importlib.util.spec_from_file_location('phase21c',p)
    m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m

def main():
    if OUT.exists(): raise RuntimeError('Output exists; preserve or rename it before rerunning: '+str(OUT))
    h=helper()
    reg=load(R/'ml_model_registry.json'); config=load(R/'final_ml_feature_configuration.json')
    a=load(A/'station_preprocessing_summary.json'); t=load(T/'temporal_validation_summary.json')
    models=reg['models']; primary=reg['best_validation_model']
    check(len(models)==12 and primary==t['primary_model'] and reg['target']==TARGET and reg['prediction_horizon_minutes']==15 and reg['test_data_loaded'] is False,'Original 12 models and validation-selected primary model')
    for tag,s in [('22A',a),('21C',t)]:
        check(all(sha(ROOT/k)==v for k,v in s['source_hashes'].items()),'Phase '+tag+' source hashes reproduced')
    paths=[A/'eligible_station_connections.parquet',A/'station_preprocessing_summary.json',F/'regional_planned_events.parquet',P/'final_ml_dataset.parquet',P/'final_ml_train.parquet',P/'station_network_features.parquet',R/'railway_network_edges.csv',R/'ml_model_registry.json',R/'final_ml_feature_configuration.json',T/'temporal_validation_summary.json',T/'temporal_model_metrics.csv',ROOT/'21C_temporal_validation.py']+[ROOT/s['model_file'] for s in models.values()]
    before={str(p.relative_to(ROOT)):sha(p) for p in paths}
    cols=KEY+['station_name','arrival_trip_id','departure_trip_id','arrival_planned_time','departure_planned_time','arrival_plan_snapshot','departure_plan_snapshot','prediction_time','label_available_time','scheduled_transfer_minutes','arrival_planned_platform','departure_planned_platform','arrival_train_type','departure_train_type',TARGET,'outcome_quality']
    d=pd.read_parquet(A/'eligible_station_connections.parquet',columns=cols)
    for c in KEY+['arrival_trip_id','departure_trip_id']: d[c]=d[c].astype('string')
    for c in ['arrival_planned_time','departure_planned_time','arrival_plan_snapshot','departure_plan_snapshot','prediction_time','label_available_time']: d[c]=pd.to_datetime(d[c])
    check(len(d)==a['final_connections']==562207 and int(d[TARGET].sum())==a['positive_proxy_labels']==25220,'Phase 22A counts reproduced')
    check(d[KEY+['arrival_trip_id','departure_trip_id','label_available_time']].notna().all().all() and not d.duplicated(KEY).any() and d[TARGET].isin([0,1]).all() and d.outcome_quality.eq('eligible_outcome_proxy').all(),'Unique complete binary proxy outcomes')
    d[TARGET]=d[TARGET].astype(int)
    check(d.prediction_time.eq(d.arrival_planned_time-pd.Timedelta(minutes=15)).all() and d.prediction_time.ge('2025-02-01').all() and d.prediction_time.lt('2025-03-01').all() and d.arrival_plan_snapshot.le(d.prediction_time).all() and d.departure_plan_snapshot.le(d.prediction_time).all(),'February boundaries and 15-minute cutoff verified')
    check(d.scheduled_transfer_minutes.between(5,60).all(),'Original transfer interval')
    counts=d.groupby('eva')[TARGET].agg(['size','sum']); check({str(k):(int(v['size']),int(v['sum'])) for k,v in counts.iterrows()}==EXPECTED,'All six EVA counts and labels reproduced')
    jan=pd.read_parquet(P/'final_ml_dataset.parquet',columns=KEY+['arrival_trip_id','departure_trip_id']).astype('string')
    check(set(d.eva).isdisjoint(set(jan.eva)),'No selected station ID in January supervised cohort')
    trips=set(jan.arrival_trip_id.dropna())|set(jan.departure_trip_id.dropna())
    check(not d.arrival_trip_id.isin(trips).any() and not d.departure_trip_id.isin(trips).any() and not pd.MultiIndex.from_frame(d[KEY]).isin(pd.MultiIndex.from_frame(jan[KEY])).any(),'No identical January connection keys or overlapping trip IDs')
    del jan,trips
    required=set().union(*(set(s['numeric_features']+s['categorical_features']) for s in models.values()))
    check(required<=set(config['final_features']) and not required.intersection({TARGET,'prediction_time','label_available_time','split'}),'Frozen feature allowlist; target excluded')
    network=pd.read_parquet(P/'station_network_features.parquet'); network['eva']=network.eva.astype('string')
    check(set(d.eva)<=set(network.eva),'All additional station identifiers represented in frozen graph')
    stage=Path(tempfile.mkdtemp(prefix='PHASE_22B_WORK_',dir=ROOT))
    try:
        (stage/'PREDICTIONS').mkdir()
        # Chunk reconstruction to keep memory bounded; each query uses the full planned context.
        features=[]
        keep=list(dict.fromkeys(KEY+['station_name','prediction_time',TARGET]+sorted(required)))
        for eva,g in d.groupby('eva',sort=True):
            for i in range(0,len(g),100000):
                b=g.iloc[i:i+100000].copy()
                print('RECONSTRUCTING:',eva,i,'/',len(g),flush=True)
                x=h.build_features(b,network.copy(),F,R)
                check(len(x)==len(b) and required<=set(x.columns) and not x.duplicated(KEY).any(),'Feature reconstruction preserves connection rows')
                features.append(x[keep].copy()); del x,b
        del d
        d=pd.concat(features,ignore_index=True); del features
        check(len(d)==562207 and not d.duplicated(KEY).any() and int(d[TARGET].sum())==25220,'Complete reconstructed feature sample')
        d.to_parquet(stage/'additional_station_features.parquet',index=False)
        miss=[]
        for eva,g in d.groupby('eva'):
            for c in sorted(required): miss.append(dict(eva=eva,feature=c,missing_fraction=float(g[c].isna().mean())))
        pd.DataFrame(miss).to_csv(stage/'station_feature_missingness.csv',index=False)
        cat=sorted(set().union(*(set(s['categorical_features']) for s in models.values())))
        train=pd.read_parquet(P/'final_ml_train.parquet',columns=cat)
        unknown=[]
        for eva,g in d.groupby('eva'):
            for c in cat:
                observed=set(train[c].astype('string').dropna()); v=g[c].astype('string'); unknown.append(dict(eva=eva,feature=c,unknown_fraction=float((v.notna()&~v.isin(observed)).mean())))
        pd.DataFrame(unknown).to_csv(stage/'station_unseen_categories.csv',index=False)
        y=d[TARGET].to_numpy(dtype=int); eva=d.eva.to_numpy(); groups=d.groupby('eva').indices
        records=[]; stations=[]; sensitivity=[]; macros=[]
        for name,s in models.items():
            print('SCORING:',name,flush=True)
            n=s['numeric_features']; c=s['categorical_features']; threshold=float(s['threshold']); model=joblib.load(ROOT/s['model_file'])
            check(np.array_equal(model.classes_,[0,1]) and 0<=threshold<=1,'Frozen classes and threshold: '+name)
            score=np.concatenate([model.predict_proba(h.prepare_features(d.iloc[i:i+100000],n,c))[:,1] for i in range(0,len(d),100000)])
            check(np.isfinite(score).all() and ((score>=0)&(score<=1)).all(),'Finite risk scores: '+name)
            ident=dict(model_name=name,experiment=s['experiment'],algorithm=s['algorithm'])
            records.append(dict(**ident,**h.metrics(y,score,threshold)))
            local=[]
            for k,idx in groups.items():
                m=h.metrics(y[idx],score[idx],threshold); local.append(m)
                stations.append(dict(**ident,eva=k,station_name=a['station_ids'][k],**m))
            macros.append(dict(**ident,station_ids=len(local),macro_average_precision=float(np.nanmean([m['average_precision'] for m in local])),macro_roc_auc=float(np.nanmean([m['roc_auc'] for m in local]))))
            mask=~np.isin(eva,list(HAMBURG)); sensitivity.append(dict(**ident,subset='exclude_both_Hamburg_EVA',**h.metrics(y[mask],score[mask],threshold)))
            q=d[KEY+['station_name','prediction_time',TARGET]].copy(); q['risk_score']=score; q['threshold']=threshold; q['predicted_label']=(score>=threshold).astype(int)
            q.to_parquet(stage/'PREDICTIONS'/f'{name}.parquet',index=False); del q,model
        result=pd.DataFrame(records); st=pd.DataFrame(stations); ma=pd.DataFrame(macros); se=pd.DataFrame(sensitivity)
        check(len(result)==12 and len(st)==72 and len(ma)==12 and len(se)==12,'All 12 models and six station identifiers evaluated')
        for row in result.itertuples():
            s=st[st.model_name.eq(row.model_name)]
            for c in ['connections','positive_cases','true_negatives','false_positives','false_negatives','true_positives']:
                check(int(s[c].sum())==int(getattr(row,c)),f'Station totals reconcile: {row.model_name} {c}')
        result.to_csv(stage/'geographical_model_metrics.csv',index=False); st.to_csv(stage/'geographical_station_metrics.csv',index=False); ma.to_csv(stage/'geographical_macro_metrics.csv',index=False); se.to_csv(stage/'geographical_without_hamburg.csv',index=False)
        ref=pd.read_csv(T/'temporal_model_metrics.csv'); ref=ref[ref.period.eq('February')][['model_name','average_precision','roc_auc','positive_rate']]
        cmp=result[['model_name','average_precision','roc_auc','positive_rate']].merge(ref,on='model_name',suffixes=('_additional','_original_pilots'),validate='one_to_one'); cmp.to_csv(stage/'february_geographical_comparison.csv',index=False)
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        p=st[st.model_name.eq(primary)].copy(); labels=[f'{r.station_name} ({r.eva})' for r in p.itertuples()]
        fig,ax=plt.subplots(figsize=(11,6)); ax.barh(labels,p.average_precision,label='Average precision'); ax.scatter(p.positive_rate,labels,color='black',marker='D',label='Positive-label rate'); ax.set_xlim(0,1); ax.set_xlabel('Score'); ax.set_title('Frozen primary model: February performance by additional station ID'); ax.legend(); fig.tight_layout(); fig.savefig(stage/'22_01_station_performance.png',dpi=300); plt.close(fig)
        fig,ax=plt.subplots(figsize=(12,7)); plot=result[['model_name','average_precision']].merge(ma[['model_name','macro_average_precision']],on='model_name').merge(se[['model_name','average_precision']],on='model_name',suffixes=('_pooled','_without_hamburg')).set_index('model_name'); plot.plot.barh(ax=ax); ax.set_xlabel('Average precision'); ax.set_title('Geographical evaluation: pooled, equal-ID macro and Hamburg-excluded AP'); fig.tight_layout(); fig.savefig(stage/'22_02_geographical_comparison.png',dpi=300); plt.close(fig)
        check(all(sha(ROOT/k)==v for k,v in before.items()),'All original source files and model pipelines unchanged')
        info=dict(primary_model=primary,final_connections=len(d),positive_proxy_labels=int(y.sum()),station_ids=a['station_ids'],models_evaluated=12,predictions=len(d)*12,model_retraining_performed=False,test_threshold_optimisation_performed=False,source_hashes=before,limitations=['Additional EVA IDs absent from supervised January sample but present in historical graph.','Two Hamburg IDs retained separately; not six distinct physical stations.','Hamburg dominance and different label prevalence affect pooled metrics; macro and exclusion checks are descriptive.','Unseen categories are handled by frozen pipelines; no refitting.','Historical timing-based proxies, not observed passenger trips.','One later month and selected stations only; no nationwide or real-world intervention claim.'])
        (stage/'geographical_summary.json').write_text(json.dumps(info,indent=2,ensure_ascii=False),encoding='utf-8')
        (stage/'geographical_report.txt').write_text(json.dumps({k:v for k,v in info.items() if k!='source_hashes'},indent=2,ensure_ascii=False)+'\n\n'+result.to_string(index=False)+'\n\n'+st.to_string(index=False),encoding='utf-8')
        stage.rename(OUT)
        print('\nPRIMARY MODEL:',primary,flush=True); print(result[result.model_name.eq(primary)].to_string(index=False),flush=True); print(st[st.model_name.eq(primary)].to_string(index=False),flush=True)
        print('PREDICTIONS:',len(d)*12,flush=True); print('OUTPUT:',OUT,flush=True); print('PHASE 22B COMPLETED - ORIGINAL MODELS UNCHANGED',flush=True)
    except Exception:
        print('PARTIAL OUTPUTS:',stage,flush=True); raise

if __name__=='__main__':
    if '--self-test' in sys.argv:
        h=helper(); h.self_test(); assert sum(n for n,p in EXPECTED.values())==562207; assert sum(p for n,p in EXPECTED.values())==25220; print('PHASE 22B HELPER TESTS PASSED')
    else: main()
