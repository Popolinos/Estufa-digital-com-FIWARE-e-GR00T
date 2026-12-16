"""Local operator test client. Hold lease until a mission reaches a terminal state."""
import argparse, json, time, threading, uuid, os
from datetime import datetime,timezone
from .common import load, Wire, Contract, Bus

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('op'); ap.add_argument('params',nargs='?',default='{}'); ap.add_argument('--timeout',type=float); a=ap.parse_args(); cfg=load(); prefix=cfg['mqtt']['prefix']; contract=Contract(); wire=Wire(); available=threading.Event(); finished=threading.Event(); mid=str(uuid.uuid4()); result={}; current={}; events=[]
    def incoming(topic,data,retained):
        if topic==prefix+'/availability/robot' and data.get('online'):
            wire.run_id=data['run_id']; available.set()
        elif topic==prefix+'/mission/state': current.update(data)
        elif topic==prefix+'/acks/'+mid:
            print(json.dumps(data,ensure_ascii=False),flush=True); result.update(data)
            if data['status'] in ('rejected','succeeded','failed','aborted','timed_out','paused','resumed'): finished.set()
        elif a.op=='watch' and '/availability/' not in topic: print(topic,json.dumps(data,ensure_ascii=False),flush=True)
        elif a.op=='alerts' and '/alerts/' in topic: print(json.dumps(data,ensure_ascii=False),flush=True)
    subs=[(prefix+'/availability/robot',1),(prefix+'/mission/state',1),(prefix+'/acks/'+mid,1)]
    if a.op=='watch': subs += [(prefix+'/robot/state',0),(prefix+'/policy/state',0),(prefix+'/alerts/+',1),(prefix+'/environment/sample/+',0)]
    if a.op=='alerts': subs += [(prefix+'/alerts/+',1)]
    bus=Bus(cfg,'gateway',wire,subs,incoming,announce=False); bus.start()
    def deadline(seconds): return datetime.fromtimestamp(time.time()+seconds,timezone.utc).isoformat()
    def lease(): bus.send(prefix+'/lease/godot',wire.make(operator_id='godot',expires_at=deadline(cfg['missions']['operator_lease_s'])))
    try:
        if not available.wait(cfg['gateway']['connect_timeout_s']): raise SystemExit('Robot unavailable: start the integrated simulator first')
        if a.op in ('watch','alerts'):
            while True: time.sleep(1)
        params=json.loads(a.params); lease(); msg=wire.make(command_id=mid,expires_at=deadline(cfg['missions']['admission_ttl_s']),op=a.op,params=params); contract.check('command',msg)
        if not bus.send(prefix+'/commands/godot',msg,1): raise SystemExit('Command publish failed')
        end=time.monotonic()+(a.timeout or cfg['missions']['mission_timeout_s']+10)
        while not finished.wait(cfg['missions']['operator_lease_s']/3):
            if time.monotonic()>end: raise SystemExit('Command timeout; lease will expire')
            lease()
        if result['status'] not in ('succeeded','paused','resumed'): raise SystemExit(1)
    except KeyboardInterrupt: print('Operator client stopped; lease will expire.',flush=True)
    finally:bus.close()
if __name__=='__main__': main()
