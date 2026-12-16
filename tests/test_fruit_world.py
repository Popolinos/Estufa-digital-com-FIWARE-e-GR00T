"""Fruit scene, routing, contract and update regressions without SAPIEN."""
import copy, sys, math
from pathlib import Path
from collections import Counter
from types import SimpleNamespace as NS
import numpy as np
import pytest, yaml, trimesh
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'simulation/baseline'))
from worlds.geometry import original_geometry, build_scene
from worlds.fruits import fruit_geometry
from unified.fruit_world import valid_target,fruit_instruction,in_bin
from unified.calibration import work_pose
from unified.update_fruit_config import update
from test_contract import valid,CMD
from test_stage3 import CFG,manager
from robot.navigation import waypoints,differential_steps
from robot.task import TaskCheck
MP=yaml.safe_load((ROOT/'maps/greenhouse_fruit_map.yaml').read_text())
NORMAL=yaml.safe_load((ROOT/'maps/greenhouse_map.yaml').read_text())

def test_fruits_and_alignment():
    pts=[p for t,e in MP['tables'].items() if t<=6 for p in e['rows'].values()]
    assert Counter(p['fruit'] for p in pts)=={'apple':8,'banana':8,'eggplant':8}
    assert len(set(p['demo_object'] for p in pts))==24
    for t,e in NORMAL['tables'].items():
        for r,p in e['rows'].items():
            f=MP['tables'][t]['rows'][r]
            assert f['object_position'][:2]==p['object_position'][:2]
            assert np.linalg.norm(np.array(work_pose(f,'greenhouse-fruit',CFG['robot']['navigation'])[:2])-f['object_position'][:2])==pytest.approx(.6)
            assert 'fruit' not in p

@pytest.mark.parametrize('fruit,max_length',[('apple',.065),('banana',.125),('eggplant',.105)])
def test_mesh_physics(fruit,max_length):
    mesh=trimesh.load(ROOT/'simulation/baseline/worlds'/f'{fruit}.obj',force='mesh')
    assert mesh.is_watertight and mesh.is_winding_consistent and mesh.volume>0
    assert max(mesh.extents)<=max_length and min(mesh.extents)>.025
    assert len(mesh.faces)<600

def test_geometry_and_three_open_bins():
    geoms,bodies=original_geometry(NORMAL); fruit,b=fruit_geometry(geoms,bodies,MP)
    assert not any('_plant_' in g['name'] for g in fruit)
    assert len([g for g in fruit if g['name'].startswith('fruit_crop_') and g['name'].endswith(('_stem','_trunk'))])==24
    assert not b
    assert len([g for g in fruit if g['name'].startswith('fruit_bin_') and g['collision']])==15
    assert len([g for g in fruit if g['name'].endswith('_marker')])==3
    for name in ('gh_sort_top','gh_tools_top'):
        top=next(g for g in fruit if g['name']==name)
        assert top['p'][2]+top['size'][2]==pytest.approx(.95)
    for pt in MP['tables'][7]['rows'].values():
        base=next(g for g in fruit if g['name']=='fruit_bin_'+pt['fruit']+'_base')
        assert base['p'][2]-base['size'][2]==pytest.approx(.95)
        assert base['p'][2]+base['size'][2]==pytest.approx(pt['bin_floor_z'])
    assert MP['tables'][7]['rows'][3]['work'][1]>0
    assert all(MP['tables'][7]['rows'][r]['work'][1]<0 for r in (1,2))
    assert any(g['name'].startswith('gh_scale_') for g in geoms)
    assert len(bodies)==3

class Builder:
    def __init__(self,scene): self.scene=scene; self.visuals=[];self.collisions=[]
    def add_box_visual(self,**kw): self.visuals.append(('box',kw))
    def add_box_collision(self,**kw):self.collisions.append(('box',kw))
    def add_visual_from_file(self,path,**kw):self.visuals.append((path,kw))
    def add_collision_from_file(self,path,**kw):self.collisions.append((path,kw))
    def build(self,name): return self.finish(name,True)
    def build_static(self,name):return self.finish(name,False)
    def finish(self,name,dynamic):
        a=NS(name=name,dynamic=dynamic,visuals=self.visuals,collisions=self.collisions)
        a.set_pose=lambda pose:setattr(a,'pose',pose)
        self.scene.actors.append(a);return a
class Scene:
    def __init__(self):self.actors=[]
    def create_actor_builder(self):return Builder(self)
    def create_physical_material(self,*args):return args

