from pathlib import Path
from types import SimpleNamespace as NS
import numpy as np
import yaml
from worlds.geometry import original_geometry,friendly_geometry
from robot.manual import ARM_NAMES,arm_indices,transport_goal
from robot.carry import Carry
ROOT=Path(__file__).resolve().parents[1]
def load(name):return yaml.safe_load((ROOT/'configs'/f'{name}.yaml').read_text())

def test_corridor_row_replaced_and_aligned():
    cfg=load('robot')['scene']; m=load('greenhouse_map'); g,_=original_geometry(m); names={x['name'] for x in g}
    for t,e in m['tables'].items():
        sign=1 if e['center'][1]<0 else -1
        assert e['id']+'_manipulation_strip' in names
        for i in range(4):
            assert not any(n.startswith(f"{e['id']}_plant_{i}_{sign}_") for n in names)
            assert any(n.startswith(f"{e['id']}_plant_{i}_{-sign}_") for n in names)
    for mapname in ('greenhouse_map','greenhouse_friendly_map'):
        m=load(mapname); pts=[pt for e in m['tables'].values() for pt in e['rows'].values()]; assert len(pts)==24
        for pt in pts:
            assert pt['object_position'][:2]==pt['near_plant'][:2]
            assert pt['work'][0]==pt['approach'][0]==pt['object_position'][0]
            direction=np.array([np.cos(pt['work'][2]),np.sin(pt['work'][2])]); d=np.array(pt['object_position'][:2])-pt['work'][:2]; assert np.dot(d,direction)>0 and abs(direction[0]*d[1]-direction[1]*d[0])<1e-8

def test_carry_only_after_grasp_and_persists_destination():
    class Pose:
        def inv(self):return self
        def __mul__(self,other):return self
    class Drive:
        def lock_motion(self,*args):self.locked=args
    class Scene:
        def __init__(self):self.drives=[]
        def create_drive(self,*args):d=Drive();self.drives.append(d);return d
        def remove_drive(self,d):self.drives.remove(d)
    scene=Scene(); tcp=NS(pose=Pose()); a=NS(pose=Pose(),name='source'); b=NS(pose=Pose(),name='destination'); c=Carry(scene,tcp)
    assert c.lock([a,b],lambda _:False,Pose()) is None and not scene.drives
    assert c.lock([a,b],lambda obj:obj is a,Pose()) is a and c.drive.locked==(True,)*6
    assert c.lock([b],lambda _:False,Pose()) is a and len(scene.drives)==1
    c.unlock(); assert not scene.drives and c.actor is a
    assert c.capture([a,b],lambda _:False) is None

def test_transport_mask_only_arm():
    names=[*ARM_NAMES,'joint_head_pan','joint_head_tilt','joint_finger_left','joint_finger_right']; q=np.arange(11,dtype=float)/10
    class Robot:
        dof=11
        def get_qpos(self):return q.copy()
        def get_active_joints(self):return [NS(name=n) for n in names]
    class Model:
        def compute_inverse_kinematics(self,idx,pose,initial_qpos,active_qmask,max_iterations):
            assert active_qmask.tolist()==[True]*7+[False]*4
            assert pose.p[2]==1.12
            return initial_qpos+1,True,0
    arm=NS(ee_pose_at_base=NS(p=[.3,0,.8],q=[1,0,0,0]),pmodel=Model(),ee_link_idx=1)
    goal=transport_goal(Robot(),arm,NS(Pose=lambda p,q:NS(p=p,q=q)),{'transport_tcp_z_base_m':1.12})
    assert np.allclose(goal[:7],q[:7]+1) and np.allclose(goal[7:],q[7:])
