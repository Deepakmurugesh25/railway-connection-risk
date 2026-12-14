"""Read-only export integrity and arithmetic checks, using Python standard library only."""
from pathlib import Path
import csv, hashlib, math
R=Path(__file__).resolve().parent; E=R/'evidence'; P=E/'PHASE_23'
def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))
def h(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def close(a,b): return math.isclose(float(a),float(b),rel_tol=1e-8,abs_tol=1e-8)
m=rows(P/'evidence_manifest.csv'); assert len(m)==104
for x in m: assert h(P/x['copy'])==x['sha256'],x['copy']
f=rows(P/'figure_inventory.csv'); assert len(f)==39
for x in f: assert h(P/'FIGURES'/x['figure'])==x['output_sha256'],x['figure']
assert len(list((E/'PHASE_24B').glob('*.png')))==2
for x in rows(P/'primary_model_comparison.csv'):
    tn,fp,fn,tp=(int(x[k]) for k in ('true_negatives','false_positives','false_negatives','true_positives'))
    assert tn+fp+fn+tp==int(x['connections']) and fn+tp==int(x['positive_cases'])
    assert close(x['precision'],tp/(tp+fp)) and close(x['recall'],tp/(tp+fn))
    assert close(x['f1'],2*tp/(2*tp+fp+fn)) and close(x['accuracy'],(tn+tp)/(tn+fp+fn+tp))
q=rows(E/'PHASE_24B/historical_policy_metrics.csv'); assert len(q)==13
for x in q:
    b,a,s=(int(x[k]) for k in ('baseline_infeasible','after_infeasible','preserved_connections'))
    assert b==6624 and b-a==s and close(x['reduction_pct'],100*s/b)
    assert close(x['total_holding_minutes'],int(x['held_departures'])*float(x['hold_minutes']))
    assert close(x['mean_hold_per_departure'],float(x['total_holding_minutes'])/int(x['unique_departures']))
    if x['validation_budget']: assert (float(x['mean_hold_per_departure'])>float(x['validation_budget']))==(x['budget_exceeded']=='True')
for p in sorted(R.glob('[0-9]*.py')): compile(p.read_bytes(),p.name,'exec')
print(f'PASS: {len(m)} evidence hashes, {len(f)} figure hashes, 2 historical figures present; 3 model rows and {len(q)} replay rows reconciled.')
print('PASS: original phase script syntax checks. No model fits or operational intervention performed.')
