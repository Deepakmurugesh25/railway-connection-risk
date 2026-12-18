"""Verify the frozen 18 December scores offline using the trusted, hash-checked thesis model."""
import sys,json,hashlib,datetime as dt
from pathlib import Path
import pandas as pd,numpy as np,joblib
if not __debug__ or '--trusted-model' not in sys.argv:raise SystemExit('Use --trusted-model for the trusted research checkout only. Keep assertions on.')
root=Path(sys.argv[1])
d=Path(__file__).parent/'forecast_18'
def sha(f):
    with f.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def js(f):return json.loads(f.read_text(encoding='utf8'))
assert sha(d/'predictions_lock.json')=='bda3f154e9e32081b02758e8732dfcc1a65fadd5edddefceeda757fe1edff6bd'
lock=js(d/'predictions_lock.json')
for k,h in lock['sha256'].items():assert sha(d/k)==h,k
protocol=js(d/'protocol.json')
assert {r['url']:r['sha256'] for r in js(d/'plan_sources.json')}==protocol['plan_hashes']
m=root/'MODELS/C_upstream_schedule__Random_Forest.joblib'
assert sha(m)==protocol['hashes']['frozen_model']=='007a960730145f82f6fadb25cd87ed6c8b79948f70656f5a3376ec538a36e228'
model=joblib.load(m)
feats=protocol['features']
assert len(feats)==15 and list(model.feature_names_in_)==feats and list(model.classes_)==[0,1]
key=['eva','arrival_event_id','departure_event_id']
a,b=[pd.read_csv(d/f,dtype={'eva':str}) for f in ['inputs.csv','predictions.csv']]
assert len(a)==15 and a[key].equals(b[key]) and not a.duplicated(key).any()
closed=dt.datetime.fromisoformat(lock['closed_utc'])
for r in b.itertuples():
    parse=dt.datetime.fromisoformat
    assert parse(r.latest_feature_received_utc)<=parse(r.prediction_logged_utc)<=closed<=parse(r.cutoff_utc)
    assert parse(r.scheduled_arrival_utc)-parse(r.cutoff_utc)==dt.timedelta(minutes=15)
pred=model.predict_proba(a[feats])[:,1]
assert np.max(abs(pred-b.risk_score.to_numpy()))<=1e-12
assert np.array_equal(b.predicted_positive,pred>=protocol['threshold'])
assert b.predicted_positive.sum()==3
print('PASS: 15 locked pairs, 15 original inputs each, 3 alerts, no cutoff violations. No passenger outcome tested.')

