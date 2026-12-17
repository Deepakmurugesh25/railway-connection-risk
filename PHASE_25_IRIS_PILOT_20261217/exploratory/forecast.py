"""Separate later exploratory batch, initiated after inspecting early primary outcomes.
Uses only existing local schedule files and the 19:51 Berlin change snapshot.
Run from the pilot directory. Does not write any files in the original pilot."""
import sys, pathlib
HERE=pathlib.Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from watch import verify
lock,initial=verify()
from lock_predictions import *
import csv
def save(f,data):
    with (HERE/f).open('x',encoding='utf8') as fp:json.dump(data,fp,ensure_ascii=False,indent=2,allow_nan=False)
def main():
    if (HERE/'design.json').exists():raise RuntimeError('No repeats')
    for key,path in [('model_registry',REG),('frozen_model',MODEL),('frozen_model_scorer',SCORER)]:
        assert sha(path.read_bytes())==initial['hashes'][key]
    assert initial['features']==FEATURES and len(FEATURES)==15
    lo=stamp('2612172012')
    end=stamp('2612172100')
    before=lo-dt.timedelta(minutes=15)
    assert now()<before-dt.timedelta(seconds=15)
    save('design.json',dict(created_utc=now().isoformat(),role='Additional exploratory forecast check after inspecting interim outcomes from a different cohort. No pooling. Services and stations can overlap.',
        times_berlin='Scheduled arrival [20:12,21:00), departure before 21:00, same calendar day. Latest common decision deadline 19:57. Station changes captured 19:51:00 to 19:51:59. Stop follow-up at original 21:21 check plus three minute grace.',
        cohort='All available new pairs across the same three sites with the original category, path, platform, duration, train identity and cutoff rules. Later-than-20:59 planned departures are out of scope. Never change primary scores.',
        model='Frozen original Random Forest with the original 15 features and registry threshold. No current delay input.',
        benchmark='Separate change-time rule. Flag if and only if both reported times are present at 19:51 and departure minus arrival is under five minutes. Abstain on missing, conflicting, cancelled or invalid timestamps. No scheduled fallback.',
        outcome='Use the original primary post-event rule and all captured cancellation evidence since the beginning of collection. Require post-secondary-forecast receipts for either eligible role. Compare counts on observed rows and paired coverage. No claims of independent validation, screening superiority or passenger benefit.',
        code=sha(Path(__file__).read_bytes()),primary_protocol=lock['sha256']['protocol.json'],threshold=SPEC['threshold']))
    data=events()
    updates={};sources={}
    for m,root in captures('fchg'):
        received=dt.datetime.fromisoformat(m['received'])
        if not stamp('2612171951')<=received<stamp('2612171952'):continue
        eva=m['eva']
        assert eva not in sources and int(root.get('eva'))==int(eva) and m['station']==PILOT[eva]
        assert max(dt.datetime.fromisoformat(m[f]) for f in ('start','received','server_date'))<now()
        sources[eva]=m
        for st in root.findall('s'):
            for c in st:
                if c.tag not in ('ar','dp'):continue
                k=eva,st.get('id'),c.tag
                if k in updates or c.get('cs')=='c' or c.get('ps')=='c' or c.get('clt'):updates[k]=None
                else:updates[k]=stamp(c.get('ct'))
    assert set(sources)==set(PILOT)
    save('benchmark_sources.json',sources)
    rows=[];excluded=[]
    for a in data.values():
        at=a['ar']
        if not at or a['eva'] not in PILOT or not lo<=at<end:continue
        status,eva,gap=nearest(a)
        u=data.get((eva,a['trip']+'-'+str(a['seq']-gap))) if eva else None
        for d in data.values():
            dep=d['dp']
            if d['eva']!=a['eva'] or not dep or dep>=end or d['trip']==a['trip']:continue
            dur=(dep-at).total_seconds()/60
            if not 5<=dur<=60:continue
            cutoff=at-dt.timedelta(minutes=15)
            pa=a['a'].get('pp','').strip()
            pdp=d['d'].get('pp','').strip()
            row=dict(eva=a['eva'],station=a['station'],arrival_event_id=a['id'],departure_event_id=d['id'],arrival_trip_id=a['trip'],departure_trip_id=d['trip'],arrival_number=a['num'],departure_number=d['num'],arrival_planned_time=at.isoformat(),departure_planned_time=dep.isoformat(),arrival_platform=pa,departure_platform=pdp,scheduled_arrival_utc=at.astimezone(UTC).isoformat(),prediction_time=cutoff.isoformat(),a_sha=a['source'],d_sha=d['source'],upstream_status=status)
            reason=None
            if status not in ['none_in_archive','expected']:reason=status
            elif status=='expected' and not u:reason='upstream_missing'
            elif u and not ((u['ar'] or u['dp'])<=(u['dp'] or u['ar'])<=at):reason='upstream_chronology'
            elif not pa or not pdp:reason='missing_platform'
            if reason:
                excluded.append(dict(row,reason=reason))
                continue
            src=[a,d]+([u] if u else [])
            latest=max(dt.datetime.fromisoformat(r['received']) for r in src)
            assert latest<=now()<cutoff
            h=at.hour
            row.update(latest_feature_received_utc=latest.isoformat(),scheduled_transfer_minutes=dur,arrival_hour=h,departure_hour=dep.hour,day_of_week=at.weekday(),is_weekend=int(at.weekday()>=5),is_peak_hour=int(7<=h<=9 or 16<=h<=18),hour_sin=math.sin(2*math.pi*h/24),hour_cos=math.cos(2*math.pi*h/24),upstream_available=int(u is not None),upstream_sequence_gap=gap,upstream_scheduled_travel_minutes=(at-(u['dp'] or u['ar'])).total_seconds()/60 if u else None,upstream_eva=eva,upstream_event_id=u['id'] if u else '',u_sha=u['source'] if u else '',arrival_train_type=a['kind'],departure_train_type=d['kind'],platform_group='Same' if pa==pdp else 'Different',archive_hour_compatible=int(all((r['ar'] or r['dp']).replace(minute=0)<=cutoff for r in src)),planned_cancellation=int(a['a'].get('ps')=='c' or d['d'].get('ps')=='c'))
            row['features_sha256']=sha(json.dumps({k:row[k] for k in FEATURES},sort_keys=True,allow_nan=False).encode())
            t1=updates.get((a['eva'],a['id'],'ar'));t2=updates.get((a['eva'],d['id'],'dp'))
            row.update(benchmark_receipt=sources[a['eva']]['received'],benchmark_ar=t1.isoformat() if t1 else '',benchmark_dp=t2.isoformat() if t2 else '',benchmark_flag=int((t2-t1).total_seconds()<300) if (t1 and t2 and not row['planned_cancellation'] and -10<=(t1-at).total_seconds()/60<=180 and -10<=(t2-dep).total_seconds()/60<=180) else '')
            rows.append(row)
    assert rows
    with (D/'predictions.csv').open(encoding='utf8') as f:other=list(csv.DictReader(f))
    def keys(rr):return {(r['eva'],r['arrival_event_id'],r['departure_event_id']) for r in rr}
    assert not keys(rows)&keys(other) and len(rows)==len(keys(rows))
    save('screened_out.json',excluded)
    path=HERE/'new_inputs.csv'
    pd.DataFrame(rows).to_csv(path,index=False,mode='x')
    subprocess.run([sys.executable,str(SCORER),'--research-root',str(ROOT),'--input',str(path),'--output',str(HERE/'new_predictions.csv'),'--mode','live_shadow'],check=True)
    closed=now()
    assert closed<=before
    files=['design.json','new_inputs.csv','new_predictions.csv','screened_out.json','benchmark_sources.json','forecast.py']
    save('new_lock.json',dict(closed_utc=closed.isoformat(),sha256={p:sha((HERE/p).read_bytes()) for p in files}))
    print(closed,'pairs',len(rows),'excluded',len(excluded),Counter(x['station'] for x in rows),Counter(x['benchmark_flag'] for x in rows))
if __name__=='__main__':main()

