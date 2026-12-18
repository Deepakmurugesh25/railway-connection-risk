"""Read the locked live pilot and reconstruct a report from archived IRIS responses.
No network, no training or dispatch. Labels refer ONLY to the reported-time proxy."""
from watch import verify
import csv, json, datetime as dt, collections, math
from pathlib import Path
from capture import D, B, PILOT, UTC, captures, sha, now
from collections import Counter, defaultdict
T=dt.datetime.fromisoformat
ROLES={'ar':'arrival','dp':'departure'}
FIELDS='eva arrival_event_id departure_event_id cutoff_utc prediction_logged_utc latest_feature_received_utc outcome_observed_utc scheduled_arrival_utc model_sha256 actual_proxy_label risk_score'.split()
def check(ok,reason):
    if not ok: raise ValueError(reason)
def key(r):
    return r['eva'],r['arrival_event_id'],r['departure_event_id']
def readcsv(name):
    with (D/name).open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f))
    keyed={key(r):r for r in rows}
    check(len(keyed)==len(rows)>0 and all(all(k) for k in keyed),'invalid keys')
    return keyed
def iristime(s):
    if len(s)!=10 or not s.isascii() or not s.isdigit():raise ValueError('bad ct')
    return dt.datetime.strptime(s,'%y%m%d%H%M').replace(tzinfo=B)
def checked_inputs(lock,protocol):
    inputs=readcsv('inputs.csv')
    pred=readcsv('predictions.csv')
    check(inputs.keys()==pred.keys(),'cohort mismatch')
    closed=T(lock['closed_utc'])
    planned={}
    files={}
    for m,root in captures('plan'):
        check(m['station']==root.get('station') and m['url']==protocol['source']+'plan/'+str(int(m['eva']))+'/'+m['hour'],'plan identity')
        if m['eva'] in PILOT:check(m['station']==PILOT[m['eva']],'plan station')
        check(T(m['start'])<=T(m['received'])<=closed and T(m['server_date'])<=closed,'late input')
        files[m['url']]=m['sha256']
    check(files==protocol['plan_hashes'],'unrecognised plan')
    for k,r in pred.items():
        x=inputs[k]
        at,cutoff,logged,feat=map(T,[r['scheduled_arrival_utc'],r['cutoff_utc'],r['prediction_logged_utc'],r['latest_feature_received_utc']])
        check(T(x['arrival_planned_time'])==at and T(x['latest_feature_received_utc'])==feat,'conflicting input')
        check(feat<=logged<=closed<=cutoff and (at-cutoff).total_seconds()==900,'time ordering')
        check(r['model_sha256']==protocol['hashes']['frozen_model'] and float(r['classification_threshold'])==protocol['threshold'],'frozen values')
        risk=float(r['risk_score'])
        check(0<=risk<=1 and int(r['predicted_positive'])==int(risk>=protocol['threshold']),'flag mismatch')
        r.update({f:x[f] for f in ('station','archive_hour_compatible','scheduled_transfer_minutes','planned_cancellation','arrival_number','departure_number')})
        r['lead_minutes_at_lock']=(at-closed).total_seconds()/60
        for role,name in ROLES.items():
            ident=(k[0],r[name+'_event_id'],role)
            sched=T(r[name+'_planned_time'])
            check(planned.setdefault(ident,sched)==sched==T(x[name+'_planned_time']),'identity conflict')
    return pred,planned

