import copy, math
import numpy as np
import pytest,yaml
from pathlib import Path
from unified.calibration import work_pose,head_pitch
from unified.update_calibration import update
from worlds.environment import Environment
from test_stage3 import CFG

@pytest.mark.parametrize('world,name,advance',[('greenhouse','greenhouse_map.yaml',.22),('greenhouse-friendly','greenhouse_friendly_map.yaml',.12)])
def test_new_work_distance_all_rows(world,name,advance):
    mp=yaml.safe_load((Path(__file__).resolve().parents[1]/'maps'/name).read_text())
    for table in mp['tables'].values():
        for pt in table['rows'].values():
            work=work_pose(pt,world,CFG['robot']['navigation']); assert np.linalg.norm(np.array(work[:2])-pt['work'][:2])==pytest.approx(advance)
            assert np.linalg.norm(np.array(work[:2])-pt['object_position'][:2])==pytest.approx(.60)
            assert work[2]==pt['work'][2]
            assert work_pose(pt,world,{})==work
    with pytest.raises(ValueError): work_pose(pt,world,{'work_forward_offset_m':{world:.26}})

def test_migration_preserves_host_and_other_settings(tmp_path):
    c=copy.deepcopy(CFG); c['groot']['server']['host']='192.168.2.42'; c['groot']['cameras']['mode']='diagnostic'; c['robot']['navigation']['work_forward_offset_m']={'greenhouse':.10,'greenhouse-friendly':.05}
    path=tmp_path/'config.yaml'; path.write_text(yaml.safe_dump(c)); orig=path.read_text(); result=update(path,pitch=8)
    assert result['groot']['server']==c['groot']['server']; assert result['groot']['cameras']['mode']=='diagnostic'; assert result['robot']['navigation']['work_forward_offset_m']['greenhouse']==.22; assert result['environment']==c['environment']; assert head_pitch('greenhouse',result['groot']['cameras'])==8; assert head_pitch('reference',result['groot']['cameras'])==0
    assert (tmp_path/'config.yaml.before-calibration').read_text()==orig
    with pytest.raises(ValueError):update(path,main=.30)

def test_camera_down_is_local_and_preserves_reference():
    class Pose:
        def __init__(self,p,q):self.p=np.array(p);self.q=np.array(q)
        def __mul__(self,other): return other
    class Camera:
        def set_local_pose(self,pose):self.pose=pose
    from types import SimpleNamespace as NS
    cam=Camera(); wrapper=NS(camera=cam,camera_cfg=NS(pose=Pose([0,0,0],[1,0,0,0])))
    e=NS(world='greenhouse',raw=NS(_cameras={'overhead_camera':wrapper}),sapien=NS(Pose=Pose),observe=lambda:{'rgb':'fresh'})
    Environment.configure_head_camera(e,8); assert e.obs=={'rgb':'fresh'}; assert cam.pose.q[2]==pytest.approx(math.sin(math.radians(4))); assert e.head_pitch_deg==8
    e.world='reference'; before=cam.pose; Environment.configure_head_camera(e,8); assert cam.pose is before
    with pytest.raises(ValueError): head_pitch('greenhouse',{'head_pitch_down_deg':{'greenhouse':30}})
