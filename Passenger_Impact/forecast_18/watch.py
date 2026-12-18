"""Finite public IRIS follow-up, 18 Dec 2026 only. No account access or dispatch."""
import os, json, time, datetime as dt, hashlib
from pathlib import Path
import os
D=Path(os.environ.get("IRIS_18_ARCHIVE",Path(__file__).resolve().parent)).resolve()
LOCK='bda3f154e9e32081b02758e8732dfcc1a65fadd5edddefceeda757fe1edff6bd'
def verify():
    def checked(f,h):
        b=(D/f).read_bytes()
        if hashlib.sha256(b).hexdigest()!=h:raise RuntimeError('Integrity check failed on '+f)
        return b
    lock=json.loads(checked('predictions_lock.json',LOCK))
    files={f:checked(f,h) for f,h in lock['sha256'].items()}
    protocol=json.loads(files['protocol.json'])
    for f,h in protocol['adapter_sha256'].items():checked(f,h)
    return lock,protocol
def listen():
    _,p=verify()
    from capture import batch, PILOT, now, RAW, B
    end=dt.datetime.fromisoformat(p['followup_end_berlin'])
    slots=[end-dt.timedelta(minutes=i) for i in (82,78,60,40,20,0)]
    assert slots[0].astimezone(B).strftime('%Y%m%d %H:%M')=='20261218 13:23'
    assert end.astimezone(B).strftime('%Y%m%d %H:%M')=='20261218 14:45'
    assert list(PILOT)==list(p['planned_sites'])
    if now()>end+dt.timedelta(minutes=2):raise SystemExit('Follow-up closed.')
    log=D/'collection_log'
    log.mkdir(exist_ok=True)
    def write(label,**kw):
        info=dict(pid=os.getpid(),written_utc=now().isoformat(),**kw)
        with (log/(label+'.json')).open('x',encoding='utf8') as f:json.dump(info,f,indent=2)
        print(label,info,flush=True)
    write('start_'+str(os.getpid()),slots_berlin=[s.isoformat() for s in slots])
    for s in slots:
        while (wait:=(s-now()).total_seconds())>0:time.sleep(min(20,wait))
        if (now()-s).total_seconds()>120:continue
        verify()
        label=s.strftime('%H%M')
        try:write(label+'_started',slot_berlin=s.isoformat())
        except FileExistsError:continue
        before=set(RAW.glob('fchg_*.json'))
        batch([(e,None) for e in PILOT])
        added=sorted(f.name for f in set(RAW.glob('fchg_*.json'))-before)
        import evaluate
        evaluate.persist(*evaluate.analyse())
        write(label+'_ended',slot_berlin=s.isoformat(),captures=added)
    write('end_'+str(os.getpid()),last_slot_berlin=end.isoformat())
if __name__=='__main__':listen()

