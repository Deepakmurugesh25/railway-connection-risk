"""Lock one exploratory, pre-event shadow batch. Real scheduled features only."""
from context import *
import subprocess,math,os
import pandas as pd
ROOT=D.parent
KIT=ROOT/"continuation"/"Phase 25 - Live Operational Validation"
SCORER=KIT/'04_PYTHON'/'05_score_frozen_candidates.py'
REG=ROOT/'RESULTS'/'ml_model_registry.json'
SPEC=json.loads(REG.read_text(encoding='utf-8-sig'))['models']['C_upstream_schedule__Random_Forest']
MODEL=ROOT/SPEC['model_file']
FEATURES=SPEC['numeric_features']+SPEC['categorical_features']
END_REPORT=stamp('2612181445')
def locked(name,obj):
    with (D/name).open('x',encoding='utf8') as f:json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False)
def main():
    if (D/'predictions.csv').exists() or (D/'protocol.json').exists():raise RuntimeError('One batch only. Original evidence protected.')
    saved=json.loads((ROOT/'SUBMISSION_SUPPORT_2026-12-17'/'phase25_27_execution_manifest_2026-12-17.json').read_text(encoding='utf-8-sig'))['sha256']
    hashes={}
    for k,f in [('model_registry',REG),('frozen_model',MODEL),('frozen_model_scorer',SCORER)]:
        hashes[k]=sha(f.read_bytes())
        assert hashes[k]==saved[k].lower(),k
    assert len(set(FEATURES))==len(FEATURES)==15
    assert len([1 for m,r in captures('plan') if m['eva'] in PILOT and m['hour'][-2:] in ['12','13','14']])==9
    assert not list(captures('fchg'))
    data=events()
    arows=arrivals(data)
    protocol=dict(created_utc=now().isoformat(),scope='One exploratory shadow batch on public DB IRIS. No dispatch. No passenger outcome or field effectiveness claim.',
        window_berlin_half_open=[BEGIN.isoformat(),END.isoformat()],planned_sites=PILOT,region_types=sorted(TRAINS),scheduled_gap_minutes_inclusive=[5,60],
        design='All matching regional stop pairs with distinct train IDs, same EVA. One batch logged at least 15 min before scheduled incoming arrival. Timetable-only inputs. Exclude unknown planned platforms, incomplete paths, ambiguous mappings and unmatched expected stops. No SBH to S conversion. Use historical XML name set, exact previous trip ID, sequence and stop end. No upstream match on a complete path means unavailable as in training.',
        availability='Primary uses actual complete schedule receipts. Also flag compatibility with the archived plan-hour release convention for sensitivity. No outcome-based changes to eligibility, scores or threshold.',
        timing_outcome='Independent latest non-null arrival and departure ct in captured fchg after logging, matched by EVA, full stop ID and role. Require request start, receipt and server date at/after both the respective planned and reported time. Exclude any cancellation, contradictory identity, missing data or delay outside [-10,180] minutes. Positive if departure minus arrival <300 seconds. A reported-time proxy may still be a forecast. Never substitute scheduled or unreported times.',
        followup='Store a baseline fchg after predictions and later complete changes at 13:23, 13:27, 13:45, 14:05, 14:25 and 14:45 Berlin plus a final poll (3 min collection grace). Include every recorded update and distinguish latest available interim results from complete follow-up. Late and missing reports stay missing.',
        measures='Coverage and reasons for exclusions, lead times, confusion counts, precision, recall and F1 where defined. AP and ROC AUC only with both labels. Report station and departure clusters, historical schedule-compatible subset, and a simple shortest scheduled transfer ranking. One-hour pilot, no superiority/significance or rollout claims.',
        followup_end_berlin=END_REPORT.isoformat(),features=FEATURES,threshold=SPEC['threshold'],hashes=hashes,plan_hashes={m['url']:m['sha256'] for m,r in captures('plan')},
        source='https://iris.noncd.db.de/iris-tts/timetable/',author='DB IRIS Timetables',adapter_sha256={f.name:sha(f.read_bytes()) for f in [D/'capture.py',D/'context.py',Path(__file__)]})
    rows=[]
    excluded=[]
    for a in arows:
        at=a['ar']
        status,eva,gap=nearest(a)
        u=data.get((eva,a['trip']+'-'+str(a['seq']-gap))) if eva else None
        for d in data.values():
            if d['eva']!=a['eva'] or not d['dp'] or d['trip']==a['trip']:continue
            dep=d['dp']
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
            elif cutoff<now()+dt.timedelta(seconds=15):reason='late'
            if reason:
                excluded.append(dict(row,reason=reason))
                continue
            src=[a,d]+([u] if u else [])
            latest=max(dt.datetime.fromisoformat(r['received']) for r in src)
            assert latest<=cutoff
            h=at.hour
            row.update(latest_feature_received_utc=latest.isoformat(),scheduled_transfer_minutes=dur,arrival_hour=h,departure_hour=dep.hour,day_of_week=at.weekday(),is_weekend=int(at.weekday()>=5),is_peak_hour=int(7<=h<=9 or 16<=h<=18),hour_sin=math.sin(2*math.pi*h/24),hour_cos=math.cos(2*math.pi*h/24),upstream_available=int(u is not None),upstream_sequence_gap=gap,upstream_scheduled_travel_minutes=(at-(u['dp'] or u['ar'])).total_seconds()/60 if u else None,upstream_eva=eva,upstream_event_id=u['id'] if u else '',u_sha=u['source'] if u else '',arrival_train_type=a['kind'],departure_train_type=d['kind'],platform_group='Same' if pa==pdp else 'Different',archive_hour_compatible=int(all((r['ar'] or r['dp']).replace(minute=0)<=cutoff for r in src)),planned_cancellation=int(a['a'].get('ps')=='c' or d['d'].get('ps')=='c'))
            row['features_sha256']=sha(json.dumps({k:row[k] for k in FEATURES},sort_keys=True,allow_nan=False).encode())
            rows.append(row)
    assert rows and len(set((a['eva'],a['arrival_event_id'],a['departure_event_id']) for a in rows))==len(rows)
    print('candidates',len(rows),'excluded',len(excluded),Counter(x['station'] for x in rows),flush=True)
    locked('protocol.json',protocol)
    locked('exclusions.json',excluded)
    path=D/'inputs.csv'
    pd.DataFrame(rows).to_csv(path,index=False,mode='x')
    subprocess.run([sys.executable,str(SCORER),'--research-root',str(ROOT),'--input',str(path),'--output',str(D/'predictions.csv'),'--mode','live_shadow'],check=True)
    committed=now()
    assert committed<=min(dt.datetime.fromisoformat(r['prediction_time']) for r in rows)
    files=['protocol.json','inputs.csv','exclusions.json','predictions.csv']
    locked('predictions_lock.json',dict(closed_utc=committed.isoformat(),sha256={p:sha((D/p).read_bytes()) for p in files}))
if __name__=='__main__':main()
