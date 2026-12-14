"""Phase 21C: February temporal holdout, frozen January models and network.
The feature calculations below reproduce sections 8–14 of audited Phase 11.
No training, threshold adjustment or edits to earlier phases.
"""
from pathlib import Path
import hashlib, json, tempfile, sys
import pandas as pd
import numpy as np
import joblib
from sklearn.metrics import (average_precision_score, roc_auc_score, confusion_matrix,
                             precision_score, recall_score, f1_score, brier_score_loss)
ROOT = Path(__file__).resolve().parent
P = ROOT / 'PROCESSED_DATASETS'
R = ROOT / 'RESULTS'
B = ROOT / 'PHASE_21B_FEBRUARY_PREPROCESSING'
F = B / 'PROCESSED_DATASETS'
OUT = ROOT / 'PHASE_21C_TEMPORAL_VALIDATION'
KEY = ['eva','arrival_event_id','departure_event_id']

def check(ok, msg):
    if not bool(ok): raise RuntimeError(msg)
    print('PASS:', msg, flush=True)

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''): h.update(chunk)
    return h.hexdigest()

def load_json(path): return json.loads(path.read_text(encoding='utf-8-sig'))

def build_features(df, network, folder, results):
    # Original schedule/network feature calculations, with February planned records
    # and January-only network nodes and edges supplied by the caller.
    # 8. Generate scheduled transfer features

    df["scheduled_transfer_buffer"] = (
        df["scheduled_transfer_minutes"] - 5
    )

    df["arrival_hour"] = (
        df["arrival_planned_time"].dt.hour
    )

    df["departure_hour"] = (
        df["departure_planned_time"].dt.hour
    )

    df["day_of_week"] = (
        df["arrival_planned_time"].dt.dayofweek
    )

    df["is_weekend"] = (
        df["day_of_week"] >= 5
    ).astype(int)

    df["is_peak_hour"] = (
        df["arrival_hour"].between(7, 9)
        | df["arrival_hour"].between(16, 18)
    ).astype(int)

    df["hour_sin"] = np.sin(
        2 * np.pi * df["arrival_hour"] / 24
    )

    df["hour_cos"] = np.cos(
        2 * np.pi * df["arrival_hour"] / 24
    )


    # 9. Generate planned platform features

    arrival_platform = (
        df["arrival_planned_platform"]
        .astype("string")
        .str.strip()
    )

    departure_platform = (
        df["departure_planned_platform"]
        .astype("string")
        .str.strip()
    )

    known = (
        arrival_platform.notna()
        & departure_platform.notna()
        & arrival_platform.ne("").fillna(False)
        & departure_platform.ne("").fillna(False)
    )

    df["platform_group"] = "Unknown"

    df.loc[
        known
        & arrival_platform.eq(
            departure_platform
        ).fillna(False),
        "platform_group"
    ] = "Same"

    df.loc[
        known
        & arrival_platform.ne(
            departure_platform
        ).fillna(False),
        "platform_group"
    ] = "Different"

    for col in [
        "arrival_train_type",
        "departure_train_type"
    ]:
        df[col] = (
            df[col]
            .astype("string")
            .fillna("Unknown")
        )


    # 10. Integrate historical station network features

    network["eva"] = network["eva"].astype("string")

    network_columns = [
        "in_degree",
        "out_degree",
        "in_degree_centrality",
        "out_degree_centrality",
        "betweenness_centrality",
        "pagerank",
        "incoming_service_frequency",
        "outgoing_service_frequency",
        "historical_station_events"
    ]

    before = len(df)

    df = df.merge(
        network[["eva"] + network_columns],
        on="eva",
        how="left",
        validate="many_to_one"
    )

    assert len(df) == before

    df["network_available"] = (
        df["pagerank"].notna()
    ).astype(int)

    print("\nNETWORK FEATURE COVERAGE")

    print(
        df["network_available"]
        .value_counts()
        .to_string()
    )


    # 11. Load scheduled journey context

    planned = pd.read_parquet(
        folder / "regional_planned_events.parquet",
        columns=[
            "id",
            "eva",
            "snapshot_timestamp",
            "arrival_planned_time",
            "departure_planned_time"
        ]
    )

    parts = planned["id"].astype("string").str.extract(
        r"^(.*)-([0-9]+)$"
    )

    planned["trip_id"] = parts[0]

    planned["stop_sequence"] = pd.to_numeric(
        parts[1],
        errors="coerce"
    )

    planned["stop_eva"] = (
        planned["eva"].astype("string")
    )

    planned["plan_snapshot"] = pd.to_datetime(
        planned["snapshot_timestamp"]
    )

    planned["stop_start"] = pd.to_datetime(
        planned["arrival_planned_time"]
    ).combine_first(
        pd.to_datetime(
            planned["departure_planned_time"]
        )
    )

    planned["stop_end"] = pd.to_datetime(
        planned["departure_planned_time"]
    ).combine_first(
        pd.to_datetime(
            planned["arrival_planned_time"]
        )
    )

    planned = planned.dropna(
        subset=[
            "trip_id",
            "stop_sequence",
            "stop_eva",
            "plan_snapshot",
            "stop_start",
            "stop_end"
        ]
    )

    planned = planned[
        planned["stop_end"] >= planned["stop_start"]
    ]

    planned = planned[
        [
            "trip_id",
            "stop_sequence",
            "stop_eva",
            "plan_snapshot",
            "stop_start",
            "stop_end"
        ]
    ]


    # 12. Derive upstream and downstream route context

    def add_route_context(data, role):

        event_col = f"{role}_event_id"
        trip_col = f"{role}_trip_id"
        time_col = f"{role}_planned_time"

        keys = [
            event_col,
            trip_col,
            "eva",
            "prediction_time",
            time_col
        ]

        query = data[keys].drop_duplicates().copy()

        query = query.reset_index(drop=True)

        query["query_id"] = query.index

        query["current_sequence"] = pd.to_numeric(
            query[event_col].str.extract(
                r"-([0-9]+)$",
                expand=False
            ),
            errors="coerce"
        )

        joined = query.merge(
            planned,
            left_on=trip_col,
            right_on="trip_id",
            how="inner"
        )

        # Do not use scheduled stops whose
        # snapshots were captured after prediction.

        joined = joined[
            (
                joined["plan_snapshot"]
                <= joined["prediction_time"]
            )
            & (joined["eva"] != joined["stop_eva"])
        ].copy()

        if role == "arrival":

            prefix = "upstream"

            joined = joined[
                (
                    joined["stop_sequence"]
                    < joined["current_sequence"]
                )
                & (
                    joined["stop_end"]
                    <= joined[time_col]
                )
            ].copy()

            joined["context_travel_minutes"] = (
                joined[time_col]
                - joined["stop_end"]
            ).dt.total_seconds() / 60

        else:

            prefix = "downstream"

            joined = joined[
                (
                    joined["stop_sequence"]
                    > joined["current_sequence"]
                )
                & (
                    joined["stop_start"]
                    >= joined[time_col]
                )
            ].copy()

            joined["context_travel_minutes"] = (
                joined["stop_start"]
                - joined[time_col]
            ).dt.total_seconds() / 60

        joined["sequence_gap"] = (
            joined["stop_sequence"]
            - joined["current_sequence"]
        ).abs()

        # Find the nearest eligible observed stop.

        nearest_gap = joined.groupby(
            "query_id"
        )["sequence_gap"].transform("min")

        joined = joined[
            joined["sequence_gap"] == nearest_gap
        ].copy()

        # Exclude ambiguous station assignments.

        station_count = joined.groupby(
            "query_id"
        )["stop_eva"].transform("nunique")

        joined = joined[station_count == 1]

        nearest = (
            joined.sort_values("plan_snapshot")
            .drop_duplicates("query_id", keep="last")
        )

        context = query.merge(
            nearest[
                [
                    "query_id",
                    "stop_eva",
                    "sequence_gap",
                    "context_travel_minutes"
                ]
            ],
            on="query_id",
            how="left",
            validate="one_to_one"
        )

        context = context[
            keys + [
                "stop_eva",
                "sequence_gap",
                "context_travel_minutes"
            ]
        ].rename(
            columns={
                "stop_eva": f"{prefix}_eva",
                "sequence_gap":
                    f"{prefix}_sequence_gap",
                "context_travel_minutes":
                    f"{prefix}_scheduled_travel_minutes"
            }
        )

        data = data.merge(
            context,
            on=keys,
            how="left",
            validate="many_to_one"
        )

        data[f"{prefix}_available"] = (
            data[f"{prefix}_eva"].notna()
        ).astype(int)

        return data


    df = add_route_context(df, "arrival")




    # 13. Integrate upstream and downstream
    # historical network characteristics

    for prefix in ["upstream"]:

        node_features = network[
            [
                "eva",
                "betweenness_centrality",
                "pagerank"
            ]
        ].rename(
            columns={
                "eva": f"{prefix}_eva",

                "betweenness_centrality":
                    f"{prefix}_betweenness",

                "pagerank":
                    f"{prefix}_pagerank"
            }
        )

        df = df.merge(
            node_features,
            on=f"{prefix}_eva",
            how="left",
            validate="many_to_one"
        )


    # 14. Integrate historical edge frequencies

    edges = pd.read_csv(
        results / "railway_network_edges.csv",
        dtype={
            "source_eva": "string",
            "target_eva": "string"
        }
    )

    upstream_edges = edges[
        [
            "source_eva",
            "target_eva",
            "service_frequency"
        ]
    ].rename(
        columns={
            "source_eva": "upstream_eva",
            "target_eva": "eva",
            "service_frequency":
                "upstream_edge_frequency"
        }
    )

    df = df.merge(
        upstream_edges,
        on=["upstream_eva", "eva"],
        how="left",
        validate="many_to_one"
    )

    return df

