import json, sys, time, threading, uuid, copy
from pathlib import Path
from datetime import datetime, timezone
import pytest, yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT)); sys.path.insert(0,str(ROOT/'simulation/baseline'))
from unified import common
common.ROOT=ROOT
from unified.plant import Plant
from unified.rules import Consistency, Control, RuleService
from unified.missions import Manager, Gate, Interrupted
from unified.common import Wire, Contract
from robot.policy import batched, decode, validate_config, KEYS, STATE
import numpy as np
CFG=yaml.safe_load((ROOT/'config.yaml').read_text())

def fault(device,kind,**kw): return dict(device_id=device,kind=kind,enabled=True,**kw)

def test_plant_six_sectors_and_wire():
    p=Plant(CFG); assert len(p.devices)==18 and len(p.model.x)==8
    p.command('valv006','on'); before=p.model.x.copy(); p.tick(10)
    assert p.model.x[7]>before[7] and p.model.x[2]<before[2]
    contract=Contract(); w=Wire()
    for d,v in p.samples(): contract.check('sample',w.make(device_id=d,env_time_s=p.model.t_s,clock_epoch=p.epoch,values=v,sample_seq=p.sample_seq))
    p.configure({'hour':13}); assert p.epoch==1 and p.model.hora==13

def test_actuator_reports_on_but_effect_differs():
    p=Plant(CFG); p.command('vent001','on'); p.fault(fault('vent001','stuck_actuator'))
    assert p.devices['vent001'].efeito()==0 and dict(p.samples())['vent001']=={'s':'ON'}
    p.fault(dict(device_id='vent001',kind='none',enabled=False)); assert p.devices['vent001'].efeito()==1
    with pytest.raises(ValueError): p.fault(fault('solo001','stuck_actuator'))

def test_stuck_valve_diagnosis_end_to_end_math():
    p=Plant(CFG); r=Consistency(CFG); p.command('valv006','on'); p.fault(fault('valv006','stuck_actuator'))
    observations=[]
    for _ in range(20):
        p.tick(5); observations.extend(r.process(p.model.t_s,dict(p.samples())))
    assert any(k==('effect','valv006') and bad for k,bad,_ in observations)
    assert not any(k==('effect','valv001') and bad for k,bad,_ in observations)
    assert r.p.capacidade!=p.model.p.capacidade

def test_healthy_valve_no_effect_alert():
    p=Plant(CFG); r=Consistency(CFG); p.command('valv006','on'); observations=[]
    for _ in range(20):
        p.tick(5); observations.extend(r.process(p.model.t_s,dict(p.samples())))
    assert not any(k==('effect','valv006') and bad for k,bad,_ in observations)

def test_frozen_sensor_and_noise():
    p=Plant(CFG); r=Consistency(CFG); p.fault(fault('solo004','frozen_sensor')); p.fault(fault('dht001','noisy_sensor'))
    found=set(); soil=[]
    for _ in range(14):
        p.tick(5); v=dict(p.samples()); soil.append(v['solo004']); found.update(k for k,bad,_ in r.process(p.model.t_s,v) if bad)
    assert all(v==soil[0] for v in soil)
    assert ('frozen','solo004') in found and ('noise','dht001') in found

def test_packet_loss_and_expiry(monkeypatch):
    p=Plant(CFG); p.fault(fault('dht001','packet_loss',probability=1,duration_s=1)); assert 'dht001' not in dict(p.samples())
    p.expiry['dht001']=time.monotonic()-1; p.tick(.25); assert 'dht001' in dict(p.samples())

def test_control_hysteresis_priority_and_lock():
    c=Control(); r={'id':'r1','enabled':True,'refActuator':'v','action':'on','priority':1,'condition':{'sensor':'s','attribute':'m','operator':'below','trigger':.2,'release':.3,'holdMinutes':1},'window':{},'maxMinutes':2}
    values={('s','m'):.1}; assert c.evaluate([r],values,0)[0]['v']=='off'; assert c.evaluate([r],values,60)[0]['v']=='on'; assert c.evaluate([r],{('s','m'):.25},120)[0]['v']=='on'; assert c.evaluate([r],values,180)[0]['v']=='off'; assert c.evaluate([r],values,240)[0]['v']=='off'
    c.evaluate([r],{('s','m'):.35},300); c.evaluate([r],values,360); assert c.evaluate([r],values,420)[0]['v']=='on'
    override=dict(r,id='r2',condition={},priority=5,action='off'); assert c.evaluate([r,override],values,420)[0]['v']=='off'; assert c.evaluate([r,override],values,420,{'v'})[0]=={}