def test_scene_build_creates_dynamic_fruit_not_bin_targets():
    scene=Scene(); renderer=NS(create_material=lambda:NS()); sapien=NS(Pose=lambda p,q=None:NS(p=p,q=q))
    actors,targets=build_scene(scene,renderer,sapien,CFG['robot']['scene'],MP,fruit=True)
    assert len(targets)==24 and all(a.dynamic for a in targets.values())
    assert all(any(c[0].endswith('.obj') for c in a.collisions) for a in targets.values())
    assert not any(t==7 for t,r in targets)
    assert sum(a.dynamic for a in actors)==0
    scene=Scene(); _,targets=build_scene(scene,renderer,sapien,CFG['robot']['scene'],NORMAL)
    assert all(a.name.startswith('gr_demo_') for a in targets.values())

def test_sorting_contract_and_routes():
    assert valid_target('greenhouse-fruit','goto',{'table':7,'row':1})
    assert not valid_target('greenhouse','goto',{'table':7,'row':1})
    assert not valid_target('greenhouse-fruit','pick',{'table':7,'row':1})
    c=copy.deepcopy(CMD);c['params']['target']={'table':7,'row':2};assert valid('command',c)
    c['params']['target']['row']=3; assert valid('command',c)
    c['params']['target']['row']=4; assert not valid('command',c)
    c['params']['target']['row']=1;c['op']='pick';c['params']['instruction']='Pick up the apple';assert not valid('command',c)
    for r,p in MP['tables'][7]['rows'].items():
        target=work_pose(p,'greenhouse-fruit',CFG['robot']['navigation']);assert target==p['work']
        assert np.linalg.norm(np.array(target[:2])-p['object_position'][:2])==pytest.approx(.6)
        for start in [MP['home']]+[work_pose(pt,'greenhouse-fruit',CFG['robot']['navigation']) for t,e in MP['tables'].items() for pt in e['rows'].values()]:
            cur=start
            for i,d in enumerate(waypoints(cur,target,approach=p['approach'])):
                steps=list(differential_steps(cur,d,.35,.8,.05,allow_reverse=i==0));cur=steps[-1][0] if steps else cur
            assert np.allclose(cur,target,atol=1e-8)

def test_deposit_confirmation_and_instruction():
    p=MP['tables'][7]['rows'][1];assert in_bin([4.15,-1.85,1.01],p)
    assert not in_bin([4.95,-1.85,1.01],p) and not in_bin([4.15,-1.85,1.12],p)
    check=TaskCheck('Place the apple in the red bin','release',True,True,6)
    for _ in range(10): assert not check.update(True,False) # outside bin is treated as not completed
    for i in range(6): assert check.update(False,False)==(i==5)
    assert fruit_instruction(MP,{'table':1,'row':1})=='Pick up the apple from the table'
    assert fruit_instruction(MP,{'table':4,'row':1})=='Pick up the banana from the table'
    assert fruit_instruction(MP,{'table':3,'row':1})=='Pick up the eggplant from the table'
    assert fruit_instruction(MP,{'table':7,'row':3},place=True)=='Place the eggplant in the purple bin'
    assert in_bin([4.55,1.85,1.01],MP['tables'][7]['rows'][3])
    assert not in_bin([4.55,-1.85,1.01],MP['tables'][7]['rows'][3])

def test_config_migration_preserves_existing_settings(tmp_path):
    cfg=copy.deepcopy(CFG);cfg['deployment']['worlds'].remove('greenhouse-fruit'); cfg['robot']['navigation']['work_forward_offset_m'].pop('greenhouse-fruit');cfg['groot']['cameras']['head_pitch_down_deg'].pop('greenhouse-fruit');cfg['groot']['server']['host']='192.168.1.99'; cfg['groot']['cameras']['head_pitch_down_deg']['greenhouse']=10
    p=tmp_path/'config.yaml';p.write_text(yaml.safe_dump(cfg));before=p.read_text()
    result=update(p);assert result['groot']['server']==cfg['groot']['server'];assert result['groot']['cameras']['head_pitch_down_deg']['greenhouse-fruit']==10
    assert result['robot']['navigation']['work_forward_offset_m']['greenhouse-fruit']==cfg['robot']['navigation']['work_forward_offset_m']['greenhouse']
    assert update(p)==result;assert (tmp_path/'config.yaml.before-fruit').read_text()==before

