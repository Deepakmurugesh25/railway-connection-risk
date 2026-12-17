"""One read-only DB API request; no continuous monitoring, prediction or intervention."""
import argparse, datetime as dt, os, json, hashlib, urllib.request, urllib.error, urllib.parse, uuid
from pathlib import Path

class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Prevent API headers being forwarded to another URL."""
    def redirect_request(self, *args, **kwargs):
        return None

ap=argparse.ArgumentParser(); ap.add_argument('resource',choices=['station','plan','fchg']); ap.add_argument('parts',nargs='+'); ap.add_argument('--base',required=True,help='Exact production base URL shown in your subscribed DB Timetables product'); a=ap.parse_args()
if not a.base.startswith('https://apis.deutschebahn.com/'): ap.error('Use the official HTTPS production API host')
if len(a.parts)!={'station':1,'plan':3,'fchg':1}[a.resource]: ap.error('station: pattern; plan: EVA YYMMDD HH; fchg: EVA')
if not all(os.getenv(k) for k in ['DB_CLIENT_ID','DB_API_KEY']): ap.error('Set DB_CLIENT_ID and DB_API_KEY locally first; do not share credentials')
url=a.base.rstrip('/')+'/'+a.resource+'/'+ '/'.join(urllib.parse.quote(x,safe='') for x in a.parts)
req=urllib.request.Request(url,headers={'DB-Client-Id':os.environ['DB_CLIENT_ID'],'DB-Api-Key':os.environ['DB_API_KEY'],'Accept':'application/xml'})
start=dt.datetime.now(dt.timezone.utc)
try:
    with urllib.request.build_opener(NoRedirect).open(req,timeout=30) as resp: raw=resp.read(); status=resp.status; typ=resp.headers.get('Content-Type','')
except urllib.error.HTTPError as e: raise SystemExit(f'HTTP {e.code}: check subscription, permissions and rate limits; no snapshot stored')
except urllib.error.URLError as e: raise SystemExit(f'Connection failed: {e.reason}')
end=dt.datetime.now(dt.timezone.utc); dest=Path(__file__).resolve().parents[1]/'02_RAW_DATA'; dest.mkdir(exist_ok=True)
name=end.strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex; (dest/(name+'.bin')).write_bytes(raw)
meta=dict(requested_at_utc=start.isoformat(),received_at_utc=end.isoformat(),url=url,status=status,content_type=typ,sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw)); (dest/(name+'.json')).write_text(json.dumps(meta,indent=2),encoding='utf-8'); print(json.dumps(meta,indent=2))
