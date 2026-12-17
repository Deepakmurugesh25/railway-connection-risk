"""Evaluate joined, audited prospective proxy records. Not a data adapter or field validation."""
import argparse, csv, json, math
from datetime import datetime
from pathlib import Path
from sklearn.metrics import average_precision_score, roc_auc_score, confusion_matrix, precision_score, recall_score, f1_score
ap=argparse.ArgumentParser(); ap.add_argument('csv',type=Path); ap.add_argument('--threshold',type=float,required=True,help='Exact authenticated original registry threshold'); ap.add_argument('--model-sha256',required=True); a=ap.parse_args()
if not 0<=a.threshold<=1: ap.error('Invalid threshold')
def ts(s):
    t=datetime.fromisoformat(s.replace('Z','+00:00'))
    if t.utcoffset() is None: raise ValueError('Timezone required')
    return t
with a.csv.open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f))
if not rows: raise SystemExit('No observed prospective rows; no results computed')
keys=set(); y=[]; s=[]; leads=[]
for row in rows:
    key=tuple(row[k] for k in ['eva','arrival_event_id','departure_event_id'])
    if key in keys or not all(key): raise ValueError('Duplicate or missing event identifiers')
    keys.add(key); cutoff=ts(row['cutoff_utc']); pred=ts(row['prediction_logged_utc']); feat=ts(row['latest_feature_received_utc']); outcome=ts(row['outcome_observed_utc']); scheduled=ts(row['scheduled_arrival_utc']);
    if not feat<=pred<=cutoff<outcome or (scheduled-cutoff).total_seconds()!=900: raise ValueError('Cutoff or chronology violation')
    if row['model_sha256']!=a.model_sha256: raise ValueError('Model identity mismatch')
    label=int(row['actual_proxy_label']); score=float(row['risk_score'])
    if label not in (0,1) or not math.isfinite(score) or not 0<=score<=1: raise ValueError('Invalid label or score')
    y.append(label); s.append(score); leads.append((scheduled-pred).total_seconds()/60)
if len(set(y))!=2: raise SystemExit('Both outcome classes required; no discrimination results computed')
p=[int(v>=a.threshold) for v in s]; tn,fp,fn,tp=map(int,confusion_matrix(y,p,labels=[0,1]).ravel()); print(json.dumps(dict(n=len(y),positive=sum(y),average_precision=average_precision_score(y,s),roc_auc=roc_auc_score(y,s),precision=precision_score(y,p,zero_division=0),recall=recall_score(y,p),f1=f1_score(y,p),tn=tn,fp=fp,fn=fn,tp=tp,min_scheduled_lead_minutes=min(leads),scope='prospective timing-proxy evaluation only; input provenance requires separate audit'),indent=2))
