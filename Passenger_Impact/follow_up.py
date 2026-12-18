"""Local readout for the original 18 December extension. No network or new forecasts."""
from pathlib import Path
import hashlib,sys,datetime as dt,json,html,time
from zoneinfo import ZoneInfo
root=Path(sys.argv[1]).resolve()
target=root/'Follow_up.html'
now=lambda:dt.datetime.now(dt.timezone.utc)
cet=ZoneInfo('Europe/Berlin')
ist=ZoneInfo('Asia/Kolkata')
end=dt.datetime(2026,12,18,14,49,tzinfo=cet)
def fmt(x):return '—' if x is None else str(x)
def view():
    s=sorted((root/'reports').glob('*/summary.json'))[-1]
    result=json.loads(s.read_text(encoding='utf8'))
    assert result['passenger_effect'] is None and not result['dispatched']
    assert hashlib.sha256((root/'predictions_lock.json').read_bytes()).hexdigest()=='bda3f154e9e32081b02758e8732dfcc1a65fadd5edddefceeda757fe1edff6bd'
    assert result['lock']==json.loads((root/'predictions_lock.json').read_text())
    for name,h in result['sha256'].items():assert hashlib.sha256((s.parent/name).read_bytes()).hexdigest()==h
    a=result['all'];assert a['locked']==15 and a['flags']==3
    asof=dt.datetime.fromisoformat(result['as_of_utc'])
    phase={'interim':'Follow-up in progress' if now()<end else 'Partial follow-up only','final':'Final station poll received','closed_incomplete':'Follow-up incomplete'}[result['stage']]
    rows=''
    for site,r in [*result['by_station'].items(),('All sites',a)]:
        rows+='<tr><th>'+html.escape(site)+'</th>'+''.join('<td>'+fmt(r[k])+'</td>' for k in ['locked','flags','eligible','tp','fp','fn','tn'])+'</tr>'
    refresh='<meta http-equiv="refresh" content="30">' if now()<end and result['stage']=='interim' else ''
    page=f"""<!doctype html><html lang="en"><meta charset="utf-8">{refresh}<meta name="viewport" content="width=device-width, initial-scale=1">
<title>18 December • Forecast follow-up</title><style>
body{{margin:5vh auto;padding:0 4vw;max-width:970px;background:#f6fafb;color:#162e44;font:17px/1.53 'Segoe UI',sans-serif}}
h1{{line-height:1.15;font: bold 37px Georgia,serif}}b,a,h2{{color:#00695f}}table{{border-collapse:collapse;width:100%;background:white}}th,td{{text-align:right;padding:10px;border-bottom:1px solid #d5e0e5}}th:first-child{{text-align:left}}thead{{background:#16334d;color:white}}
tr:last-child td{{font-weight:bold}}.scroll{{overflow:auto}}small{{color:#445a68}}</style>
<body><b>18 DECEMBER 2026 &nbsp; / &nbsp; SEPARATE EXPLORATORY BATCH</b>
<h1>{phase}</h1><p>Latest station report received at {asof.astimezone(cet):%H:%M:%S} CET ({asof.astimezone(ist):%H:%M:%S} IST). Last planned poll at 14:45 CET (19:15 IST).</p>
<p>The model raised 3 alerts across 15 pairs of trains. <b>{a['eligible']} pairs</b> currently meet the timing checks. This page reads the dated local reports. The dissertation uses the forecast snapshot only.</p>
<div class="scroll"><table><thead><tr><th>Station</th><th>Pairs</th><th>Alerts</th><th>Eligible</th><th>TP</th><th>FP</th><th>FN</th><th>TN</th></tr></thead><tbody>{rows}</tbody></table></div>
<p><small>TP = short gap detected. FP = false alert. FN = short gap missed. TN = correctly unflagged. A dash means no eligible pairs. Only eligible pairs enter these four counts. Alerts include all forecasts.</small></p>
<h2>What this measures</h2><p>A reported interval below five minutes is the timing outcome. Reports can still be estimates. The forecasts share two incoming trains. No operational action was taken and actual passenger disruption reduction remains unmeasured.</p>
<p><a href="{s.relative_to(root).as_posix()}">Dated summary</a> &nbsp; <a href="{s.parent.relative_to(root).as_posix()}/all_pairs.csv">All pairs</a> &nbsp; <a href="live_features_audit.json">Input checks</a></p></body></html>"""
    temp=target.with_suffix('.tmp')
    temp.write_text(page,encoding='utf8')
    temp.replace(target)
    return result['stage']
if __name__=='__main__':
    last=None
    while True:
        try:
            s=sorted((root/'reports').glob('*/summary.json'))[-1]
            if s!=last or now()>=end:
                stage=view();last=s
                if stage!='interim':break
        except (OSError,json.JSONDecodeError):pass
        if '--monitor' not in sys.argv or now()>=end:break
        time.sleep(12)

