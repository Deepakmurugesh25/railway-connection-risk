"""Reconstruct the dated regional timetable comparison. No passenger records."""
from pathlib import Path
import pandas as pd, zipfile, json, hashlib, sys
from xml.etree import ElementTree as ET
def case(root,out):
    base=root/'PHASE_25_IRIS_PILOT_20261217'
    a=pd.read_csv(base/'exploratory/followup.csv')
    a=a[a.state.eq('eligible') & a.actual_proxy_label.eq(1)]
    assert len(a)==1
    r=a.iloc[0]
    assert (r.arrival_number,r.departure_number)==(83480,82833)
    assert r.reported_gap_minutes==1 and r.predicted_positive==1
    for role,ident in [('ar',r.arrival_event_id),('dp',r.departure_event_id)]:
        digest=r[role+'_source_sha256']
        xml,=[f for f in (base/'original_xml').glob('fchg_8000152*.xml') if hashlib.sha256(f.read_bytes()).hexdigest()==digest]
        assert ET.parse(xml).find(f"s[@id='{ident}']/{role}").get('ct')==pd.Timestamp(r[role+'_reported_time']).strftime('%y%m%d%H%M')
    z=zipfile.ZipFile(next((root/'data/auxiliary').glob('*no_contacts.zip')))
    def read(name):return pd.read_csv(z.open(name+'.txt'),dtype=str,keep_default_na=False)
    cal=read('calendar')
    day='20261217'
    exc=read('calendar_dates').query('date==@day')
    active=(set(cal.query('start_date<=@day<=end_date and thursday=="1"').service_id)|set(exc[exc.exception_type=='1'].service_id))-set(exc[exc.exception_type=='2'].service_id)
    trips=read('trips')
    trips=trips[trips.service_id.isin(active)].merge(read('routes'),on='route_id',validate='m:1')
    stops=read('stops')
    times=read('stop_times').merge(trips[['trip_id','route_short_name']],on='trip_id',validate='m:1').merge(stops[['stop_id','stop_name']],on='stop_id',validate='m:1')
    times['seq']=times.stop_sequence.astype(int)
    start=times[(times.stop_name=='Hannover Hbf') & (times.pickup_type.isin(['0','']))]
    dest=times[(times.stop_name=='Göttingen') & (times.drop_off_type.isin(['0','']))]
    pairs=start.merge(dest,on='trip_id',suffixes=('_from','_to'))
    pairs=pairs[pairs.seq_from.lt(pairs.seq_to)].copy()
    pairs['minute']=pd.to_timedelta(pairs.departure_time_from).dt.total_seconds()/60
    pairs=pairs[pairs.minute.between(1224,1404)].sort_values('minute')
    print(pairs[['trip_id','route_short_name_from','departure_time_from','arrival_time_to']].to_string(index=False))
    assert len(pairs[pairs.minute.eq(1224)])==1 and len(pairs)>1
    original=pairs.iloc[0]
    alt=pairs[pairs.minute.ge(1228)].iloc[0]
    assert original.route_short_name_from.replace(' ','')=='RE2'
    pairs[['trip_id','route_short_name_from','departure_time_from','arrival_time_to']].to_csv(out/'direct_services.csv',index=False)
    def path(row):
        return list(times[times.trip_id.eq(row.trip_id)&times.seq.between(row.seq_from,row.seq_to)].sort_values('seq').stop_name)
    inbound=times[(times.stop_name=='Hannover Hbf') & (times.arrival_time=='20:12:00') & (times.route_short_name=='RE10')]
    assert len(inbound)==1
    before=times[(times.trip_id==inbound.iloc[0].trip_id)&(times.seq<inbound.iloc[0].seq)&times.drop_off_type.isin(['0',''])]
    after=times[(times.trip_id==original.trip_id)&(times.seq>original.seq_from)&times.pickup_type.isin(['0',''])]
    common=before.merge(after,on='stop_name',suffixes=('_in','_out'))
    assert list(common.stop_name)==['Sarstedt']
    assert (common.iloc[0].arrival_time_in,common.iloc[0].departure_time_out)==('19:55:00','20:35:00')
    common[['stop_name','trip_id_in','arrival_time_in','trip_id_out','departure_time_out']].to_csv(out/'earlier_interchange.csv',index=False)
    obj=dict(assumption='Göttingen as illustrative destination only. Regional services scheduled on 17 December 2026.',arrival_report=r.ar_reported_time,departure_report=r.dp_reported_time,held_departure='20:28',first_alternative=alt.departure_time_from,conditional_departure_difference_min=float(alt.minute-1228),original_path=path(original),alternative_path=path(alt),scheduled_arrival_difference_min=(pd.Timedelta(alt.arrival_time_to)-pd.Timedelta(original.arrival_time_to)).total_seconds()/60)
    (out/'hannover.json').write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')
if __name__=='__main__':case(Path(sys.argv[1]),Path(sys.argv[2]))
