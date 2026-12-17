"""Synthetic software tests only: NOT experimental evidence."""
import io,json,tempfile
from pathlib import Path
from urllib.error import HTTPError
import numpy as np,pandas as pd
import phase25_openboards_check as api
import verify_and_score as s
class Response(io.BytesIO):
    status=200
class MockSuccess:
    def open(self,req,timeout): return Response(b'{"synthetic_test":true}')
class MockDenied:
    def open(self,req,timeout): raise HTTPError(req.full_url,401,'test',{},None)
class Dummy:
    def predict_proba(self,x): return np.tile([0.75,0.25],(len(x),1))
print("SYNTHETIC SOFTWARE TESTS ONLY — NOT LIVE EVIDENCE")
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp); r=api.check('dummy-client','dummy-secret',p,MockSuccess()); assert len(r['requests'])==2 and all('file' in x for x in r['requests'])
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp); r=api.check('dummy-client','dummy-secret',p,MockDenied()); assert len(r['requests'])==1 and r['requests'][0]['http_status']==401 and not (p/'arrivals.json').exists()
x=pd.DataFrame([dict(zip(s.FEATURES,[10,7,7,0,0,1,np.sin(2*np.pi*7/24),np.cos(2*np.pi*7/24),0,np.nan,np.nan,'8000152','RE','RB','Same']))]); x=x.assign(arrival_event_id='fake_a',departure_event_id='fake_d',arrival_trip_id='fake_trip_a',departure_trip_id='fake_trip_d',captured_utc='2026-01-01T06:00:00Z',arrival_planned_utc='2026-01-01T06:20:00Z',departure_planned_utc='2026-01-01T06:30:00Z',mapping_reviewed='yes')
assert s.score(Dummy(),s.FEATURES[:11],s.FEATURES[11:],0.18959134120963123,x).alert.tolist()==[1]
try: s.score(Dummy(),s.FEATURES[:11],s.FEATURES[11:],0.18959134120963123,x.assign(captured_utc='2026-01-01T06:19:00Z'))
except ValueError: pass
else: raise AssertionError('Late capture not rejected')
print('PASS: mock HTTP success and 401, normalized scoring path, late cutoff rejection. No live data or actual model tested here.')
