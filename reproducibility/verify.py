"""Offline checks for the thesis release. No network, no training or dispatch."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / 'PHASE_25_IRIS_PILOT_20261217'
SECOND = PILOT / 'exploratory'
REPLAY = ROOT / 'LIVE_PILOT_POLICY_REPLAY_20261218'
HIST = '24B_historical_disruption_replay.py'
POL = 'PHASE_20_INTERVENTION_OPTIMISATION/validation_selected_policies.csv'
MODEL = 'C_upstream_schedule__Random_Forest'
BINARY = ROOT / 'MODELS' / (MODEL + '.joblib')
PIN = '007a960730145f82f6fadb25cd87ed6c8b79948f70656f5a3376ec538a36e228'
FEB = 'PHASE_21C_TEMPORAL_VALIDATION/'
GEO = 'PHASE_22B_GEOGRAPHICAL_VALIDATION/'
KEY = ['eva', 'arrival_event_id', 'departure_event_id']


def require(condition, label):
    if not condition:
        raise ValueError(label)


def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def records(p):
    with p.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def read(p):
    return json.loads(p.read_bytes())


def run(p, *args):
    result = subprocess.run([sys.executable, '-B', '-X', 'utf8', p.name, *args],
                            cwd=p.parent, capture_output=True, encoding='utf8')
    if result.returncode:
        raise RuntimeError(f'{p.name} failed\n{result.stdout[-1600:]}\n{result.stderr[-1600:]}')
    return result.stdout


def basic():
    require(not sys.flags.optimize, 'Run without Python optimisation')
    sources = records(ROOT / 'reproducibility/source_map.csv')
    for item in sources:
        rel = item['repository_path']
        require(digest(ROOT / rel) == item['repository_sha256'], rel)
        if item['method'] != 'portable_or_redacted':
            require(item['source_sha256'] == item['repository_sha256'], rel)
    scripts = sorted(p for p in ROOT.rglob('*.py') if not set(p.parts) & {'.git', '.venv', 'venv'})
    for p in scripts:
        compile(p.read_bytes(), str(p), 'exec')
    data = records(ROOT / 'data/metadata/datasets.csv')
    included = [d for d in data if d['repository_location']]
    for item in included:
        p = ROOT / item['repository_location']
        require(p.stat().st_size == int(item['bytes']) and digest(p) == item['sha256'], p)
    print(f'PASS | {len(sources)} project source records, {len(scripts)} Python files compiled, {len(included)} data hashes')
    print(run(ROOT / 'verify_evidence.py').strip())
    protocol = read(PILOT / 'protocol.json')
    registry = ROOT / 'RESULTS/ml_model_registry.json'
    require(digest(registry) == protocol['hashes']['model_registry'], 'Model registry')
    spec = read(registry)['models'][MODEL]
    cols = list(spec['numeric_features']) + list(spec['categorical_features'])
    require(cols == protocol['features'] and len(set(cols)) == 15, 'Predictors')
    require(protocol['threshold'] == spec['threshold'] == 0.18959134120963123, 'Operating threshold')
    require(digest(BINARY) == PIN == protocol['hashes']['frozen_model'], 'Frozen model')
    scorer = ROOT / 'continuation/Phase 25 - Live Operational Validation/04_PYTHON/05_score_frozen_candidates.py'
    require(digest(scorer) == protocol['hashes']['frozen_model_scorer'], 'Frozen scorer')
    for folder, filename in [(PILOT, 'predictions_lock.json'), (SECOND, 'new_lock.json')]:
        for rel, h in read(folder / filename)['sha256'].items():
            require(digest(folder / rel) == h, rel)
    primary = json.loads(run(PILOT / 'independent_check.py'))
    require(primary['ok'] and primary['stage'] == 'final', 'Primary reconstruction')
    require((primary['locked_plans'], primary['change_snapshots']) == (26, 53), 'Pilot snapshots')
    require([primary['outcomes'][k] for k in ('locked','eligible','tp','fp','tn','fn')] ==
            [84,82,0,27,52,3], 'Primary results')
    field = json.loads(run(ROOT / 'PHASE_26_FIELD_READINESS/audit_field.py'))
    report = field['cluster_audit']
    require(field['original_kit']['passenger_template_data_rows'] == 0 and
            report['outcome_rows'] == report['assignments'] == 0 and report['benefit_pp'] is None, 'Field evidence')
    print('PASS | 15 predictors, threshold and model digest. XML reconstruction 26 plans, 53 updates, 82/84 eligible, 0 TP and 27 FP.')
    print('PASS | Zero passenger records and no effect estimate.')
    return cols, spec['threshold']


def replays():
    import pandas as pd
    require("PASS:" in run(ROOT / 'continuation/Phase25_Continuation/self_test.py'), 'Mocked OpenBoards tests')
    run(PILOT / 'test_evaluation.py')
    with tempfile.TemporaryDirectory(prefix='railstudy_') as t:
        temp = Path(t)
        def transfer(rel):
            (temp / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, temp / rel)
        def compare(rel):
            pd.testing.assert_frame_equal(pd.read_csv(temp / rel), pd.read_csv(ROOT / rel),
                                          check_exact=False, rtol=1e-11, atol=1e-12)
        for rel in (HIST, POL, FEB + 'february_predictions.parquet',
                    'PHASE_21B_FEBRUARY_PREPROCESSING/PROCESSED_DATASETS/passenger_connections.parquet'):
            transfer(rel)
        run(temp / HIST, '--self-test')
        run(temp / HIST)
        for fname in ('historical_policy_metrics.csv','historical_station_metrics.csv'):
            compare('PHASE_24B_HISTORICAL_REPLAY/' + fname)
        sub = temp / PILOT.name / SECOND.name
        def omit(folder, names):
            return {'result.json','followup.csv'} if Path(folder) == SECOND else set()
        shutil.copytree(PILOT, temp / PILOT.name, ignore=omit)
        run(sub / 'assess.py')
        old, new = read(SECOND / 'result.json'), read(sub / 'result.json')
        for k in ('overall','paired_rf','paired_feed','by_station','event_overlap_with_original'):
            require(old[k] == new[k], k)
        compare((SECOND / 'followup.csv').relative_to(ROOT))
        require([new['overall'][k] for k in ('locked','eligible','tp','fp','tn','fn')] ==
                [31,28,1,10,17,0], 'Exploratory results')
        # Use the archived timestamped results and paths for the digest-pinned replay.
        for f in ('result.json','followup.csv'):
            shutil.copyfile(SECOND / f, sub / f)
        transfer(REPLAY.name + '/replay.py')
        run(temp / REPLAY.name / 'replay.py')
        for f in ('policy_results.csv','short_transfers.csv','station_results.csv'):
            compare(REPLAY.name + '/' + f)
    print('PASS | Six boundary tests, exploratory XML reconstruction 28/31 eligible, 1 TP and 10 FP. Five shared events. No pooling.')
    print('PASS | Recomputed historical and two live-sample policy tables. These are simulations.')


def score(columns, threshold):
    import pandas as pd
    import numpy as np
    import joblib
    from sklearn.metrics import average_precision_score, roc_auc_score, confusion_matrix
    # Only use a trusted original model. A digest alone does not make an unknown pickle safe.
    require(digest(BINARY) == PIN, 'Model identity')
    model = joblib.load(BINARY)
    require(list(model.feature_names_in_) == columns and list(model.classes_) == [0,1], 'Model schema')
    def probabilities(d):
        with joblib.parallel_backend('sequential', n_jobs=1):
            return model.predict_proba(d[columns])[:,1]
    splits = []
    for split in ('train','validation','test'):
        d = pd.read_parquet(ROOT / f'PROCESSED_DATASETS/final_ml_{split}.parquet')
        require(d.split.eq(split).all() and not d.duplicated(KEY).any(), split)
        require(((d.arrival_planned_time - d.prediction_time) == pd.Timedelta(minutes=15)).all(), 'Horizon')
        if splits:
            require(splits[-1].prediction_time.max() < d.prediction_time.min(), 'Chronology')
        splits.append(d)
    require(not pd.concat(splits).duplicated(KEY).any(), 'Overlap across January partitions')
    print('PASS | January train / validation / test', [len(d) for d in splits], 'time ordered, distinct pair keys and 15-minute cutoff')
    ref = records(ROOT / 'evidence/PHASE_23/primary_model_comparison.csv')
    for row, (features, pred) in zip(ref, [
        ('PROCESSED_DATASETS/final_ml_test.parquet','RESULTS/ml_test_predictions.parquet'),
        (FEB+'february_features.parquet', FEB+'february_predictions.parquet'),
        (GEO+'additional_station_features.parquet', GEO+'PREDICTIONS/'+MODEL+'.parquet')
    ], strict=True):
        x, y = pd.read_parquet(ROOT / features), pd.read_parquet(ROOT / pred)
        if 'model_name' in y:
            y = y.loc[y.model_name == MODEL]
        y = y.rename(columns={'actual_proxy_label':'missed_connection','classification_threshold':'threshold'})
        require(len(x) == len(y) == int(row['connections']) and y.threshold.eq(threshold).all(), 'Cohort')
        require(not x.duplicated(KEY).any() and not y.duplicated(KEY).any(), 'Historical key duplication')
        lookup = y.set_index(KEY).loc[x.set_index(KEY).index]
        truth = x.missed_connection.to_numpy(dtype=int)
        require(np.array_equal(lookup.missed_connection, truth), 'Timing labels')
        pred = probabilities(x)
        delta = np.max(np.abs(pred - lookup.risk_score.to_numpy()))
        require(delta < 1e-12 and np.array_equal(pred >= threshold, lookup.predicted_label), 'Prediction mismatch')
        # Floating point reduction order can resolve near ties differently.
        # The cited rank metrics refer to the committed, full-precision probabilities.
        ap, auc = average_precision_score(truth,lookup.risk_score), roc_auc_score(truth,lookup.risk_score)
        new_ap, new_auc = average_precision_score(truth,pred), roc_auc_score(truth,pred)
        print(f"Rank check | archived {ap:.12f}/{auc:.12f}, fresh {new_ap:.12f}/{new_auc:.12f}, delta score {delta:.3g}")
        require((round(new_ap,4),round(new_auc,4)) == (round(ap,4),round(auc,4)), 'Fresh scores change reported 4-place metrics')
        require(abs(ap - float(row['average_precision'])) < 1e-10 and
                abs(auc - float(row['roc_auc'])) < 1e-10, 'Rank metrics')
        cm = confusion_matrix(truth,pred >= threshold,labels=[0,1]).ravel()
        require(list(cm) == [int(row[k]) for k in ('true_negatives','false_positives','false_negatives','true_positives')], 'Confusion counts')
        print(f"PASS | {row['evaluation']} n={len(x)} AP={ap:.8f} AUC={auc:.8f} max score delta={delta:.2g}")
    for base, prefix in ((PILOT,''),(SECOND,'new_')):
        x,y = [pd.read_csv(base / (prefix + f + '.csv'), dtype={'eva':'string'}) for f in ('inputs','predictions')]
        require(len(y) == len(x) and not x.duplicated(KEY).any() and not y.duplicated(KEY).any(), 'Shadow key mismatch')
        y = y.set_index(KEY).loc[x.set_index(KEY).index]
        pred = probabilities(x)
        delta = np.max(np.abs(pred-y.risk_score.to_numpy()))
        require(delta < 1e-12 and np.array_equal(pred >= threshold,y.predicted_positive), 'Shadow scores')
        print(f'PASS | {len(x)} shadow scores from locked features. Max score delta={delta:.2g}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--replay', action='store_true', help='Reconstruct later outcomes and simulate historical and pilot rules in a temporary directory')
    parser.add_argument('--trusted-model', action='store_true', help='Load only your trusted frozen joblib model and re-score features without fitting')
    opts = parser.parse_args()
    cols, cut = basic()
    if opts.trusted_model:
        score(cols, cut)
    if opts.replay:
        replays()

