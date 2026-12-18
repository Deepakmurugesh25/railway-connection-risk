"""Independent DuckDB checks of the pandas extension. No model fitting."""
import duckdb as db,sys,json,hashlib
from pathlib import Path
import pandas as pd
root=Path(sys.argv[1]).resolve()
out=Path(sys.argv[2]).resolve()
def sql(s):return db.sql(s)
def contents(s):return sql(s).fetchall()
for rel,expected in json.loads((out/'inputs.json').read_text()).items():
    with (root/rel).open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==expected
def reg(name,path):
    db.read_parquet(str(root/path)).create_view(name)
reg('p','PHASE_21C_TEMPORAL_VALIDATION/february_predictions.parquet')
reg('f','PHASE_21B_FEBRUARY_PREPROCESSING/PROCESSED_DATASETS/passenger_connections.parquet')
reg('e','PHASE_21B_FEBRUARY_PREPROCESSING/PROCESSED_DATASETS/train_event_outcomes.parquet')
reg('x','PHASE_22A_STATION_CONNECTIONS/eligible_station_connections.parquet')
db.execute("""create temp table pairs as with base as (
select f.*, len(list_intersect(a.arrival_planned_path,b.departure_planned_path))=0 as separate,
date_diff('second', f.final_reported_arrival,f.final_reported_departure) as seconds,
date_diff('second',f.arrival_planned_time,f.departure_planned_time)<=900 as trigger_hold,
b.departure_planned_path as path
from f join p using(eva,arrival_event_id,departure_event_id)
join e a on f.eva=a.eva and f.arrival_event_id=a.id
join e b on f.eva=b.eva and f.departure_event_id=b.id
where p.model_name='C_upstream_schedule__Random_Forest')
select *, bool_or(trigger_hold) over g as held, bool_or(trigger_hold and separate) over g as screened,
seconds>=60 and seconds<300 as eligible from base
window g as (partition by eva,departure_event_id)""")
assert contents("select count(*),sum((seconds<300)::int),sum((eligible and held)::int),sum((eligible and held and separate)::int),sum((eligible and screened)::int),sum((eligible and screened and separate)::int) from pairs")==[(70898,6624,3209,2180,2974,2170)]
station=contents("select station_name,count(*),sum(held::int),sum(screened::int) from (select distinct station_name,eva,departure_event_id,held,screened from pairs) group by 1 order by 1")
assert [list(r[1:]) for r in station]==[[322,217,186],[8366,8180,7594],[2080,1485,1349]],station
sub=contents("""with t as (select p.eva,p.arrival_event_id,p.departure_event_id,p.final_reported_departure,
min(e.departure_planned_time) as nxt
from pairs p join e on e.eva=p.eva and e.train_type=p.departure_train_type
and e.departure_line_number=p.departure_line_number and e.departure_planned_path=p.path
and e.departure_planned_time>p.departure_planned_time
and e.departure_planned_time<=p.departure_planned_time+interval 3 hour
and e.departure_planned_time>=p.final_reported_arrival+interval 5 minute
and regexp_replace(e.id,'-[0-9]+$','') not in (p.arrival_trip_id,p.departure_trip_id)
and not coalesce(e.departure_cancellation_seen,false) and coalesce(e.departure_planned_status,'')!='c'
where p.held and p.eligible group by all)
select count(*),median(date_diff('second',final_reported_departure,nxt)/60-4) from t""")
assert sub==[(2861,56)],sub
for name,n,extra in [('pairs',531,9),('x',6452,1482)]:
    query=f"""select count(*),sum(({'a.held and a.seconds between 60 and 299' if name=='pairs' else 'a.reported_transfer_minutes>=5 and a.reported_transfer_minutes<9'})::int)
    from {name} a where exists(select 1 from pairs h where h.held and a.arrival_trip_id=h.departure_trip_id
    and h.eva<>a.eva and cast(regexp_extract(h.departure_event_id,'([0-9]+)$',1) as int)<cast(regexp_extract(a.arrival_event_id,'([0-9]+)$',1) as int)
    and h.departure_planned_time<a.arrival_planned_time and h.final_reported_departure<=a.final_reported_arrival)"""
    assert contents(query)==[(n,extra)],contents(query)
assert pd.read_csv(out/'screen.csv').iloc[0]['minutes']==36516
assert pd.read_csv(out/'availability.csv').iloc[0]['matched']==2861
assert json.loads((out/'field.json').read_text())['outcomes']==0
print('PASS: input hashes, February cohort, eligibility, original and revised triggers by site, alternative timing, local and external exposure, field status.')

