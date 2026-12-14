"""Phase 15: verify and consolidate existing thesis outputs. No model fitting."""
from pathlib import Path
from importlib.metadata import version, PackageNotFoundError
import hashlib
import json
import platform
import shutil
import sys

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from sklearn.metrics import (accuracy_score, balanced_accuracy_score,
    precision_score, recall_score, f1_score, roc_auc_score,
    average_precision_score, brier_score_loss, confusion_matrix)

root = Path(__file__).resolve().parent
results = root / 'RESULTS'
processed = root / 'PROCESSED_DATASETS'
out = root / 'FINAL_RESEARCH_RESULTS'
checks = []


def require(condition, message):
    if not bool(condition):
        raise ValueError('VERIFICATION FAILED: ' + message)
    checks.append(message)
    print('PASS:', message, flush=True)


def same(a, b):
    return np.allclose(a, b, rtol=1e-8, atol=1e-8, equal_nan=True)


def read_json(name):
    return json.loads((results / name).read_text(encoding='utf-8'))


def read_csv(name):
    return pd.read_csv(results / name)


print('FINAL RESEARCH RESULTS AND CONSOLIDATION')
print('=' * 70)
registry = read_json('ml_model_registry.json')
evaluation = read_json('ml_test_evaluation_summary.json')
journey = read_json('journey_risk_assessment_summary.json')
primary = registry['best_validation_model']
target = registry['target']
models = registry['models']
keys = ['eva', 'arrival_event_id', 'departure_event_id']
require(len(models) == 12, '12 frozen model configurations in registry')
require(registry['test_data_loaded'] is False, 'Registry records no test loading during training')
require(primary == evaluation['primary_model'] == journey['primary_model'],
        'Same validation-selected primary model across phases')
for summary in (evaluation, journey):
    require(summary['model_retraining_performed'] is False and
            summary['test_threshold_optimisation_performed'] is False,
            'Saved summary records no retraining or test threshold tuning')

# 1. Check chronological partitions and selection funnel.
splits = {}
partition_rows = []
for split, count in [('train', 27663), ('validation', 9022), ('test', 10468)]:
    df = pd.read_parquet(processed / f'final_ml_{split}.parquet',
                         columns=keys + [target, 'split', 'prediction_time'])
    df['prediction_time'] = pd.to_datetime(df['prediction_time'])
    require(len(df) == count and df['split'].eq(split).all(), f'{split}: {count} rows and correct split labels')
    require(df[target].isin([0, 1]).all() and df[target].nunique() == 2,
            f'{split}: binary proxy labels, both classes present')
    require(df['prediction_time'].notna().all() and df[keys].notna().all().all()
            and not df.duplicated(keys).any(), f'{split}: complete unique connection keys')
    splits[split] = df
    partition_rows.append({'partition': split, 'connections': len(df),
        'positive_proxy_labels': int(df[target].sum()), 'positive_rate': df[target].mean(),
        'first_prediction': str(df['prediction_time'].min()),
        'last_prediction': str(df['prediction_time'].max())})

all_splits = pd.concat(splits.values(), ignore_index=True)
require(len(all_splits) == 47153 and not all_splits.duplicated(keys).any(),
        '47,153 ML connections without duplicated connection keys across splits')
require(splits['train']['prediction_time'].max() < splits['validation']['prediction_time'].min()
        < splits['validation']['prediction_time'].max() < splits['test']['prediction_time'].min(),
        'Chronological training, validation and test separation')
test = splits['test']
require(test['prediction_time'].dt.normalize().nunique() == 5,
        'Five test prediction dates')

train_events = pq.ParquetFile(processed / 'train_event_outcomes.parquet').metadata.num_rows
candidates = pd.read_parquet(processed / 'passenger_connections.parquet', columns=['outcome_quality'])
quality = candidates['outcome_quality'].value_counts(dropna=False).rename_axis('outcome_quality').reset_index(name='connections')
eligible = int(candidates['outcome_quality'].eq('eligible_outcome_proxy').sum())
require(0 < len(all_splits) <= eligible <= len(candidates), 'Connection selection funnel counts are consistent')
funnel = pd.DataFrame([
    ('Unique train event outcome records', train_events),
    ('Candidate connections', len(candidates)),
    ('Eligible timing-based proxy outcomes', eligible),
    ('ML-selected connections', len(all_splits)),
    ('Training connections', len(splits['train'])),
    ('Validation connections', len(splits['validation'])),
    ('Test connections', len(test))], columns=['stage', 'records'])