def prepare_features(data, numeric, categorical):
    X = data[numeric + categorical].copy()
    for col in numeric:
        X[col] = pd.to_numeric(X[col], errors='raise').astype(float)
    for col in categorical:
        values = X[col].astype('string')
        X[col] = values.astype(object).where(values.notna(), np.nan)
    return X

def metrics(y, s, threshold):
    y=np.asarray(y,dtype=int); s=np.asarray(s,dtype=float)
    p=(s>=threshold).astype(int)
    tn,fp,fn,tp=confusion_matrix(y,p,labels=[0,1]).ravel()
    both=len(np.unique(y))==2
    return dict(connections=len(y),positive_cases=int(y.sum()),positive_rate=float(y.mean()),
        threshold=float(threshold),average_precision=float(average_precision_score(y,s)) if both else np.nan,
        roc_auc=float(roc_auc_score(y,s)) if both else np.nan,
        precision=float(precision_score(y,p,zero_division=0)),recall=float(recall_score(y,p,zero_division=0)),
        f1=float(f1_score(y,p,zero_division=0)),accuracy=float((y==p).mean()),
        brier_score=float(brier_score_loss(y,s)),true_negatives=int(tn),false_positives=int(fp),false_negatives=int(fn),true_positives=int(tp))

def main():
    if OUT.exists(): raise RuntimeError('Output exists; preserve it before rerunning: '+str(OUT))
    reg=load_json(R/'ml_model_registry.json'); config=load_json(R/'final_ml_feature_configuration.json')
    models=reg['models']; primary=reg['best_validation_model']; target=reg['target']
    check(len(models)==12 and primary in models and reg['test_data_loaded'] is False and target=='missed_connection' and reg['prediction_horizon_minutes']==15,'Original registry: 12 January models, frozen 15-minute cutoff')
    summary=load_json(B/'february_preprocessing_summary.json')
    check(all(sha(ROOT/k)==v for k,v in summary['source_hashes'].items()),'Phase 21B source hashes reproduced')
    paths=[P/'station_network_features.parquet',R/'railway_network_edges.csv',R/'ml_model_registry.json',R/'final_ml_feature_configuration.json',R/'ml_test_predictions.parquet',P/'final_ml_test.parquet',P/'final_ml_dataset.parquet',F/'passenger_connections.parquet',F/'regional_planned_events.parquet',B/'february_preprocessing_summary.json']+[ROOT/s['model_file'] for s in models.values()]
    before={str(p.relative_to(ROOT)):sha(p) for p in paths}
    # Verify the original frozen pipelines before any February scoring.
    jan=pd.read_parquet(P/'final_ml_test.parquet'); saved=pd.read_parquet(R/'ml_test_predictions.parquet')
    for x in [jan,saved]: x[KEY]=x[KEY].astype('string')
    check(len(jan)==10468 and len(saved)==12*len(jan) and not jan.duplicated(KEY).any() and not saved.duplicated(KEY+['model_name']).any(),'January replay inputs complete')
    # February selection follows Phase 11 test eligibility with a distinct time window.
    d=pd.read_parquet(F/'passenger_connections.parquet')
    check(len(d)==summary['processed_rows']['passenger_connections.parquet']==284985,'February candidate count matches Phase 21B')
    for c in KEY+['arrival_trip_id','departure_trip_id']: d[c]=d[c].astype('string')
    times=['arrival_planned_time','departure_planned_time','arrival_plan_snapshot','departure_plan_snapshot','arrival_update_snapshot','departure_update_snapshot','final_reported_arrival','final_reported_departure']
    for c in times: d[c]=pd.to_datetime(d[c])
    check(not d.duplicated(KEY).any(),'Unique February connection keys')
    d['prediction_time']=d.arrival_planned_time-pd.Timedelta(minutes=15)
    available=d.arrival_plan_snapshot.le(d.prediction_time)&d.departure_plan_snapshot.le(d.prediction_time)
    within=d.prediction_time.ge('2025-02-01')&d.prediction_time.lt('2025-03-01')
    labelled=d[target].isin([0,1]) & d.outcome_quality.eq('eligible_outcome_proxy')
    preliminary=available&within&labelled
    check(int(preliminary.sum())==summary['preliminary_eligible_and_available'],'Preliminary sample reproduces Phase 21B')
    d=d.loc[preliminary].dropna(subset=KEY+['arrival_trip_id','departure_trip_id']).copy()
    d['label_available_time']=d[times[4:]].max(axis=1,skipna=False)
    d=d.loc[d.label_available_time.notna()].copy()
    # Exclude identical connection keys or journey IDs shared with the January ML cohort.
    jan_all=pd.read_parquet(P/'final_ml_dataset.parquet',columns=KEY+['arrival_trip_id','departure_trip_id'])
    jan_all=jan_all.astype('string')
    trips=set(jan_all.arrival_trip_id.dropna())|set(jan_all.departure_trip_id.dropna())
    overlap=d.arrival_trip_id.isin(trips)|d.departure_trip_id.isin(trips)
    removed_overlap=int(overlap.sum()); d=d.loc[~overlap].copy()
    check(not pd.MultiIndex.from_frame(d[KEY]).isin(pd.MultiIndex.from_frame(jan_all[KEY])).any(),'No identical January/February ML connection keys')
    check(len(d)>0 and d[target].nunique()==2,'February evaluation contains both outcome classes')
    d[target]=d[target].astype(int)
    d['split']='february_test'
    network=pd.read_parquet(P/'station_network_features.parquet')
    d=build_features(d,network,F,R).sort_values('prediction_time').reset_index(drop=True)
    check(not d.duplicated(KEY).any() and d.arrival_plan_snapshot.le(d.prediction_time).all() and d.departure_plan_snapshot.le(d.prediction_time).all(),'Final cutoff and unique-key checks')
    allowed=set(config['final_features'])
    required=set().union(*(set(s['numeric_features']+s['categorical_features']) for s in models.values()))
    check(required<=allowed and required<=set(d.columns) and not required.intersection({target,'prediction_time','split','label_available_time'}),'All frozen model features reconstructed; labels excluded from inputs')
    check(set(d.eva.unique())<=set(jan.eva.unique()),'February evaluation uses original pilot station IDs')
    stage=Path(tempfile.mkdtemp(prefix='PHASE_21C_WORK_',dir=ROOT))
    try:
        records=[]; stations=[]; replay=[]; predictions=[]
        y=d[target].to_numpy(dtype=int)
        for name,spec in models.items():
            print('SCORING:',name,flush=True)
            n=spec['numeric_features']; c=spec['categorical_features']; threshold=float(spec['threshold'])
            model=joblib.load(ROOT/spec['model_file'])
            check(np.array_equal(model.classes_,[0,1]) and 0<=threshold<=1,'Frozen classes and threshold: '+name)
            jscore=model.predict_proba(prepare_features(jan,n,c))[:,1]
            j=jan[KEY+[target]].copy(); j['replayed_score']=jscore
            j=j.merge(saved.loc[saved.model_name.eq(name),KEY+['risk_score','actual_proxy_label','predicted_label','classification_threshold']],on=KEY,validate='one_to_one')
            check(len(j)==len(jan) and j[target].eq(j.actual_proxy_label).all() and np.allclose(j.classification_threshold,threshold,rtol=0,atol=1e-12),'January replay keys, labels and thresholds: '+name)
            maxdiff=float(abs(j.replayed_score-j.risk_score).max()); diff=int(((j.replayed_score>=threshold).astype(int)!=j.predicted_label).sum())
            check(maxdiff<=1e-6 and ((j.replayed_score>=threshold).astype(int).eq(j.predicted_label)|((j.risk_score-threshold).abs()<=1e-6)).all(),'January replay scores reproduced within tolerance: '+name)
            replay.append(dict(model_name=name,max_score_difference=maxdiff,label_differences=diff))
            scores=model.predict_proba(prepare_features(d,n,c))[:,1]
            check(np.isfinite(scores).all() and ((scores>=0)&(scores<=1)).all(),'Finite February risk scores: '+name)
            for period,yy,ss in [('January',j[target],j.risk_score),('February',y,scores)]:
                records.append(dict(model_name=name,experiment=spec['experiment'],algorithm=spec['algorithm'],period=period,**metrics(yy,ss,threshold)))
            for station,g in d.groupby('station_name',dropna=False):
                idx=g.index.to_numpy(); stations.append(dict(model_name=name,station_name=station,**metrics(y[idx],scores[idx],threshold)))
            q=d[KEY+['station_name','prediction_time',target]].copy(); q['model_name']=name; q['risk_score']=scores; q['threshold']=threshold; q['predicted_label']=(scores>=threshold).astype(int); predictions.append(q)
        result=pd.DataFrame(records); result.to_csv(stage/'temporal_model_metrics.csv',index=False)
        pd.DataFrame(stations).to_csv(stage/'february_station_metrics.csv',index=False)
        pd.DataFrame(replay).to_csv(stage/'january_replay_checks.csv',index=False)
        pd.concat(predictions,ignore_index=True).to_parquet(stage/'february_predictions.parquet',index=False)
        d[list(dict.fromkeys(KEY+['station_name','prediction_time',target]+sorted(required)))].to_parquet(stage/'february_features.parquet',index=False)
        pd.DataFrame({'feature':sorted(required),'missing_fraction':[d[c].isna().mean() for c in sorted(required)]}).to_csv(stage/'february_feature_missingness.csv',index=False)
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        fig,ax=plt.subplots(figsize=(11,6)); pivot=result.pivot(index='model_name',columns='period',values='average_precision').reindex(list(models)); pivot[['January','February']].plot.bar(ax=ax)
        ax.set_ylabel('Average precision'); ax.set_xlabel('Frozen January model'); ax.set_title('Temporal holdout: January versus February 2025'); ax.legend(); fig.tight_layout(); fig.savefig(stage/'21_temporal_average_precision.png',dpi=300); plt.close(fig)
        check(all(sha(ROOT/k)==v for k,v in before.items()),'All original source files and model pipelines unchanged')
        info=dict(primary_model=primary, february_candidates=len(available), preliminary_eligible=int(preliminary.sum()),removed_overlapping_journeys=removed_overlap,final_connections=len(d),positive_proxy_labels=int(y.sum()),models_evaluated=len(models),model_retraining_performed=False,test_threshold_optimisation_performed=False,source_hashes=before,limitations=['Historical proxy outcomes, not observed passenger trips','Retrospective February temporal holdout at original pilot stations; no unseen-station generalisation','January graph frozen; upstream features reconstructed from February schedule snapshots before cutoff','Month-specific prevalence and sample selection affect AP; February must not be used to select a replacement primary model'])
        (stage/'temporal_validation_summary.json').write_text(json.dumps(info,indent=2),encoding='utf-8')
        (stage/'temporal_validation_report.txt').write_text(json.dumps({k:v for k,v in info.items() if k!='source_hashes'},indent=2)+'\n\n'+result.to_string(index=False),encoding='utf-8')
        stage.rename(OUT)
        print('\nPRIMARY MODEL:',primary,flush=True); print(result.loc[result.model_name.eq(primary)].to_string(index=False),flush=True)
        print('FEBRUARY CONNECTIONS:',len(d),'POSITIVE LABELS:',int(y.sum()),flush=True)
        print('OUTPUT:',OUT,flush=True); print('PHASE 21C COMPLETED - ORIGINAL MODELS UNCHANGED',flush=True)
    except Exception:
        print('PARTIAL OUTPUTS:',stage,flush=True); raise

def self_test():
    x=prepare_features(pd.DataFrame({'a':[1,2],'b':['x',None]}),['a'],['b'])
    assert x.a.dtype==float and pd.isna(x.b.iloc[1])
    m=metrics([0,1,1],[.1,.7,.3],.5)
    assert m['true_negatives']==1 and m['true_positives']==1 and m['false_negatives']==1 and m['average_precision']==1
    print('SYNTHETIC HELPER TESTS PASSED')

if __name__=='__main__':
    if '--self-test' in sys.argv: self_test()
    else: main()
