from pathlib import Path
import yaml,numpy as np
from worlds.geometry import friendly_geometry,parse
from robot.manual import ARM_NAMES,arm_indices,smooth_joint_targets,gripper_command
from robot.navigation import differential_steps,waypoints
ROOT=Path(__file__).resolve().parents[1]
def load(name):return yaml.safe_load((ROOT/'configs'/f'{name}.yaml').read_text())
def test_friendly_geometry():
    cfg=load('robot')['scene']; mp=load('greenhouse_friendly_map'); g,b=friendly_geometry(cfg,mp)
    assert len(g)==63 and not b and len(g)<len(parse()[0])/10
    for t,e in mp['tables'].items():
        table=next(x for x in g if x['name']==f'table_{t}')
        for pt in e['rows'].values():
            x,y,z=pt['object_position']; assert abs(x-table['p'][0])+cfg['cylinder_radius']<table['size'][0]; assert abs(y-table['p'][1])+cfg['cylinder_radius']<table['size'][1]
            assert z-cfg['friendly_cylinder_half_height']>=cfg['friendly_table_height']; assert abs(y-pt['work'][1])<.85
            assert np.allclose(list(differential_steps(pt['approach'],pt['work'],.35,.8,.05))[-1][0],pt['work'])
def test_manual_gripper():
    cfg=load('robot')['manual']; assert gripper_command(False,cfg)==1 and gripper_command(True,cfg)==0
    assert gripper_command(True,{'gripper_close_action':1})==1

def test_initial_arm():
    names=['joint_finger_right',*ARM_NAMES,'joint_head_pan','joint_head_tilt','joint_finger_left']; idx=arm_indices(names); start=np.zeros(11); start[[0,8,9,10]]=[.3,.8,.9,.4]; goal=np.ones(11); dt=.01; speed=.7
    seq=list(smooth_joint_targets(start,goal,idx,dt,speed)); assert np.allclose(seq[-1][idx],goal[idx]); assert all(np.allclose(q[[0,8,9,10]],start[[0,8,9,10]]) for q in seq)
    assert np.max(np.abs(np.diff(np.vstack([start,seq]),axis=0)))<=speed*dt+1e-10

def test_profiles():
    c=yaml.safe_load((ROOT/'docker-compose.yml').read_text()); assert set(c['services'])=={'reference','greenhouse','greenhouse-friendly'}
    assert len({s['ports'][0] for s in c['services'].values()})==3
    assert all(s['image']=='estufa-maniskill:v1.4' for s in c['services'].values())
