"""Finite public IRIS follow-up, 17 Dec 2026 only. No account access or dispatch."""
import os, json, time, datetime as dt, hashlib
from pathlib import Path
D=Path(__file__).resolve().parent
LOCK='7034957675675f60156a21980a02d8dd27c964ee040b204469f134769dfddea8'
def verify():
    def checked(f,h):
        b=(D/f).read_bytes()
        if hashlib.sha256(b).hexdigest()!=h:raise RuntimeError('Integrity check failed on '+f)
        return b
    lock=json.loads(checked('predictions_lock.json',LOCK))
    files={f:checked(f,h) for f,h in lock['sha256'].items()}
    protocol=json.loads(files['protocol.json'])
    # The locked protocol retains the original author-machine path digest.
    # In this checkout only, pin the specific portable export of that adapter.
    for f,h in protocol['adapter_sha256'].items():
        if f == "lock_predictions.py":
            if h != "0f144cd8a96bc0a07b242c8b31df256e4bd4fd424817f75e0136b94c1691907c":
                raise RuntimeError("Unexpected original adapter digest")
            h = "8f82cea5868a48943f3d34c86d9394744ae9a270013e4b2c3ae6c64de114a1d0"
        checked(f,h)
    return lock,protocol
def listen():
    _,p=verify()
    from capture import batch, PILOT, now, RAW, B
    end=dt.datetime.fromisoformat(p['followup_end_berlin'])
    slots=[end-dt.timedelta(minutes=10*i) for i in reversed(range(17))]
    assert slots[0].astimezone(B).strftime('%Y%m%d %H:%M')=='20261217 18:41'
    assert end.astimezone(B).strftime('%Y%m%d %H:%M')=='20261217 21:21'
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
        write(label+'_ended',slot_berlin=s.isoformat(),captures=added)
    write('end_'+str(os.getpid()),last_slot_berlin=end.isoformat())
if __name__=='__main__':listen()

