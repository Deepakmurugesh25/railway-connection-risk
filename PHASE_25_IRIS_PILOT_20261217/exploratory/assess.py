"""Separate later exploratory experiment. The only data source is the captured IRIS evidence."""
import sys,pathlib
HERE=pathlib.Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from evaluate import *
def result():
    lock,protocol=verify()
    check(sha((HERE/'new_lock.json').read_bytes())=='d83d26b4a3008ba7488cb672ab8d18e9af3bd1163ad69573c933e011aaccacb8','secondary lock mismatch')
    info=json.loads((HERE/'new_lock.json').read_text())
    for name,h in info['sha256'].items():check(sha((HERE/name).read_bytes())==h,'forecast digest')
    new=readcsv(HERE/'new_predictions.csv')
    x=readcsv(HERE/'new_inputs.csv')
    end=T(protocol['followup_end_berlin'])
    original,oldplan=checked_inputs(lock,protocol)
    check(x.keys()==new.keys() and not set(original).intersection(x),'cohort overlap')
    close=T(info['closed_utc'])
    planned={}
    for k,r in new.items():
        inp=x[k]
        check(r['model_sha256']==protocol['hashes']['frozen_model'] and float(r['classification_threshold'])==protocol['threshold'],'different model')
        check(int(r['predicted_positive'])==int(float(r['risk_score'])>=protocol['threshold']),'flag mismatch')
        check(max(T(inp['benchmark_receipt']),T(r['latest_feature_received_utc']))<=T(r['prediction_logged_utc'])<=close<=T(r['cutoff_utc']),'time')
        check((T(r['scheduled_arrival_utc'])-T(r['cutoff_utc'])).total_seconds()==900,'cutoff')
        r.update({f:inp[f] for f in ('station','planned_cancellation','benchmark_ar','benchmark_dp','benchmark_flag','benchmark_receipt','scheduled_transfer_minutes','arrival_number','departure_number')})
        for role,name in ROLES.items():
            ident=(k[0],r[name+'_event_id'],role)
            sched=T(r[name+'_planned_time'])
            check(planned.setdefault(ident,sched)==sched==T(inp[name+'_planned_time']),'identity')
    last,bad,seen,sources=gather(planned,T(lock['closed_utc']),end)
    rows=resolve(new,planned,last,bad,seen)
    for r in rows:
        if r['state']=='eligible':
            check(min(T(r[f]) for f in ['ar_earliest_clock_utc','dp_earliest_clock_utc'])>close,'pre-event use')
    def counts(rr,col):
        valid=[r for r in rr if r['state']=='eligible']
        c=Counter((r['actual_proxy_label'],int(r[col])) for r in valid)
        tp,tn,fp,fn=c[1,1],c[0,0],c[0,1],c[1,0]
        if not valid:tp=tn=fp=fn=None
        return dict(decisions=len(rr),flagged=sum(int(r[col]) for r in rr),evaluated=len(valid),tp=tp,tn=tn,fp=fp,fn=fn)
    paired=[r for r in rows if r['benchmark_flag']!='']
    final_sites=sorted({m['eva'] for m in sources if T(m['start'])>=end})
    stage='final' if len(final_sites)==len(PILOT) else ('closed_incomplete' if now()>=end+dt.timedelta(minutes=3) else 'interim')
    s=dict(stage=stage,computed_utc=now().isoformat(),lock_utc=info['closed_utc'],latest_utc=sources[-1]['received'],overall=metrics(rows),
        by_station={v:metrics([r for r in rows if r['eva']==k]) for k,v in PILOT.items()},
        paired_rf=counts(paired,'predicted_positive'),paired_feed=counts(paired,'benchmark_flag'),feed_abstained=len(rows)-len(paired),
        event_overlap_with_original=len(planned.keys() & oldplan.keys()),scope='Secondary exploratory only. Initiated after interim primary results. Preserve separate samples. No passenger outcome.',
        analyst_script_sha256=sha(pathlib.Path(__file__).read_bytes()))
    print(json.dumps(s,indent=2,ensure_ascii=False))
    if stage!='interim':
        csvfile(HERE/'followup.csv',rows,list(rows[0]))
        with (HERE/'result.json').open('x',encoding='utf8') as f:json.dump(s,f,ensure_ascii=False,indent=2)
if __name__=='__main__':result()