# 2. Recompute held-out metrics from existing predictions, not models.
leaderboard = read_csv('ml_test_results.csv')
require(len(leaderboard) == 12 and leaderboard['model_name'].is_unique
        and set(leaderboard['model_name']) == set(models), 'All 12 test leaderboard entries present')
leaderboard = leaderboard.set_index('model_name', drop=False)
predictions = pd.read_parquet(results / 'ml_test_predictions.parquet')
require(len(predictions) == 12 * len(test) and set(predictions['model_name']) == set(models),
        'Complete saved predictions for 12 models')

for name, spec in models.items():
    p = predictions.loc[predictions['model_name'].eq(name)].copy()
    require(len(p) == len(test) and not p.duplicated(keys).any(), f'{name}: unique complete predictions')
    p = test[keys + [target]].rename(columns={target: '_expected_target'}).merge(
        p[keys + ['actual_proxy_label', 'risk_score', 'predicted_label']],
        on=keys, how='left', validate='one_to_one')
    require(p['_expected_target'].eq(p['actual_proxy_label']).all(), f'{name}: proxy labels agree with test data')
    y = p['_expected_target'].astype(int).to_numpy()
    score = p['risk_score'].to_numpy(dtype=float)
    threshold = float(spec['threshold'])
    require(np.isfinite(score).all() and ((score >= 0) & (score <= 1)).all(), f'{name}: finite bounded scores')
    label = (score >= threshold).astype(int)
    require(np.array_equal(label, p['predicted_label'].to_numpy()), f'{name}: frozen classification threshold reproduced')
    tn, fp, fn, tp = confusion_matrix(y, label, labels=[0, 1]).ravel()
    metrics = dict(accuracy=accuracy_score(y, label), balanced_accuracy=balanced_accuracy_score(y, label),
        precision=precision_score(y, label, zero_division=0), recall=recall_score(y, label, zero_division=0),
        f1=f1_score(y, label, zero_division=0), roc_auc=roc_auc_score(y, score),
        average_precision=average_precision_score(y, score), brier_score=brier_score_loss(y, score),
        true_negatives=tn, false_positives=fp, false_negatives=fn, true_positives=tp, threshold=threshold)
    require(all(same(value, float(leaderboard.loc[name, metric])) for metric, value in metrics.items()),
            f'{name}: all stored test metrics and confusion counts reproduced')

p = leaderboard.loc[primary]
require(int(evaluation['test_connections']) == int(journey['test_connections']) == len(test)
        and int(evaluation['positive_test_connections']) == int(test[target].sum()), 'Test summary counts agree')
require(same(p['average_precision'], evaluation['primary_test_average_precision']), 'Primary test AP matches summary')

# 3. Consolidate paired exploratory network comparisons.
comparison = read_csv('ml_network_feature_comparison.csv')
paired = read_csv('ml_paired_network_bootstrap.csv')
pair_keys = ['enhanced_model', 'reference_model']
require(len(comparison) == len(paired) == 12 and not comparison.duplicated(pair_keys).any()
        and not paired.duplicated(pair_keys).any(), '12 unique paired comparisons and intervals')
network = comparison.merge(paired, on=pair_keys, how='inner', validate='one_to_one')
require(len(network) == 12 and network['day_blocks'].eq(5).all(), 'Paired comparisons use five day blocks')
require(network['valid_replicates'].gt(0).all() and network['lower_95_percentile'].le(network['upper_95_percentile']).all(),
        'Exploratory paired intervals are ordered and nonempty')
for row in network.itertuples(index=False):
    a, b = leaderboard.loc[row.enhanced_model], leaderboard.loc[row.reference_model]
    require(same(row.delta_average_precision, a['average_precision'] - b['average_precision']),
            f'{row.enhanced_model} vs {row.reference_model}: AP difference reproduced')
network['interval_contains_zero'] = (network['lower_95_percentile'] <= 0) & (network['upper_95_percentile'] >= 0)
network['interpretation'] = 'Exploratory only: five test-day blocks; no formal significance claim'

