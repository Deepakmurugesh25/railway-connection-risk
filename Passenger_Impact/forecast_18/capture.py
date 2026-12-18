"""Public Deutsche Bahn IRIS Timetables read-only capture. No credentials. No dispatch."""
from pathlib import Path
import xml.etree.ElementTree as ET
import datetime as dt, json, time, sys, re, hashlib, urllib.request, email.utils
from zoneinfo import ZoneInfo
import os
D=Path(os.environ.get("IRIS_18_ARCHIVE",Path(__file__).resolve().parent)).resolve()
RAW=D/'original_xml'
B=ZoneInfo('Europe/Berlin')
UTC=dt.timezone.utc
PILOT={'08000152':'Hannover Hbf','08000169':'Hildesheim Hbf','08000128':'Göttingen'}
TRAINS={'RE','RB','S','ME','NWB','ENO','erx','WFB'}
def now():return dt.datetime.now(UTC)
def sha(b):return hashlib.sha256(b).hexdigest()
def get(eva,hour=None):
    assert re.fullmatch('08[0-9]{6}',eva)
    if hour is not None:
        assert re.fullmatch(r'261218/(?:0[6-9]|1[0-4])',hour)
        path='plan/'+str(int(eva))+'/'+hour
    else:
        assert eva in PILOT
        path='fchg/'+str(int(eva))
    url='https://iris.noncd.db.de/iris-tts/timetable/'+path
    RAW.mkdir(exist_ok=True)
    label=path.replace('/','_')
    if hour and list(RAW.glob(label+'_*.json')):return
    start=now()
    req=urllib.request.Request(url,headers={'User-Agent':'RailwayResearch/1.0','Accept':'application/xml'})
    with urllib.request.urlopen(req,timeout=12) as res:
        data=res.read(5000000)
        end=now()
        assert res.status==200 and res.geturl()==url
        server=email.utils.parsedate_to_datetime(res.headers['Date']).astimezone(UTC)
    assert abs((end-server).total_seconds())<120 and end>=start
    assert b'<!DOCTYPE' not in data and len(data)<5000000
    root=ET.fromstring(data)
    assert root.tag=='timetable' and root.get('station')
    if eva in PILOT:assert root.get('station')==PILOT[eva]
    stem=RAW/(label+'_'+end.strftime('%Y%m%dT%H%M%S%fZ'))
    with stem.with_suffix('.xml').open('xb') as f:f.write(data)
    info=dict(eva=eva,url=url,start=start.isoformat(),received=end.isoformat(),server_date=server.isoformat(),sha256=sha(data),bytes=len(data),station=root.get('station'),stops=len(root.findall('s')),kind='plan' if hour else 'fchg',hour=hour)
    with stem.with_suffix('.json').open('x',encoding='utf8') as f:json.dump(info,f,ensure_ascii=False,indent=2)
    print(end.isoformat(),label,info['station'],info['stops'],flush=True)
def captures(kind):
    for f in sorted(RAW.glob(kind+'_*.json')):
        m=json.loads(f.read_text(encoding='utf8'))
        b=f.with_suffix('.xml').read_bytes()
        assert m['sha256']==sha(b)
        yield m,ET.fromstring(b)
def batch(tasks):
    for eva,h in tasks:
        try:get(eva,h)
        except Exception as e: print(eva,h,type(e).__name__,str(e)[:150],flush=True)
        time.sleep(1.05)
if __name__=='__main__':
    if sys.argv[1]=='pilot':
        batch([(e,'261218/'+str(h)) for h in [12,13,14] for e in PILOT])
    elif sys.argv[1]=='context':
        jobs=json.loads((D/'upstream_requests.json').read_text())
        assert len(jobs)<=30
        batch(jobs)
    elif sys.argv[1]=='reports':
        batch([(e,None) for e in PILOT])