def gather(planned,closed,end):
    bad=defaultdict(set)
    last={}
    sources=[]
    seen=Counter()
    for m,root in sorted(captures('fchg'),key=lambda a:T(a[0]['received'])):
        eva=m['eva']
        times=tuple(T(m[f]) for f in ('start','received','server_date'))
        if times[1]>end+dt.timedelta(minutes=3):continue
        # Exclude first Hannover baseline whose HTTP Date falls in the lock second.
        if m['sha256']=='15a4a16b61ef5f7487057a6c2cf174f39ca0b16fc6b2127d58dcd0f272b4225f':continue
        check(min(times)>closed and times[0]<=times[1] and abs((times[1]-times[2]).total_seconds())<120,'report chronology')
        check(eva in PILOT and root.get('station')==m['station']==PILOT[eva] and int(root.get('eva'))==int(eva),'report site')
        check(m['url']=='https://iris.noncd.db.de/iris-tts/timetable/fchg/'+str(int(eva)),'report url')
        sources.append(m)
        within={}
        for s in root.findall('s'):
            for event in s:
                ident=(eva,s.get('id'),event.tag)
                if ident not in planned:continue
                attrs=tuple(event.get(a) for a in ('pt','ct','cs','ps','clt'))
                if within.setdefault(ident,attrs)!=attrs:bad[ident].add('conflicting_identity')
                pt,ct,cs,ps,clt=attrs
                if ps=='c' or cs=='c' or clt:bad[ident].add('cancellation')
                if pt and pt!=planned[ident].strftime('%y%m%d%H%M'):bad[ident].add('conflicting_identity')
                if s.get('eva') and s.get('eva').lstrip('0')!=eva.lstrip('0'):bad[ident].add('conflicting_identity')
                if not ct:continue
                seen[ident]+=1
                try:t=iristime(ct)
                except ValueError:
                    bad[ident].add('malformed_report')
                    continue
                last[ident]=dict(reported=t,received=times[1],earliest=min(times),digest=m['sha256'])
    return last,bad,seen,sources

def judge(sched,obs,issues):
    if issues:return sorted(issues)[0]
    if not obs:return 'no_reported_time'
    t=obs['reported']
    if not -10<=(t-sched).total_seconds()/60<=180:return 'delay_out_of_range'
    if obs['earliest']<max(t,sched):return 'awaiting_post_event_report'
    return 'eligible'
def label(ar,dp):return int((dp-ar).total_seconds()<300)
def resolve(pred,planned,last,bad,seen):
    out=[]
    for k,p in pred.items():
        r=dict(p,actual_proxy_label=None,outcome_observed_utc=None,reported_gap_minutes=None)
        statuses=[]
        obs=[]
        for role,name in ROLES.items():
            ident=(k[0],p[name+'_event_id'],role)
            cur=last.get(ident)
            status=judge(planned[ident],cur,bad.get(ident))
            statuses.append(status)
            obs.append(cur)
            r[role+'_state']=status
            r[role+'_n_reports']=seen[ident]
            r[role+'_reported_time']=cur['reported'].isoformat() if cur else None
            r[role+'_source_sha256']=cur['digest'] if cur else None
            r[role+'_receipt_utc']=cur['received'].isoformat() if cur else None
            r[role+'_earliest_clock_utc']=cur['earliest'].isoformat() if cur else None
        if int(p['planned_cancellation']):statuses.append('cancellation')
        r['state']=next((s for s in ('cancellation','conflicting_identity','malformed_report','no_reported_time','delay_out_of_range','awaiting_post_event_report') if s in statuses),'eligible')
        if r['state']=='eligible':
            a,d=obs
            r['reported_gap_minutes']=(d['reported']-a['reported']).total_seconds()/60
            r['actual_proxy_label']=label(a['reported'],d['reported'])
            observed=max(a['received'],d['received'])
            check(observed>T(r['cutoff_utc']),'outcome too early')
            r['outcome_observed_utc']=observed.isoformat()
        out.append(r)
    return out

