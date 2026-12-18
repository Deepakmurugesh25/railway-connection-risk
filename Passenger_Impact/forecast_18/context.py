from capture import *
import duckdb
from collections import defaultdict, Counter
mapping=defaultdict(set)
for eva,name in duckdb.sql("SELECT DISTINCT eva,xml_station_name FROM '../PROCESSED_DATASETS/regional_planned_events.parquet'").fetchall():
    mapping[name].add(eva)
def stamp(s):
    if not s:return None
    d=dt.datetime.strptime(s,'%y%m%d%H%M').replace(tzinfo=B)
    assert d.utcoffset()==dt.timedelta(hours=1)
    return d
def events():
    data={}
    for m,root in sorted(captures('plan'),key=lambda a:a[0]['received']):
        eva=m['eva']
        assert eva in mapping[m['station']],(m['station'],eva)
        for s in root.findall('s'):
            t=s.find('tl')
            if t is None or t.get('c') not in TRAINS:continue
            i=s.get('id')
            trip,seq=i.rsplit('-',1)
            a,d=[node.attrib if node is not None else {} for node in [s.find('ar'),s.find('dp')]]
            row=dict(eva=eva,id=i,station=m['station'],trip=trip,seq=int(seq),a=a,d=d,kind=t.get('c'),num=t.get('n'),ar=stamp(a.get('pt')),dp=stamp(d.get('pt')),received=m['received'],source=m['sha256'])
            data.setdefault((eva,i),row)
    return data
def nearest(row):
    path=(row['a'].get('ppth') or '').split('|') if row['a'].get('ppth') else []
    if len(path)!=row['seq']-1:return 'path_incomplete',None,None
    for gap,name in enumerate(reversed(path),1):
        keys=mapping.get(name,set())-{row['eva']}
        if len(keys)>1:return 'ambiguous',None,None
        if keys:return 'expected',next(iter(keys)),gap
    return 'none_in_archive',None,None
BEGIN=stamp('2612181315')
END=stamp('2612181325')
def arrivals(data):
    return [r for r in data.values() if r['eva'] in PILOT and r['ar'] and BEGIN<=r['ar']<END]
if __name__=='__main__':
    data=events()
    jobs=set()
    for r in arrivals(data):
        status,eva,gap=nearest(r)
        print(r['station'],r['kind'],r['num'],r['ar'].time(),status,eva,gap)
        if eva and (eva,r['trip']+'-'+str(r['seq']-gap)) not in data:
            hour=stamp(r['trip'].rsplit('-',1)[1]).hour
            for h in range(hour,r['ar'].hour+1):
                jobs.add((eva,'261218/'+str(h).zfill(2)))
    print('context',len(jobs))
    (D/'upstream_requests.json').write_text(json.dumps(sorted(jobs),indent=2))

