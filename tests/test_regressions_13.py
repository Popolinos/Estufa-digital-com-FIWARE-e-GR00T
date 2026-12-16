import copy, math, time
from pathlib import Path
import numpy as np
import pytest,yaml
from test_stage3 import CFG,FakeBus,manager,command,FakeEnv,Gate
from unified.calibration import work_pose
from unified.common import Wire
from robot.policy import validate_config,batched,STATE,KEYS
from robot.navigation import differential_steps

@pytest.mark.parametrize('world,filename,distance',[('greenhouse','greenhouse_map.yaml',.22),('greenhouse-friendly','greenhouse_friendly_map.yaml',.12)])
def test_work_offset_all_rows(world,filename,distance):
    mp=yaml.safe_load((Path(__file__).resolve().parents[1]/'maps'/filename).read_text())
    for t in mp['tables'].values():
        for r in t['rows'].values():
            p=np.array(r['work']); q=np.array(work_pose(r,world,CFG['robot']['navigation'])); direction=np.array([math.cos(p[2]),math.sin(p[2])]); assert np.allclose(q[:2]-p[:2],distance*direction); assert q[2]==p[2]
            obj=np.array(r['object_position'][:2]); assert np.linalg.norm(obj-q[:2])<np.linalg.norm(obj-p[:2]); assert work_pose(r,world,{'work_forward_offset_m':{world:0}})==r['work']
            end=list(differential_steps(r['approach'],q,.35,.8,.05))[-1][0]; assert np.allclose(end,q)
    with pytest.raises(ValueError):work_pose(r,world,{'work_forward_offset_m':{world:1}})

def mods(video):return {'video':{'modality_keys':video,'delta_indices':[0]},'state':{'modality_keys':STATE,'delta_indices':[0]},'action':{'modality_keys':KEYS,'delta_indices':[0,1]}}
def test_dual_camera_is_explicit_and_preserves_original():
    with pytest.raises(ValueError,match='server='):validate_config(mods(['image']),1,('image','wrist_image'))
    validate_config(mods(['image','wrist_image']),1,('image','wrist_image'))
    obs={'video.image':np.zeros((256,320,3),np.uint8),'video.wrist_image':np.full((256,320,3),255,np.uint8),**{'state.'+k:[0.] for k in STATE}}
    assert 'video.wrist_image' not in batched(obs,'pick')
    both=batched(obs,'pick',('image','wrist_image')); assert both['video.image'].shape==both['video.wrist_image'].shape==(1,1,256,320,3); assert both['video.image'].max()==0 and both['video.wrist_image'].min()==255

def auto_service(monkeypatch):
    import unified.rules as mod
    monkeypatch.setattr(mod,'Bus',FakeBus); s=mod.RuleService(copy.deepcopy(CFG)); s.reset_run(Wire().run_id,0); s.robot_online=True; s.mission={'mode':'autonomous','state':'idle'}; s.alert(('packet_loss','dht001'),True,{}); return s

def test_auto_requires_specific_action_and_permission(monkeypatch):
    s=auto_service(monkeypatch); aid=next(iter(s.active.values()))['alert_id']; s.auto(); assert s.auto_reasons[aid].startswith('no_automatic_action')
    s.twin={'robotAutomation':{'auto_pick':False,'automatic_by_rule':{'packet_loss':'pick'}}}; s.auto(); assert s.auto_reasons[aid]=='auto_pick_disabled'
    s.twin['robotAutomation']['auto_pick']=True; s.auto(); s.auto(); assert len(s.pending_auto)==1
    t,d,*_=next(x for x in s.bus.sent if x[0].endswith('/commands/rules')); assert d['op']=='pick' and d['params']['target']==CFG['rules']['global_inspection_target']
    m=manager();m.wire.run_id=s.run_id;m.mode='autonomous';m.receive(t,d);assert m.queue.qsize()==1;assert m.acks[d['command_id']]['status']=='accepted';m.inference.shutdown()

def test_retry_only_busy_and_not_after_started_failure(monkeypatch):
    s=auto_service(monkeypatch);s.twin={'robotAutomation':{'auto_pick':True,'automatic_by_rule':{'packet_loss':'pick'}}};s.auto(); cid,aid=next(iter(s.pending_auto.items()))
    s.handle(s.prefix+'/acks/'+cid,s.wire.make(command_id=cid,status='rejected',reason='robot_not_ready_or_busy'),False);assert aid not in s.auto_sent
    s.auto_retry[aid]=0;s.auto();cid=next(iter(s.pending_auto));s.handle(s.prefix+'/acks/'+cid,s.wire.make(command_id=cid,status='failed',reason='action_limit'),False);s.auto();assert aid in s.auto_sent and not s.pending_auto and s.auto_attempts[aid]==2