# 4. Check risk assessment and conditional recovery scenarios.
risk = pd.read_parquet(results / 'passenger_journey_risk_assessment.parquet')
require(len(risk) == len(test) and not risk.duplicated(keys).any(), 'Complete primary-model journey assessment')
primary_predictions = predictions.loc[predictions['model_name'].eq(primary), keys + ['risk_score', 'actual_proxy_label']]
merged = risk.merge(primary_predictions, on=keys, how='inner', suffixes=('', '_saved'), validate='one_to_one')
require(len(merged) == len(test) and same(merged['risk_score'], merged['risk_score_saved'])
        and merged['actual_proxy_label'].eq(merged['actual_proxy_label_saved']).all(), 'Journey risk uses unchanged primary-model predictions')
low, high = float(journey['low_risk_boundary']), float(journey['high_risk_boundary'])
require(0 <= low <= high <= 1 and same(high, models[primary]['threshold']), 'Risk boundaries match frozen classification threshold')
valpred = pd.read_parquet(results / 'ml_validation_predictions.parquet')
valpred = valpred.loc[valpred['model_name'].eq(primary)]
require(len(valpred) == len(splits['validation']) and same(low, valpred.loc[valpred['risk_score'] < high, 'risk_score'].median()),
        'Low risk boundary reproduced from validation scores only')
expected_risk = np.select([risk['risk_score'] < low, risk['risk_score'] < high], ['Low', 'Medium'], default='High')
require(np.array_equal(expected_risk, risk['risk_category'].to_numpy()), 'All risk categories reproduced')

risk_table = read_csv('journey_risk_categories.csv')
risk_test = risk_table.loc[risk_table['partition'].eq('test')].set_index('risk_category')
for category in ['Low', 'Medium', 'High']:
    group = risk.loc[risk['risk_category'].eq(category)]
    require(int(risk_test.loc[category, 'connections']) == len(group)
            and int(risk_test.loc[category, 'missed_connections']) == int(group['actual_proxy_label'].sum()),
            f'{category} risk counts reproduced')

coverage = read_csv('journey_alternative_coverage.csv').iloc[0]
gap = 'next_comparable_departure_gap_minutes'
known = risk[gap].notna()
missed = risk['actual_proxy_label'].eq(1)
require(int(known.sum()) == int(coverage['alternative_identified']) == int(journey['alternative_identified_connections']), 'Alternative-service coverage counts agree')
require(int(risk['route_identified'].sum()) == int(coverage['route_identified']), 'Route coverage counts agree')
require(int((known & missed).sum()) == int(coverage['missed_with_alternative']) and int(missed.sum()) == int(coverage['missed_proxy_connections']), 'Alternative coverage among missed proxies agrees')
require(same(risk.loc[known & missed, gap].median(), coverage['median_departure_gap_minutes']), 'Conditional departure-gap median reproduced')

scenario = read_csv('journey_delay_scenarios.csv').sort_values('arrival_delay_minutes')
impact = read_csv('journey_downstream_impact_summary.csv')
impacts = pd.read_parquet(results / 'journey_simulated_impacts.parquet')
minimum = float(journey['minimum_transfer_minutes'])
horizon = float(journey['alternative_search_horizon_minutes'])
require(minimum == 5 and horizon == 180, 'Five-minute transfer and 180-minute search assumptions preserved')
require(len(scenario) == 9 and scenario['simulated_missed_connections'].is_monotonic_increasing, 'Nine monotonic delay scenarios')
require(set(scenario['arrival_delay_minutes']) == set(journey['delay_scenarios']), 'Scenario delays match saved assumptions')
wait_col = 'additional_scheduled_wait_minutes'
for row in scenario.itertuples(index=False):
    delay = row.arrival_delay_minutes
    vulnerable = risk['transfer_minutes'] - delay < minimum
    count = int(vulnerable.sum())
    require(row.connections == len(risk) and row.simulated_missed_connections == count
            and same(row.simulated_missed_percentage, 100 * count / len(risk)), f'{delay:g}-minute scenario counts reproduced')
    if delay == 0:
        require(count == 0, 'Zero-delay scenario feasible by construction')
        continue
    detail = impacts.loc[impacts['simulated_arrival_delay'].eq(delay)]
    s = impact.loc[impact['simulated_arrival_delay'].eq(delay)]
    require(len(detail) == count and len(s) == 1 and not detail.duplicated(keys).any(), f'{delay:g}-minute downstream rows agree')
    require(len(detail[keys].merge(risk.loc[vulnerable, keys], on=keys, how='inner')) == count,
            f'{delay:g}-minute downstream rows match vulnerable connections')
    waits = detail[wait_col].dropna()
    require(waits.between(0, horizon, inclusive='right').all(), f'{delay:g}-minute known gaps within search horizon')
    require(int(s.iloc[0]['alternatives_identified']) == len(waits)
            and same(s.iloc[0]['median_extra_wait_minutes'], waits.median())
            and same(s.iloc[0]['mean_extra_wait_minutes'], waits.mean()), f'{delay:g}-minute downstream summary reproduced')