class FakeBus:
    def __init__(self,*args,**kw): self.connected=threading.Event(); self.connected.set(); self.sent=[]; self.initial_online=True
    def send(self,topic,payload,qos=0,retain=False): self.sent.append((topic,copy.deepcopy(payload),qos,retain)); return self.connected.is_set()
    def close(self):pass
    def start(self):pass
class FakePlant:
    def __init__(self): self.calls=[]
    def submit(self,op,p,cb):self.calls.append((op,p)); cb(True,None)

def manager(cfg=None):
    m=Manager(cfg or CFG,Wire(),Contract(),FakePlant(),bus_factory=FakeBus); m.ready=True; m.world='greenhouse'; m.leases['godot']=time.monotonic()+30; return m

def command(m,op,params,ttl=3):
    return m.wire.make(command_id=str(uuid.uuid4()),expires_at=datetime.fromtimestamp(time.time()+ttl,timezone.utc).isoformat(),op=op,params=params)

def test_admission_dedup_reject_and_manual_mode():
    m=manager(); topic=m.prefix+'/commands/godot'; c=command(m,'goto',{'target':{'table':1,'row':2}}); m.receive(topic,c); assert m.queue.qsize()==1 and m.acks[c['command_id']]['status']=='accepted'; m.receive(topic,c); assert m.queue.qsize()==1
    d=command(m,'home',{}); m.receive(topic,d); assert m.acks[d['command_id']]['status']=='rejected'
    abort=command(m,'abort',{'mission_id':c['command_id']}); m.receive(topic,abort); assert m.current.is_set()
    for _,msg,_,_ in m.bus.sent:
        if 'command_id' in msg and 'status' in msg: m.contract.check('ack',msg)
        if 'phase' in msg: m.contract.check('mission',msg)
    m.inference.shutdown()

def test_expired_command_and_wrong_run():
    m=manager(); topic=m.prefix+'/commands/godot'; c=command(m,'home',{},-1); m.receive(topic,c); assert m.acks[c['command_id']]['status']=='rejected'
    c=command(m,'home',{}); c['run_id']=str(uuid.uuid4()); m.receive(topic,c); assert m.queue.empty(); m.inference.shutdown()

def test_disconnect_and_lease_fail_safe():
    m=manager(); c=command(m,'home',{}); m.receive(m.prefix+'/commands/godot',c); g=m.current; m.leases.clear(); assert g.is_set(); assert g.reason=='connection_or_lease_lost'; m.inference.shutdown()

def test_mqtt_command_to_plant_is_deduped():
    m=manager(); c=command(m,'actuate',{'device_id':'valv006','action':'on'}); topic=m.prefix+'/commands/godot'; m.receive(topic,c); m.receive(topic,c); assert len(m.plant.calls)==1; assert m.acks[c['command_id']]['status']=='succeeded'; m.inference.shutdown()

def test_policy_contract_real_stack2_helpers():
    obs={'video.image':np.zeros((256,320,3),np.uint8),**{'state.'+k:np.array([0.],np.float32) for k in STATE}}
    b=batched(obs,'Pick up the orange cylinder'); assert b['video.image'].shape==(1,1,256,320,3); assert b['state.x'].shape==(1,1,1)
    mods={'video':{'modality_keys':['image'],'delta_indices':[0]},'state':{'modality_keys':STATE,'delta_indices':[0]},'action':{'modality_keys':KEYS,'delta_indices':[0,1]}}; validate_config(mods,2)
    with pytest.raises(ValueError):validate_config(mods,3)
    a={'action.'+k:np.zeros((1,2,1),np.float32) for k in KEYS}; assert len(decode(a,2))==2
    a['action.x'][0,0,0]=np.nan
    with pytest.raises(ValueError):decode(a,2)

class FakeCarry:
    def __init__(self): self.drive=None
    def unlock(self):pass
