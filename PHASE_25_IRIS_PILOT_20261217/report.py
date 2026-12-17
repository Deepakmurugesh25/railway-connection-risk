"""Local read-only analysis and evidence page. No web server or remote access."""
import os,time,html,traceback
from evaluate import D,B,UTC,T,dt,now,json,sha,analyse,persist,PILOT,check
def pct(x):
    return '—' if x is None else f'{100*x:.1f}%'
def fmt(x):
    if x is None:return '—'
    if isinstance(x,float):return f'{x:.3f}'
    return str(x)
def berlin(t):return T(t).astimezone(B).strftime('%H:%M:%S')
def table(head,rows):
    return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+html.escape(s)+'</th>' for s in head)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+html.escape(fmt(s))+'</td>' for s in row)+'</tr>' for row in rows)+'</tbody></table></div>'
def render(s,path,base):
    m=s['all']
    interim=s['stage']=='interim'
    n=m['eligible']
    sites=list(s['by_station'].items())
    sample=sites+[('All stations',m),('Archive-hour subset',s['archive_hour_compatible'])]
    stage={'interim':'Follow-up in progress','final':'Follow-up closed','closed_incomplete':'Follow-up closed with missing final checks'}[s['stage']]
    coverage=table(['Station or subset','Scored','Flagged','Evaluated','Coverage','Flags evaluated','Under 5 min','Departures¹'],[
        [site,v['locked'],v['flags'],v['eligible'],pct(v['coverage']),v['evaluated_flags'],v['positive'],str(v['evaluated_departures'])+' / '+str(v['departures'])] for site,v in sample])
    confusion=table(['Station or subset','TP','FP','FN','TN','Precision','Recall','F1','AP','ROC AUC'],[
        [site]+[v[k] for k in ('tp','fp','fn','tn')]+[pct(v[k]) for k in ('precision','recall')]+[v[k] for k in ('f1','average_precision','roc_auc')] for site,v in sample])
    ranking=table(['Ranking','Average precision','ROC AUC'],[
        ['Frozen Random Forest',m['average_precision'],m['roc_auc']],['Shortest scheduled transfer first',m['shortest_gap_ap'],m['shortest_gap_auc']]])
    labels={'eligible':'Evaluated','cancellation':'Cancellation','no_reported_time':'Time missing','conflicting_identity':'Conflicting identity','malformed_report':'Malformed time','awaiting_post_event_report':'No qualifying later report','delay_out_of_range':'Delay outside limits'}
    reasons=' &nbsp; · &nbsp; '.join(f'<b>{v}</b> {labels[k].lower()}' for k,v in sorted(m['states'].items()))
    counts=' &nbsp; · &nbsp; '.join(f'{name} <b>{len(times)}/18</b> ({berlin(times[-1]) if times else "none"})' for name,times in s['site_receipts'].items())
    if not n:
        finding='No transfer has a qualifying pair of later reports yet.' if interim else 'No transfer had two qualifying reports. Performance could not be estimated.'
    else:
        finding=f'Of the {n} transfers with qualifying later reports, {m["positive"]} had under five minutes to change trains. The model flagged {m["tp"]} of those, missed {m["fn"]} and raised {m["fp"]} false alerts in the evaluated group.'
    head='<meta http-equiv="refresh" content="60">' if interim and base=='' else ''
    tag='This is an interim count. Later reports can change it.' if interim else 'These figures describe only the observed subset from one evening.'
    note='The two rankings require both outcome classes.' if m['average_precision'] is None else 'The fraction below five minutes in the evaluated group was '+pct(m['positive']/n)+'.'
    start,end=s['lead_minutes_at_lock']
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">{head}
<title>Railway transfer risk • 17 December 2026</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#edf2f4;color:#142e40;font:16px/1.53 "Segoe UI",sans-serif}}main{{max-width:1020px;margin:26px auto;background:#fff;padding:3.7% 4.5%;box-shadow:0 6px 26px #162b370e}}
h1,h2,p{{margin:.4em 0 .65em}}h1{{font-size:clamp(28px,4.2vw,40px);line-height:1.13;letter-spacing:-.03em}}h2{{margin-top:1.5em;font-size:21px}}.top{{font-size:12px;letter-spacing:.13em;text-transform:uppercase;font-weight:bold;color:#08665f;border-top:5px solid #08786d;padding-top:12px}}.small,footer{{font-size:14px;color:#425b6a}}
.grid{{display:grid;grid-template-columns:repeat(3,1fr);margin:22px 0;background:#133649;color:white;gap:1px}}.stat{{padding:16px 18px;font-size:14px}}.num{{display:block;font:600 36px/1.12 "Segoe UI",sans-serif;letter-spacing:-.02em;color:#93e5cf}}
.scroll{{overflow-x:auto;margin:10px 0 12px}}table{{font-variant-numeric:tabular-nums;width:100%;border-collapse:collapse;font-size:14px}}th,td{{padding:8px 7px;text-align:right;border-bottom:1px solid #d5e0e6}}th{{background:#ecf3f6;color:#274859;font-weight:600}}th:first-child,td:first-child{{text-align:left}}td:first-child{{white-space:nowrap}}tr:nth-child(4){{font-weight:700;color:#056557}}
.warning{{margin:18px 0;border-left:4px solid #c68128;padding:12px 16px;background:#fff6e8}}a{{color:#075b78;text-underline-offset:3px}}footer{{border-top:1px solid #ccdae1;margin-top:24px;padding-top:14px}}@media(max-width:600px){{.grid{{grid-template-columns:1fr}}.stat{{padding:9px 15px}}.num{{font-size:25px;display:inline;margin-right:10px}}main{{margin:0}}}}
@page{{size:A4;margin:16mm}}@media print{{main{{box-shadow:none;padding:0;margin:0}}body{{background:white;font-size:10pt}}.small,footer,table{{font-size:8.6pt}}.grid{{border:1px solid #adb9c4;background:white;color:#142e40;margin:12px 0}}.num{{font-size:22pt;color:#142e40}}.stat{{padding:7px}}.scroll{{overflow:visible}}td,th{{padding:5px 3px}}h2{{font-size:13pt}}h1{{font-size:23pt}}.page{{break-before:page}}tr,table,.warning{{break-inside:avoid}}a{{color:#142e40}}}}
</style></head><body><main>
<div class="top">17 December 2026 &nbsp; / &nbsp; Phase 25 &nbsp; / &nbsp; {stage}</div>
<h1>Railway transfer risk in live service</h1>
<p class="small">Researcher &nbsp; · &nbsp; STUDENT_ID &nbsp; · &nbsp; All times in Germany (CET) &nbsp; · &nbsp; Latest station report {berlin(s['as_of_utc'])}</p>
<p>The model scored possible regional train transfers before the incoming trains were due. It sent no instructions to staff or passengers.</p>
<div class="grid"><div class="stat"><span class="num">{m['locked']}</span>Transfers scored</div><div class="stat"><span class="num">{m['flags']}</span>Risk alerts logged</div><div class="stat"><span class="num">{n} / {m['locked']}</span>Transfers evaluated</div></div>
<p><strong>{finding}</strong> {tag}</p>
<h2>Which transfers could be checked?</h2>{coverage}
<p class="small">¹ Distinct departures evaluated / scored. The archive-hour subset overlaps the three stations. It applies the historical schedule availability convention to the live sample.</p>
<p>{reasons}.</p>
<p class="small">Each label requires two reported times checked at or after both the respective scheduled and reported event times. DB may still supply estimates. A missing time remains unknown. A dash means unavailable or undefined.</p>
<div class="warning"><b>Passenger disruption reduction remains unknown.</b> One pair of trains can serve many travellers or none. No evidence here identifies who intended to transfer, who boarded or how service would have differed under a model-guided intervention.</div>
<p class="small">Station reports received, including the initial check and up to 17 follow-ups. The last receipt time appears in brackets.</p><p class="small">{counts}</p>
<p class="small">Scheduled departures {berlin(s['first_departure'])[:5]}–{berlin(s['last_departure'])[:5]}. Last planned check 21:21 with three minutes allowed for receipt. Check the latest report time before citing this page.</p>
<div class="page"></div><div class="top">Evidence and interpretation &nbsp; / &nbsp; 17 December 2026</div>
<h2>How did the alerts compare with later reports?</h2>{confusion}
<p class="small">TP and FP count alerts with a gap under five minutes and at least five minutes respectively. FN and TN count the same two outcomes among unflagged transfers. Precision is the share of evaluated alerts below five minutes. Recall is the share of short transfers flagged. F1 combines both.</p>
<h2>Comparison with the scheduled transfer time</h2>{ranking}
<p class="small">{note} AP means average precision. ROC AUC describes ranking across thresholds. The data are too limited for a claim of superiority or general reliability.</p>
<h2>What the test establishes</h2>
<p>At {berlin(s['lock']['closed_utc'])} the batch was locked {start:.2f}–{end:.2f} minutes before scheduled arrivals. The original Random Forest used 15 schedule predictors and its original threshold of {s['threshold']:.6f} (rounded for display). Later station reports had no role in scoring. A positive timing proxy means a reported transfer gap strictly below five minutes.</p>
<p>There were {m['arrivals']} distinct incoming stops and {m['departures']} outgoing stops in a single hour of scheduled arrivals. Several pairs share a train. Missing reports, cancellations, unequal follow-up and service-category restrictions can change which pairs are evaluated. This pilot cannot establish how the model performs throughout the network.</p>
<p><b>Phase 26</b> requires actual outcomes under comparable service with and without model support. Passenger benefit was not evaluated.</p>
<footer>Source &nbsp; Deutsche Bahn IRIS Timetables, captured locally on 17 December 2026. &nbsp;
<a href="{base}protocol.json">Protocol</a> · <a href="{base}predictions_lock.json">Prediction hashes</a> · <a href="{base}live_features_audit.json">Feature audit</a> · <a href="{path}summary.json">Measures</a> · <a href="{path}all_pairs.csv">All transfers</a> · <a href="{path}evaluation.csv">Evaluated transfers</a> · <a href="{path}sources.csv">Station records</a> · <a href="{base}../PHASE_26_FIELD_READINESS/README.md">Passenger study</a></footer>
</main></body></html>'''
def save_current(path,text):
    tmp=path.with_name(path.name+'.'+str(os.getpid())+'.tmp')
    tmp.write_text(text,encoding='utf8')
    os.replace(tmp,path)
def publish():
    rows,s,sources=analyse()
    folder=persist(rows,s,sources)
    page=render(s,'','../../')
    with (folder/'snapshot.html').open('x',encoding='utf8') as f:f.write(page)
    path=folder.relative_to(D).as_posix()+'/'
    save_current(D/'LIVE_STATUS.html',render(s,path,''))
    status=dict(report=path,stage=s['stage'],last_receipt=s['as_of_utc'],updated=s['computed_utc'],pid=os.getpid(),summary_sha256=sha((folder/'summary.json').read_bytes()),snapshots=len(sources),**s['all'])
    save_current(D/'latest.json',json.dumps(status,indent=2,allow_nan=False))
    print(status,flush=True)
    return s
def loop():
    deadline=dt.datetime(2026,12,17,21,24,tzinfo=B)
    marker=None
    while True:
        try:
            files=sorted(f.name for f in (D/'original_xml').glob('fchg_*.json'))
            if marker!=files or now()>=deadline:
                if marker!=None and now()<deadline:time.sleep(6)
                s=publish()
                if s['stage']!='interim':break
                marker=files
        except Exception:
            traceback.print_exc()
            if now()>deadline+dt.timedelta(seconds=45):raise
        time.sleep(12)
if __name__=='__main__':loop()

