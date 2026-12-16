"""Regression cases from the 12/12 recording; no real SAPIEN or Orion required."""
import copy
import json
from types import SimpleNamespace as NS
from urllib.error import HTTPError
from io import BytesIO
import numpy as np
import pytest
from test_stage3 import CFG, manager, command, FakeEnv, Gate, KEYS
from unified.plant import Plant, sample_interval_s
from unified.rules import Consistency, Orion, OrionError
from unified.scene_export import mesh_arrays, GLB
from test_stage4 import pose, hub, gateway
from fastapi.testclient import TestClient


def test_real_sapien_primitive_interface():
    # The SAPIEN 2 API uses half_lengths/radius/half_length on primitives;
    # .scale is a mesh-only property and raises on primitive RenderBody objects.
    class Box:
        type='box'; half_lengths=[2,3,.1]; local_pose=pose()
        @property
        def scale(self): raise RuntimeError('Not a mesh')
        def get_render_shapes(self): return [NS(material=NS(base_color=[.5,.5,.5,1]))]
    b=Box(); v,f=mesh_arrays(b,b.get_render_shapes()[0]); assert np.allclose(np.ptp(v,axis=0),[4,.2,6]); assert len(f)==12
    actor=NS(name='table',pose=pose(),get_visual_bodies=lambda:[b]); ok,w=GLB().actor(actor,'table'); assert ok and not w
    sphere=NS(type='sphere',radius=.3,local_pose=pose()); v,_=mesh_arrays(sphere,None); assert np.allclose(np.ptp(v,axis=0),[.6,.6,.6])
    capsule=NS(type='capsule',radius=.2,half_length=.5,local_pose=pose()); v,_=mesh_arrays(capsule,None); assert np.ptp(v,axis=0)[0]==pytest.approx(1.4); assert np.allclose((v.min(axis=0)+v.max(axis=0))/2,[0,0,0],atol=.01)


def test_bad_shape_does_not_drop_other_shapes():
    bad=NS(mesh=NS(vertices=[],indices=[]),material=None)
    good=NS(mesh=NS(vertices=[[0,0,0],[1,0,0],[0,1,0]],indices=[0,1,2]),material=NS(base_color=[1,1,1,1]))
    body=NS(type='mesh',scale=[1,1,1],local_pose=pose(),get_render_shapes=lambda:[bad,good]); a=NS(name='mixed',pose=pose(),get_visual_bodies=lambda:[body]); ok,w=GLB().actor(a,'mixed'); assert ok and len(w)==1


@pytest.mark.parametrize('scale',[60,300])
@pytest.mark.parametrize('defective',[False,True])
def test_valve_diagnosis_at_actual_sample_cadence(scale,defective):
    p=Plant(CFG); c=Consistency(CFG); p.configure({'time_scale':scale}); p.command('valv006','on')
    if defective:p.fault({'device_id':'valv006','kind':'stuck_actuator','enabled':True})
    dt=sample_interval_s(CFG,scale); assert dt*scale<=CFG['rules']['max_sample_gap_sim_s']; assert dt==(5 if scale==60 else 1)
    seen=[]
    for _ in range(30):
        p.tick(dt); seen.extend(c.process(p.model.t_s,dict(p.samples())))
    assert any(k==('effect','valv006') and bad for k,bad,_ in seen)==defective


def test_unrelated_actuator_does_not_restart_valve_window():
    p=Plant(CFG); c=Consistency(CFG); p.command('valv006','on'); p.tick(5); c.process(p.model.t_s,dict(p.samples())); t=c.windows['valv006'][0]
    p.command('valv002','on'); p.tick(5); c.process(p.model.t_s,dict(p.samples())); assert c.windows['valv006'][0]==t


