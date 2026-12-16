"""Run one physical-simulation episode via the real MQTT command/lease path."""
from __future__ import annotations
import json, math, os, threading, time, uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request,urlopen
from unified.common import Bus, Contract, Wire, load
from unified.science import spec, identifiers, trace, sha

END={'succeeded','rejected','failed','aborted','timed_out'}
def expiry(s):return datetime.fromtimestamp(time.time()+s,timezone.utc).isoformat()

class Client:
    def __init__(self,s,cfg,run):
        self.s=s; self.cfg=cfg;self.run=run;self.prefix=cfg['mqtt']['prefix'];self.wire=Wire(run)
        self.lock=threading.RLock();self.ready=False;self.samples=set();self.acks={};self.missions={};self.alerts=[];self.automatic=[];self.seq=0;self.last_lease=0
        self.contract=Contract()
        self.bus=Bus(cfg,'gateway',self.wire,[(self.prefix+'/'+t,q) for t,q in [
            ('availability/robot',1),('acks/+',1),('mission/state',1),('alerts/+',1),
            ('commands/rules',1),('environment/sample/+',0)]],self.incoming,announce=False)
    def incoming(self,topic,data,retained):
        if data.get('run_id')!=self.run:return
        with self.lock:
            if topic.endswith('/availability/robot'):self.ready=bool(data['online'])
            elif '/acks/' in topic:
                self.acks[data['command_id']]=data
                trace('ack_received',command_id=data['command_id'],status=data['status'],reason=data.get('reason'))
            elif topic.endswith('/mission/state'):
                if data.get('command_id'):self.missions[data['command_id']]=data
            elif '/alerts/' in topic:
                if not retained and data.get('rule_id')=='packet_loss:dht001':
                    self.alerts.append((time.monotonic(),data))
                    trace('alert_observed',alert_id=data['alert_id'],status=data['status'],rule_id=data['rule_id'])
            elif topic.endswith('/commands/rules') and not retained:
                self.automatic.append(data);trace('auto_command_observed',command_id=data['command_id'],op=data['op'])
            elif '/environment/sample/' in topic:self.samples.add(data['device_id'])
    def lease(self):
        if time.monotonic()-self.last_lease>=min(1.,self.cfg['missions']['operator_lease_s']/3):
            self.bus.send(self.prefix+'/lease/godot',self.wire.make(operator_id='godot',expires_at=expiry(self.cfg['missions']['operator_lease_s'])))
            self.last_lease=time.monotonic()
    def until(self,predicate,seconds):
        end=time.monotonic()+max(0,seconds)
        while True:
            self.lease()
            with self.lock:
                result=predicate()
                if result:return result
            if time.monotonic()>=end:return None
            time.sleep(.05)
    def sleep(self,seconds):self.until(lambda:False,seconds)
    def submit(self,op,params):
        self.lease();cid=identifiers(self.s,self.seq);self.seq+=1
        msg=self.wire.make(command_id=cid,expires_at=expiry(self.cfg['missions']['admission_ttl_s']),op=op,params=params)
        self.contract.check('command',msg);trace('command_published',command_id=cid,op=op,params=params,source='operator',run_id=self.run)
        if not self.bus.send(self.prefix+'/commands/godot',msg,1):raise RuntimeError('publish failed')
        return cid,msg
    def terminal(self,cid,seconds):
        return self.until(lambda:self.acks.get(cid) if self.acks.get(cid,{}).get('status') in END else None,seconds)
    def command(self,op,params,timeout):
        cid,_=self.submit(op,params);return cid,self.terminal(cid,timeout)
    def image(self,cid,deadline=10):
        # A new image must be served by the actual gateway for this command.
        end=time.monotonic()+deadline; name='inspection_'+cid+'.jpg'
        while time.monotonic()<end:
            self.lease()
            try:
                req=Request('http://gateway:8765/inspection/'+name,headers={'Authorization':'Bearer '+os.environ['OPERATOR_TOKEN']})
                with urlopen(req,timeout=min(2.,max(.1,end-time.monotonic()))) as r:data=r.read()
                from PIL import Image
                import io
                with Image.open(io.BytesIO(data)) as img:
                    img.load();w,h=img.size
                folder=Path(self.s['_directory'])/'images';folder.mkdir(exist_ok=True)
                path=folder/name;path.write_bytes(data)
                trace('image_available',command_id=cid,path='images/'+name,bytes=len(data),width=w,height=h,sha256=sha(path),human_review=None)
                return True
            except Exception:time.sleep(.2)
        trace('image_unavailable',command_id=cid);return False

    def run_trial(self):
        ex=self.s['experiment'];cond=self.s['condition'];target=self.s.get('target');timeout=self.s['timeout_s']
        if not self.until(lambda:self.ready and 'dht001' in self.samples,60):raise RuntimeError('fresh robot/sensor unavailable')
        trace('trial_started',run_id=self.run)
        if ex in ('E03','E08'):
            p=self.cfg['environment']['publish_interval_s'];h=self.cfg['rules']['packet_loss_real_s']
            window=max(30.,2*h+2*p)
            self.sleep(max(30.,5*p));trace('observation_begin',window_s=window)
            active=cond!='normal'
            if active:
                _,ack=self.command('fault',dict(device_id='dht001',kind='packet_loss',enabled=True,probability=1.,duration_s=0),10)
                if not ack or ack['status']!='succeeded':raise RuntimeError('fault application not acknowledged')
            else:trace('control_onset')
            if ex=='E03' or cond!='automatic':
                self.sleep(window);trace('observation_end')
            else:
                t0=time.monotonic()
                auto=self.until(lambda:self.automatic[0] if self.automatic else None,max(0,timeout-(time.monotonic()-t0)))
                if auto:
                    cid=auto['command_id']; trace('primary_command',command_id=cid)
                    terminal=self.terminal(cid,max(0,timeout-(time.monotonic()-t0)))
                    if terminal and terminal['status']=='succeeded':self.image(cid,10)
                else:trace('no_automatic_command')
                trace('observation_end')
            if active:
                self.command('fault',dict(device_id='dht001',kind='none',enabled=False),10)
            if ex=='E03':self.sleep(window);trace('recovery_end')
        elif ex=='E02':
            trace('observation_begin',window_s=120)
            end=time.monotonic()+120
            if cond=='static':self.sleep(120)
            else:
                for table in (1,4,2,5,3,6)*6:
                    if time.monotonic()>=end:break
                    _,ack=self.command('goto',{'target':{'table':table,'row':1}},max(0,end-time.monotonic()))
                    if ack is None or ack['status']!='succeeded':
                        self.sleep(max(0,end-time.monotonic()));break
                self.sleep(max(0,end-time.monotonic()))
            trace('observation_end')
        elif ex=='E04':
            cid,_=self.submit('inspect',{'target':target,'alert_id':str(uuid.uuid4())});trace('primary_command',command_id=cid)
            ack=self.terminal(cid,timeout)
            if ack and ack['status']=='succeeded':self.image(cid,10)
        elif ex in ('E05','E06','E07','E10'):
            cid,_=self.submit('vla',{'instruction':f"Pick up the {self.s['fruit']} from the table",'success_mode':'pick'})
            trace('primary_command',command_id=cid);ack=self.terminal(cid,timeout+2)
            if ex=='E10':
                if ack is None:raise RuntimeError('E10 terminal ACK not observed; preserve incomplete trial')
                # Fail fast on an unverified treatment, rather than running
                # 90 episodes under an unsupported or overwritten horizon.
                path=Path(self.s['_directory'])/'events_sim.jsonl'
                checks=[]
                for line in path.read_text().splitlines():
                    try:r=json.loads(line)
                    except ValueError:continue
                    if r.get('command_id')==cid and r['event'] in ('horizon_selected','horizon_validated'):
                        checks.append(r)
                    if r.get('command_id')==cid and r['event']=='horizon_batch' and r.get('decoded_actions')!=self.s['n_action_steps']:
                        raise RuntimeError('E10 decoded batch mismatch')
                if {r['event'] for r in checks}!={'horizon_selected','horizon_validated'} or any(r.get('n_action_steps')!=self.s['n_action_steps'] for r in checks):
                    raise RuntimeError('E10 effective policy horizon not confirmed; inspect simulation logs')
        elif ex=='E09':
            cid,msg=self.submit('goto',{'target':target});trace('primary_command',command_id=cid)
            if cond=='duplicate':
                accepted=self.until(lambda:self.acks.get(cid,{}).get('status') in ('accepted','started'),3)
                if accepted:
                    self.sleep(1)
                    trace('duplicate_sent',command_id=cid)
                    self.bus.send(self.prefix+'/commands/godot',msg,1)
            if cond=='disconnect':
                self.sleep(45)
            else:self.terminal(cid,timeout)
            self.sleep(30);trace('observation_end')
        trace('trial_finished')

def main():
    s=spec();assert s is not None
    # Explicitly bind to the simulator run that just started, not a retained previous run.
    path=Path(s['_directory'])/'events_sim.jsonl'; end=time.monotonic()+s.get('startup_timeout_s',300);run=None
    while time.monotonic()<end and not run:
        if path.exists():
            for line in path.read_text().splitlines():
                try:r=json.loads(line)
                except ValueError:continue
                if r['event'] in ('setup_or_runtime_error','unsupported_condition'):
                    trace('trial_not_run',reason=r.get('reason'));return 2
                if r['event']=='sim_ready':run=r['run_id']
        if not run:time.sleep(.5)
    if not run:trace('trial_not_run',reason='simulation startup timeout');return 2
    c=Client(s,load(),run);c.bus.start()
    try:
        c.run_trial();return 0
    except Exception as exc:
        trace('trial_incomplete',reason=str(exc));return 2
    finally:c.bus.close()
if __name__=='__main__':raise SystemExit(main())
