"""Descriptive arm comparison only. Requires approved, observed passenger data."""
import argparse,csv,json
from pathlib import Path
p=argparse.ArgumentParser(); p.add_argument('csv',type=Path); a=p.parse_args()
with a.csv.open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f))
if not rows: raise SystemExit('No passenger observations; no effect calculated')
seen=set(); arms={k:dict(n=0,missed=0,missing=0) for k in ('control','intervention')}
for r in rows:
    if not r['study_id'] or r['study_id'] in seen: raise ValueError('Missing or duplicate study ID')
    seen.add(r['study_id']); arm=arms[r['assigned_arm']]
    if r['eligible_transfer'] not in ('0','1') or r['followup_complete'] not in ('0','1'): raise ValueError('Invalid flags')
    if r['eligible_transfer']=='0': continue
    if r['followup_complete']=='0': arm['missing']+=1; continue
    if r['missed_intended_connection'] not in ('0','1'): raise ValueError('Missing/invalid outcome')
    arm['n']+=1; arm['missed']+=int(r['missed_intended_connection'])
if not all(x['n'] for x in arms.values()): raise SystemExit('Both arms require observed eligible passengers')
for x in arms.values(): x['rate']=x['missed']/x['n']
c=arms['control']['rate']; i=arms['intervention']['rate']; print(json.dumps(dict(arms=arms,absolute_rate_difference=c-i,relative_reduction_pct=100*(c-i)/c if c else None,warning='Complete-case descriptive comparison only; not causal; cluster-aware inference, missingness and protocol audit required'),indent=2))
