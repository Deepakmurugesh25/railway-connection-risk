"""Exploratory robustness checks. Created after initial feeds, before any eligible pair.
No change to the original cohort, primary comparisons, times, or exclusion rules."""
from evaluate import D,sha,json,csv,dt,T,now,check,metrics,csvfile
from collections import Counter
import math
REFS=('precision','recall','f1','average_precision','roc_auc','shortest_gap_ap','shortest_gap_auc')
def omit(observed,field):
    keys=sorted({(r['eva'],r[field]) for r in observed})
    es=[]
    for site,ident in keys:
        left=[r for r in observed if (r['eva'],r[field])!=(site,ident)]
        m=metrics(left)
        es.append(dict(omitted_eva=site,omitted_id=ident,remaining=len(left),positive=m['positive'],**{k:m[k] for k in REFS}))
    ranges={}
    for k in REFS:
        vals=[row[k] for row in es if row[k]!=None]
        ranges[k]=dict(defined=len(vals),runs=len(keys),low=min(vals,default=None),high=max(vals,default=None))
    return es,ranges
def audit():
    current=json.loads((D/'latest.json').read_text())
    folder=D/current['report']
    check(sha((folder/'summary.json').read_bytes())==current['summary_sha256'],'summary mismatch')
    s=json.loads((folder/'summary.json').read_text(encoding='utf8'))
    for f,h in s['sha256'].items():check(sha((folder/f).read_bytes())==h,'file hash mismatch')
    with (folder/'all_pairs.csv').open(encoding='utf8',newline='') as f:rows=list(csv.DictReader(f))
    for r in rows:r['actual_proxy_label']=None if r['actual_proxy_label']=='' else int(r['actual_proxy_label'])
    check(metrics(rows)==s['all'],'mismatched analysis')
    observed=[r for r in rows if r['state']=='eligible']
    audit=dict(phase25_summary_sha256=current['summary_sha256'],created_utc=now().isoformat(),analysis_sha256=sha((D/'supplement.py').read_bytes()),
      stage=s['stage'],details='Leaving out one observed stop at a time assesses sensitivity to shared trains. Ranges are descriptive and have no confidence level. Undefined metrics are counted separately.',
      with_alert=metrics([r for r in rows if int(r['predicted_positive'])]),
      without_alert=metrics([r for r in rows if not int(r['predicted_positive'])]))
    audit['receipt_to_lock_seconds']=[op((T(s['lock']['closed_utc'])-T(r['latest_feature_received_utc'])).total_seconds() for r in rows) for op in (min,max)]
    for field in ['arrival_event_id','departure_event_id']:
        es,ranges=omit(observed,field)
        audit['leave_one_out_'+field]=ranges
        if es:csvfile(folder/('omit_'+field+'.csv'),es,list(es[0]))
    with (folder/'supplement.json').open('x',encoding='utf8') as f:json.dump(audit,f,ensure_ascii=False,indent=2,allow_nan=False)
    print(folder/'supplement.json')
if __name__=='__main__':audit()