def test_orion_explicit_http_body_length_and_error(monkeypatch):
    import unified.rules as r
    captured=[]
    class Response:
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def read(self):return b'[]'
    def fake(req,timeout):captured.append(req);return Response()
    monkeypatch.setattr(r,'urlopen',fake); o=Orion(CFG); o.call('GET','/v2/entities'); o.call('POST','/v2/op/update',{'x':1})
    assert captured[0].get_header('Content-length')=='0' and not captured[0].has_header('Content-type')
    assert captured[1].get_header('Content-length')==str(len(captured[1].data))
    assert captured[1].get_header('Content-type')=='application/json'
    def fail(req,timeout): raise HTTPError(req.full_url,411,'Length Required',{},BytesIO(b'{"description":"Length Required"}'))
    monkeypatch.setattr(r,'urlopen',fail)
    with pytest.raises(OrionError,match='HTTP 411.*Length Required'):o.call('GET','/v2/entities')


def test_gateway_exposes_orion_failure(monkeypatch,tmp_path):
    def fail(*args,**kwargs):raise OrionError('Orion GET /v2/entities: HTTP 411: Length Required')
    monkeypatch.setattr(Orion,'call',fail); h,_=hub();app=gateway.create_app(CFG,h,'token',tmp_path)
    with TestClient(app) as c:
        for path in ('/rules','/automation'):
            resp=c.get(path,headers={'Authorization':'Bearer token'});assert resp.status_code==502 and 'HTTP 411' in resp.json()['detail']


def test_pick_continuation_preserves_scene_and_confirms_grasp(monkeypatch,tmp_path):
    import robot.policy as mod
    captured=[]
    class Policy:
        def __init__(self,c):captured.append(c['inference']['n_action_steps'])
        def infer(self,obs,i):return [{'action.'+k:np.array([0.],np.float32) for k in KEYS}],.001
        def close(self):pass
    class Env(FakeEnv):
        def __init__(self):super().__init__();self.begins=0
        def begin_task(self,*args):self.begins+=1
        def grasp_status(self):return self.steps>=4,self.steps>=4,.03 if self.steps>=4 else 0
    monkeypatch.setattr(mod,'Policy',Policy); cfg=copy.deepcopy(CFG);cfg['groot']['inference'].update(max_actions=3,pick_extra_actions=8,confirmation_steps=2)
    m=manager(cfg);m.env=Env();m.trace_dir=tmp_path;m.publish_snapshot=lambda *a,**kw:None; c=command(m,'vla',{'instruction':'Pick up the orange cylinder','success_mode':'pick'});m.current=Gate(m,c,'godot')
    try:
        assert m.vla(m.current,c['params']['instruction'],'pick')=='success';assert m.env.steps==5 and m.env.begins==1 and captured==[1];assert m.stats['attempt']==2 and m.stats['grasped'] and m.stats['end_reason']=='success';assert list(tmp_path.glob('vla_*.jsonl'))
        for topic,data,*_ in m.bus.sent:
            if topic.endswith('/policy/state'):m.contract.check('policy_state',data)
    finally:m.inference.shutdown()


def test_pick_still_fails_without_contact(monkeypatch):
    import robot.policy as mod
    class Policy:
        def __init__(self,c):pass
        def infer(self,obs,i):return [{'action.'+k:np.array([0.],np.float32) for k in KEYS}],.001
        def close(self):pass
    class Env(FakeEnv):
        def grasp_status(self):return False,False,0.
    monkeypatch.setattr(mod,'Policy',Policy); cfg=copy.deepcopy(CFG);cfg['groot']['inference'].update(max_actions=2,pick_extra_actions=3);m=manager(cfg);m.env=Env();m.publish_snapshot=lambda *a,**kw:None;c=command(m,'vla',{'instruction':'Pick up the orange cylinder','success_mode':'pick'});m.current=Gate(m,c,'godot')
    try:assert m.vla(m.current,c['params']['instruction'],'pick')=='failure' and m.env.steps==5 and m.current.result_reason=='action_limit'
    finally:m.inference.shutdown()