five = scenario.loc[scenario['arrival_delay_minutes'].eq(5)].iloc[0]
five_impact = impact.loc[impact['simulated_arrival_delay'].eq(5)].iloc[0]

# 5. Inventory figures and record reproducibility information.
figure_paths = sorted((root / 'FIGURES').rglob('*.png'))
require(sum(f.name.startswith('13_') for f in figure_paths) == 9, 'Nine Phase 13 PNG figures found')
require(sum(f.name.startswith('14_') for f in figure_paths) == 7, 'Seven Phase 14 PNG figures found')
figure_inventory = pd.DataFrame([{'figure': f.name, 'relative_path': f.relative_to(root).as_posix(),
                                  'bytes': f.stat().st_size} for f in figure_paths])
require(all(f.stat().st_size > 0 for f in figure_paths), 'All inventoried PNG files are nonempty')
if len(figure_paths) != 27:
    print(f'NOTE: {len(figure_paths)} PNG files found; earlier reports totalled 27. Review inventory.')

packages = {}
for package in ['numpy', 'pandas', 'pyarrow', 'duckdb', 'scikit-learn', 'xgboost', 'networkx', 'matplotlib', 'joblib']:
    try:
        packages[package] = version(package)
    except PackageNotFoundError:
        packages[package] = None