class FakeEnv:
    def __init__(self): self.carry=FakeCarry(); self.target=(1,1); self.steps=0; self.obs={}; self.locked=0
    def begin_task(self,*args):pass
    def observe(self):return {'image':0}
    def grasp_status(self):return self.steps>=1,self.steps>=1,.04 if self.steps else 0
    def step(self,a):self.steps+=1; return False,False,False,{}
    def lock_carry(self):self.locked+=1

def test_vla_mock_stops_after_confirmed_pick(monkeypatch):
    import robot.policy as mod
    class Policy:
        def __init__(self,c):pass
        def infer(self,o,i):return [{'action.'+k:np.array([0.],np.float32) for k in KEYS}]*2,.001
        def close(self):pass
    monkeypatch.setattr(mod,'Policy',Policy); m=manager(); m.env=FakeEnv(); m.publish_snapshot=lambda *a,**kw:None; c=command(m,'vla',{'instruction':'Pick up the orange cylinder','success_mode':'pick'}); m.current=Gate(m,c,'godot'); assert m.vla(m.current,c['params']['instruction'],'pick')=='success'; assert m.env.steps==CFG['groot']['inference']['confirmation_steps']; assert m.env.locked==1; m.inference.shutdown()

def test_abort_during_inference_discards_late_actions(monkeypatch):
    import robot.policy as mod
    entered=threading.Event(); release=threading.Event()
    class Policy:
        def __init__(self,c):pass
        def infer(self,o,i):entered.set(); release.wait(2); return [{'action.'+k:np.array([0.],np.float32) for k in KEYS}],.1
        def close(self):pass
    monkeypatch.setattr(mod,'Policy',Policy); m=manager(); m.env=FakeEnv(); m.publish_snapshot=lambda *a,**kw:None; c=command(m,'vla',{'instruction':'Pick up the orange cylinder','success_mode':'pick'}); m.current=Gate(m,c,'godot')
    def cancel():
        assert entered.wait(1); m.current.cancel.set(); time.sleep(.1); release.set()
    t=threading.Thread(target=cancel); t.start()
    with pytest.raises(Interrupted):m.vla(m.current,c['params']['instruction'],'pick')
    t.join(); m.inference.shutdown(); assert m.env.steps==0

def test_unified_compose_is_local_and_preserves_gpu():
    d=yaml.safe_load((ROOT/'docker-compose.yml').read_text()); services=d['services']; assert {'simulation','context','rules'}<=set(services); assert services['groot']['profiles'] == ['groot'] and not services['groot'].get('ports')
    assert 'graphics' in services['simulation']['environment']['NVIDIA_DRIVER_CAPABILITIES']; assert not services['simulation'].get('ports'); assert all(p.startswith('127.0.0.1:') for s in services.values() for p in s.get('ports',[]))

def test_rule_service_packet_gap_and_auto_inspection(monkeypatch):
    import unified.rules as mod
    monkeypatch.setattr(mod,'Bus',FakeBus)
    cfg=copy.deepcopy(CFG); cfg['missions']['auto_inspection']=True; cfg['rules']['automatic_by_rule']={'packet_loss':'inspect'}
    service=mod.RuleService(cfg); w=Wire(); p=Plant(cfg)
    for seq in (1,3,5,7,9,11):
        p.tick(5); vals=dict(p.samples()); service.sample(w.make(device_id='solo004',env_time_s=p.model.t_s,clock_epoch=0,values=vals['solo004'],sample_seq=seq))
    h=service.loss_counts['solo004']; assert sum(x[0] for x in h)/sum(x[1] for x in h)==.5
    service.alert(('packet_loss','solo004'),True,{'loss_fraction':.5}); a=service.active[('packet_loss','solo004')]; assert a['target']=={'table':4,'row':1}
    service.robot_online=True; service.mission={'state':'idle','mode':'manual'}; service.auto(); assert not service.auto_sent
    service.mission['mode']='autonomous'; service.auto(); service.auto(); assert len(service.auto_sent)==1
    messages=[(t,d) for t,d,*_ in service.bus.sent]; assert sum(t.endswith('/commands/rules') for t,d in messages)==1
    for topic,data in messages:
        if '/alerts/' in topic: service.contract.check('alert',data)
        if '/commands/' in topic: service.contract.check('command',data)