def test_manager_sort_station_is_navigation_not_pick_target():
    from test_stage3 import command
    m=manager(); p={'table':7,'row':1}; topic=m.prefix+'/commands/godot'; c=command(m,'goto',{'target':p})
    m.receive(topic,c);assert m.acks[c['command_id']]['reason']=='invalid_world_target'
    m.world='greenhouse-fruit'; c=command(m,'goto',{'target':p});m.receive(topic,c);assert m.acks[c['command_id']]['status']=='accepted'
    moves=[];m.env=NS(mp=MP,target=None,navigate=lambda work,g,pub,approach:moves.append((work,approach)) or True)
    m.phase_set=lambda phase:None;m.publish_snapshot=lambda *a,**k:None
    m.goto(p,m.current);assert m.env.target==(7,1) and moves[0][0]==MP['tables'][7]['rows'][1]['work']
    m.env.lock_carry=lambda:None
    with pytest.raises(RuntimeError,match='No fruit held'):m.vla(m.current,'Place the apple in the red bin','release')
    m.env.lock_carry=lambda:NS(name='gr_banana_4_1')
    with pytest.raises(RuntimeError,match='Wrong bin'):m.vla(m.current,'Place the apple in the red bin','release')
    m.inference.shutdown()

@pytest.mark.parametrize('kind,table,factor',[('apple',1,1.25),('banana',4,1.5),('apple',1,0.5),('eggplant',3,1.4)])
def test_fruit_scale_visual_collision_and_spawn(kind,table,factor):
    from worlds.fruits import fruit_actor,mesh_min_z
    root=ROOT/'simulation/baseline'; point=MP['tables'][table]['rows'][1]
    scene=Scene(); renderer=NS(create_material=lambda:NS()); sapien=NS(Pose=lambda p,q=None:NS(p=p,q=q))
    cfg={'fruit_scale':{kind:factor},'fruit_density':650}
    actor=fruit_actor(scene,renderer,sapien,root,point,cfg)
    assert actor.visuals[0][1]['scale']==[factor]*3
    assert actor.collisions[0][1]['scale']==[factor]*3
    assert actor.collisions[0][1]['density']==650
    assert np.allclose(actor.pose.p[:2],point['object_position'][:2])
    low=mesh_min_z(str(root/'worlds'/f'{kind}.obj'))
    assert actor.pose.p[2]+factor*low==pytest.approx(point['surface_z']+.002)
    if kind=='apple':
        assert actor.visuals[1][1]['half_size'][2]==pytest.approx(.008*factor)
        assert actor.visuals[1][1]['pose'].p[2]==pytest.approx(.033*factor)

@pytest.mark.parametrize('invalid',[0,-1,2.1,float('nan'),float('inf'),True,'1.2',None])
def test_invalid_fruit_scale_rejected(invalid):
    from worlds.fruits import fruit_scale
    with pytest.raises(ValueError): fruit_scale({'fruit_scale':{'apple':invalid}},'apple')

def test_fruit_scale_independent_defaults_and_config_update(tmp_path):
    from worlds.fruits import fruit_scale
    assert fruit_scale({},'apple')==1.2
    assert fruit_scale({'fruit_scale':{'apple':1.5}},'banana')==1.2
    cfg=copy.deepcopy(CFG); cfg['robot']['scene']['fruit_scale']={'apple':1.5}
    p=tmp_path/'config.yaml'; p.write_text(yaml.safe_dump(cfg))
    result=update(p); assert result['robot']['scene']['fruit_scale']=={'apple':1.5,'banana':1.2,'eggplant':1.2}
    assert result['groot']==cfg['groot']
    assert result['robot']['navigation']==cfg['robot']['navigation']
    assert update(p)==result

@pytest.mark.parametrize('table,kind,source',[(1,'apple','godot'),(4,'banana','godot'),(3,'eggplant','rules'),(6,'eggplant','godot')])
def test_pick_uses_table_specific_instruction_for_manual_and_autonomous(table,kind,source):
    m=manager();m.world='greenhouse-fruit'
    m.env=NS(mp=MP,lock_carry=lambda:None,grasp_status=lambda:(True,True,.1))
    m.goto=lambda p,g:None;m.arm=lambda *a,**kw:None;m.gripper=lambda *a:None
    seen=[];m.vla=lambda g,instruction,mode: seen.append((instruction,mode)) or 'success'
    g=NS(command={'op':'pick','params':{'target':{'table':table,'row':1},'instruction':'Pick up the orange cylinder'}},source=source,check=lambda:None)
    try:
        m.execute(g)
        assert seen==[(f'Pick up the {kind} from the table','pick')]
    finally: m.inference.shutdown()