def ratio(a,b):return a/b if b else None
def metrics(rows):
    eligible=[r for r in rows if r['state']=='eligible']
    truth=[r['actual_proxy_label'] for r in eligible]
    scores=[float(r['risk_score']) for r in eligible]
    flags=[int(r['predicted_positive']) for r in eligible]
    count=Counter(zip(truth,flags))
    tp,tn,fp,fn=count[1,1],count[0,0],count[0,1],count[1,0]
    n=len(eligible)
    def clusters(rs,leg):
        return len({(r['eva'],r[leg+'_event_id']) for r in rs})
    summary=dict(locked=len(rows),flags=sum(int(r['predicted_positive']) for r in rows),eligible=n,
        coverage=ratio(n,len(rows)),states=dict(Counter(r['state'] for r in rows)),evaluated_flags=sum(flags),
        arrivals=clusters(rows,'arrival'),departures=clusters(rows,'departure'),evaluated_arrivals=clusters(eligible,'arrival'),
        evaluated_departures=clusters(eligible,'departure'),positive=sum(truth) if n else None,
        tp=tp if n else None,tn=tn if n else None,fp=fp if n else None,fn=fn if n else None,
        precision=ratio(tp,tp+fp),recall=ratio(tp,tp+fn),f1=ratio(2*tp,2*tp+fp+fn),
        average_precision=None,roc_auc=None,shortest_gap_ap=None,shortest_gap_auc=None)
    if len(set(truth))==2:
        from sklearn.metrics import average_precision_score,roc_auc_score
        gap=[-float(r['scheduled_transfer_minutes']) for r in eligible]
        summary.update(average_precision=float(average_precision_score(truth,scores)),roc_auc=float(roc_auc_score(truth,scores)),
            shortest_gap_ap=float(average_precision_score(truth,gap)),shortest_gap_auc=float(roc_auc_score(truth,gap)))
    return summary

def analyse():
    lock,protocol=verify()
    closed,end=T(lock['closed_utc']),T(protocol['followup_end_berlin'])
    pred,planned=checked_inputs(lock,protocol)
    last,bad,seen,sources=gather(planned,closed,end)
    rows=resolve(pred,planned,last,bad,seen)
    bysite={eva:[r for r in rows if r['eva']==eva] for eva in PILOT}
    lead=[r['lead_minutes_at_lock'] for r in rows]
    final_sites=sorted({m['eva'] for m in sources if T(m['start'])>=end})
    finished=now()>=end+dt.timedelta(minutes=3) or len(final_sites)==len(PILOT)
    summary=dict(stage=('final' if len(final_sites)==len(PILOT) else 'closed_incomplete') if finished else 'interim',
        as_of_utc=max((m['received'] for m in sources),default=None),computed_utc=now().isoformat(),
        lock=lock,threshold=protocol['threshold'],followup_end_berlin=end.isoformat(),final_poll_sites=final_sites,
        first_departure=min(r['departure_planned_time'] for r in rows),last_departure=max(r['departure_planned_time'] for r in rows),
        lead_minutes_at_lock=[min(lead),max(lead)],all=metrics(rows),by_station={PILOT[k]:metrics(v) for k,v in bysite.items()},
        archive_hour_compatible=metrics([r for r in rows if int(r['archive_hour_compatible'])]),
        site_receipts={PILOT[k]:[m['received'] for m in sources if m['eva']==k] for k in bysite},
        timing_proxy='Reported departure minus reported arrival < 300 seconds. A DB update can still be an estimate.',
        passenger_effect=None,dispatched=False)
    return rows,summary,sources

def csvfile(path,rows,fields):
    with path.open('x',encoding='utf8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)
def persist(rows,summary,sources):
    folder=D/'reports'/T(summary['computed_utc']).strftime('%Y%m%dT%H%M%S%fZ')
    folder.mkdir(parents=True,exist_ok=False)
    csvfile(folder/'all_pairs.csv',rows,list(rows[0]))
    csvfile(folder/'evaluation.csv',[r for r in rows if r['state']=='eligible'],FIELDS)
    csvfile(folder/'sources.csv',sources,list(sources[0]))
    csvfile(folder/'departure_clusters.csv',[dict(eva=k[0],departure_event_id=k[1],**metrics([r for r in rows if (r['eva'],r['departure_event_id'])==k])) for k in sorted({(r['eva'],r['departure_event_id']) for r in rows})],['eva','departure_event_id']+list(summary['all']))
    summary['sha256']={f.name:sha(f.read_bytes()) for f in folder.glob('*.csv')}
    summary['code_sha256']={f.name:sha(f.read_bytes()) for f in D.glob('*.py')}
    with (folder/'summary.json').open('x',encoding='utf8') as f:json.dump(summary,f,ensure_ascii=False,indent=2,allow_nan=False)
    return folder
if __name__=='__main__':
    rows,summary,sources=analyse()
    print(persist(rows,summary,sources))
    print(summary['stage'],summary['all'])


