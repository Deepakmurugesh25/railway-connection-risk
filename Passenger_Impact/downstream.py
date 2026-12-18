"""Subsequent monitored arrivals on a held train, outside the three target stations."""
from pathlib import Path
import pandas as pd,numpy as np,hashlib
def external(root,de,out):
    x=root/'PHASE_22A_STATION_CONNECTIONS/eligible_station_connections.parquet'
    with x.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()=='89360091ddc4826633782af797f15b7582a3e66649cf0720b470f7d886042191'
    f=pd.read_parquet(x,columns='station_name eva arrival_event_id departure_event_id arrival_trip_id arrival_planned_time final_reported_arrival reported_transfer_minutes missed_connection'.split())
    assert len(f)==562207 and (f.reported_transfer_minutes.lt(5)==f.missed_connection).all()
    # Restrict to subsequent additional stations served by the same train.
    # An arrival might have several upstream holds. Select the most recent.
    h=de.loc[de.held,['station_name','departure_trip_id','departure_event_id','departure_planned_time','final_reported_departure']].rename(columns={'departure_trip_id':'arrival_trip_id','station_name':'upstream','departure_event_id':'earlier_hold'})
    b=f.merge(h,on='arrival_trip_id')
    seq=lambda s:s.str.rsplit('-',n=1).str[-1].astype(int)
    b=b[(seq(b.earlier_hold)<seq(b.arrival_event_id)) & (b.departure_planned_time<b.arrival_planned_time) & (b.final_reported_departure<=b.final_reported_arrival)]
    b=b.sort_values('departure_planned_time').drop_duplicates(['eva','arrival_event_id','departure_event_id'],keep='last')
    for carry in range(5):b['new_short_'+str(carry)]=((b.reported_transfer_minutes>=5)&(b.reported_transfer_minutes<5+carry)).astype(int)
    b.to_csv(out/'external_exposures.csv',index=False)
    rows=[]
    for site,v in [('All additional',b)]+[(s,b[b.station_name==s]) for s in sorted(f.station_name.unique())]:
        rows.append([site,len(v),len(v[['eva','arrival_event_id']].drop_duplicates()),v.missed_connection.sum(),*[v['new_short_'+str(j)].sum() for j in range(5)]])
    stats=pd.DataFrame(rows,columns='site pairs arrivals baseline_short extra_0 extra_1 extra_2 extra_3 extra_4'.split())
    print(stats.to_string(index=False))
    stats.to_csv(out/'external_stress.csv',index=False)