def sha256(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


scripts = sorted(root.glob('*.py'))
# The Phase 15 terminal report is being written during execution; omit it.
reports = sorted(f for f in root.glob('*_report.txt') if f.name != 'final_research_report.txt')
source_paths = scripts + reports + sorted(results.glob('*.csv')) + sorted(results.glob('*.json'))
source_paths += sorted((root / 'DATASETS').rglob('*.parquet')) + sorted(processed.rglob('*.parquet'))
source_paths += sorted(results.glob('*.parquet'))
for name, spec in models.items():
    model_path = root / spec['model_file']
    require(model_path.is_file(), f'{name}: saved model file present')
    source_paths.append(model_path)
source_paths = sorted(set(source_paths))
manifest = []
for f in source_paths:
    if f.is_file():
        # Large datasets are inventoried by size, not hashed in this script.
        manifest.append({'relative_path': f.relative_to(root).as_posix(), 'bytes': f.stat().st_size,
                         'sha256': sha256(f) if f.suffix.lower() in {'.py', '.txt', '.csv', '.json'} else None})

# 6. Research question mapping (themes; confirm formal wording against proposal).
no_skill = float(test[target].mean())
c_rows = network[(network['enhanced_experiment'] == 'C_upstream_schedule') & (network['reference_experiment'] == 'A_baseline')]
d_rows = network[(network['enhanced_experiment'] == 'D_network_aware') & (network['reference_experiment'] == 'A_baseline')]
require(len(c_rows) == len(d_rows) == 3, 'Three algorithm comparisons for upstream and full network features')
questions = pd.DataFrame([
    {'question': 'RQ1: Small delays and connection vulnerability',
     'finding': f'Five-minute arrival-delay scenario: {int(five.simulated_missed_connections):,}/{len(test):,} infeasible candidate connections ({five.simulated_missed_percentage:.2f}%).',
     'evidence': 'journey_delay_scenarios.csv; journey_transfer_buffer_risk.csv',
     'scope': 'Controlled simulation with five-minute transfer assumption and on-time departures.'},
    {'question': 'RQ2: Network-aware versus baseline features',
     'finding': f'Upstream AP gains in {int(c_rows.delta_average_precision.gt(0).sum())}/3 algorithms; full network AP gains in {int(d_rows.delta_average_precision.gt(0).sum())}/3 algorithms. Primary test AP={p.average_precision:.6f}; ROC-AUC={p.roc_auc:.6f}.',
     'evidence': 'ml_test_results.csv; paired_network_comparisons.csv',
     'scope': 'Chronological holdout; exploratory intervals, not a significance claim.'},
    {'question': 'RQ3: Downstream journey consequences and alternatives',
     'finding': f'Five-minute scenario: {int(five_impact.alternatives_identified):,}/{int(five.simulated_missed_connections):,} disrupted connections have comparable scheduled alternatives; conditional median departure gap={five_impact.median_extra_wait_minutes:.2f} minutes.',
     'evidence': 'journey_downstream_impact_summary.csv; journey_alternative_coverage.csv',
     'scope': 'Scheduled departure gap, not measured passenger waiting or destination arrival delay.'}])

limitations = list(dict.fromkeys(evaluation['research_limitations'] + journey['limitations'] + [
    'ML-eligible connections are a selected subset; report the selection funnel and class imbalance.',
    'Hannover dominates the test sample; no unseen-station generalisation claim.',
    'No passenger demand, itinerary observations, or observed final journey outcomes.',
    'The historical next-departure gap does not prove that the alternative was reachable or operated.',
    'Scenario recovery assumes a comparable scheduled train after simulated arrival plus transfer time.',
    'No full journey cascade, rerouting policy or train-holding intervention was evaluated.',
    'Earlier exploratory analysis included dates later assigned to test; not external validation.',
    'Source-time availability and upstream feature provenance require documentation for real-time claims.',
    'Figure existence checks do not replace manual review of figure contents.',
    'Formal research question wording must be reconciled with the approved thesis proposal.'
]))

# 7. Export only after core numerical consistency checks succeed.
out.mkdir(exist_ok=True)
tables = out / 'TABLES'
tables.mkdir(exist_ok=True)
copy_names = [
    'ml_test_results.csv', 'ml_primary_model_test_results.csv', 'ml_test_confusion_matrices.csv',
    'ml_station_test_results.csv', 'ml_test_calibration_curve.csv', 'ml_test_bootstrap_intervals.csv',
    'ml_validation_permutation_importance.csv', 'ml_network_feature_comparison.csv',
    'ml_paired_network_bootstrap.csv', 'journey_risk_categories.csv', 'journey_station_risk.csv',
    'journey_transfer_buffer_risk.csv', 'journey_delay_scenarios.csv', 'journey_station_delay_scenarios.csv',
    'journey_alternative_coverage.csv', 'journey_downstream_impact_summary.csv', 'journey_station_alternatives.csv'
]
for name in copy_names:
    if not (results / name).is_file():
        raise FileNotFoundError(results / name)
# Preserve copies of the previous phase statistical tables as well.
for source in sorted(results.glob('*.csv')):
    shutil.copy2(source, tables / source.name)
for name, table in [('dataset_selection_funnel.csv', funnel), ('dataset_partitions.csv', pd.DataFrame(partition_rows)),
                    ('connection_outcome_quality.csv', quality), ('paired_network_comparisons.csv', network),
                    ('research_question_evidence.csv', questions)]:
    table.to_csv(tables / name, index=False)
figure_inventory.to_csv(out / 'figure_inventory.csv', index=False)
pd.DataFrame(manifest).to_csv(out / 'reproducibility_manifest.csv', index=False)
(out / 'environment.json').write_text(json.dumps({'python': sys.version, 'platform': platform.platform(), 'packages': packages}, indent=2), encoding='utf-8')
(out / 'verification_checks.txt').write_text('\n'.join('PASS: ' + c for c in checks) + '\n', encoding='utf-8')
(out / 'research_limitations.txt').write_text('\n'.join(f'{i}. {item}' for i, item in enumerate(limitations, 1)) + '\n', encoding='utf-8')

report = [
    'FINAL THESIS RESEARCH SUMMARY', '=' * 70,
    'Evidence consolidation; not academic approval or external validation.', '',
    'DATASET SELECTION FUNNEL', funnel.to_string(index=False), '',
    f'ML selected share of eligible proxy outcomes: {100 * len(all_splits) / eligible:.2f}%', '',
    'CHRONOLOGICAL PARTITIONS', pd.DataFrame(partition_rows).to_string(index=False), '',
    'PRIMARY MODEL', primary,
    f'Test AP: {p.average_precision:.6f}', f'Test ROC-AUC: {p.roc_auc:.6f}',
    f'Test accuracy: {p.accuracy:.6f}', f'Test F1: {p.f1:.6f}',
    f'Test precision: {p.precision:.6f}', f'Test recall: {p.recall:.6f}',
    f'No-skill AP reference: {no_skill:.6f}', f'Majority-class accuracy: {max(no_skill, 1-no_skill):.6f}',
    f'TN={int(p.true_negatives)}, FP={int(p.false_positives)}, FN={int(p.false_negatives)}, TP={int(p.true_positives)}', '',
    'TEST MODEL COMPARISON (DESCRIPTIVE ONLY)',
    leaderboard[['experiment','algorithm','average_precision','roc_auc','f1']].sort_values('average_precision', ascending=False).round(6).to_string(index=False), '',
    'PAIRED NETWORK COMPARISONS (EXPLORATORY)',
    network[['algorithm','enhanced_experiment','reference_experiment','delta_average_precision','lower_95_percentile','upper_95_percentile','interval_contains_zero']].round(6).to_string(index=False), '',
    'TEST RISK CATEGORIES', risk_test.round(6).to_string(), '',
    'SMALL-DELAY SCENARIOS', scenario.round(6).to_string(index=False), '',
    'CONDITIONAL DOWNSTREAM CONSEQUENCES', impact.round(6).to_string(index=False), '',
    f'Comparable later scheduled departures: {int(known.sum()):,}/{len(test):,} ({100 * known.mean():.2f}%)',
    f'Missed proxies with comparable later departures: {int((known & missed).sum()):,}/{int(missed.sum()):,}',
    '', 'RESEARCH QUESTION EVIDENCE (THEMES; VERIFY APPROVED WORDING)'
]
for row in questions.itertuples(index=False):
    report.extend([row.question, row.finding, row.scope, 'Evidence: ' + row.evidence, ''])
report.extend(['LIMITATIONS'] + [f'- {item}' for item in limitations])
report.extend(['', 'REPRODUCIBILITY', 'Run the numbered scripts in order (11A then 11B before 12).',
               'Use original datasets and recorded environment; inspect earlier phase assumptions.',
               'Manifest hashes scripts, earlier text reports and CSV/JSON inputs; Parquet and binary models are listed by size.',
               'No raw or intermediate datasets, fitted models or existing result files changed by Phase 15.',
               f'PNG figures inventoried: {len(figure_paths)} (manual review still required).',
               f'Consistency checks passed: {len(checks)}'])
(out / 'final_research_summary.txt').write_text('\n'.join(report) + '\n', encoding='utf-8')
summary = {'primary_model': primary, 'unique_train_events': train_events, 'candidate_connections': len(candidates),
           'eligible_proxy_connections': eligible, 'ml_connections': len(all_splits), 'test_connections': len(test),
           'test_positive_proxy_labels': int(test[target].sum()), 'models_evaluated': len(models),
           'primary_test_ap': float(p.average_precision), 'primary_test_roc_auc': float(p.roc_auc),
           'primary_test_f1': float(p.f1), 'primary_test_accuracy': float(p.accuracy),
           'five_minute_scenario_missed': int(five.simulated_missed_connections),
           'five_minute_scenario_alternatives': int(five_impact.alternatives_identified),
           'five_minute_conditional_median_departure_gap': float(five_impact.median_extra_wait_minutes),
           'png_figures_inventoried': len(figure_paths), 'checks_passed': len(checks),
           'model_retraining_performed': False, 'test_threshold_optimisation_performed': False}
(out / 'final_research_summary.json').write_text(json.dumps(summary, indent=2, allow_nan=False), encoding='utf-8')
print('\n' + '\n'.join(report))
print('\n' + '=' * 70)
print('FINAL RESEARCH RESULTS SUMMARY')
for key, value in summary.items():
    print(f'{key}: {value}')
print('Output folder:', out)
print('NO MODEL RETRAINING PERFORMED')
print('NO TEST THRESHOLD OPTIMISATION PERFORMED')
print('FINAL RESEARCH RESULTS CONSOLIDATION COMPLETED')
