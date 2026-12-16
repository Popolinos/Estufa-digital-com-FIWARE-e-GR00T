import numpy as np,yaml,pytest
from scipy.spatial.transform import Rotation
from pathlib import Path
from worlds.geometry import parse
from robot.navigation import interpolate,waypoints,differential_steps,wrap
from robot.policy import batched,decode,validate_config,KEYS,STATE
ROOT=Path(__file__).resolve().parents[1]
def test_geometry():
    s,b=parse(); assert len(s)==944;assert sum(len(x['geoms']) for x in b)==27;assert len(b)==3;assert all(x['dynamic'] for x in b)
    assert all(np.isfinite(g['p']).all() and np.isclose(np.linalg.norm(g['q']),1.) and (g['size']>0).all() for g in s)
def test_map():
    mp=yaml.safe_load((ROOT/'configs/greenhouse_map.yaml').read_text());assert len(mp['tables'])==6
    assert sum(len(t['rows']) for t in mp['tables'].values())==24
    for t in mp['tables'].values():
        for r in t['rows'].values():assert r['approach'][1]==0 and abs(r['work'][1])==1.1

def assert_route(start, end, reverse=False):
    last=np.asarray(start,float); dt=.05; seq=list(differential_steps(last,end,.35,.8,dt,reverse))
    for pose,v,w in seq:
        d=pose[:2]-last[:2]; heading=last[2]
        assert abs(v)<=.35+1e-9 and abs(w)<=.8+1e-9
        assert abs(v*w)<1e-10
        assert abs(np.dot(d,[-np.sin(heading),np.cos(heading)]))<1e-9
        assert np.isclose(np.dot(d,[np.cos(heading),np.sin(heading)]),v*dt,atol=1e-9)
        assert abs(wrap(pose[2]-last[2])-w*dt)<1e-9
        last=pose
    assert np.allclose(last[:2],end[:2],atol=1e-8)
    assert abs(wrap(last[2]-end[2]))<1e-8
    return seq

def test_navigation():
    w=waypoints([-3,1.1,1.57],[2,-1.1,-1.57]); assert w[0][1]==w[1][1]==0
    assert_route([0,0,3],[1,0,-3]); assert_route([0,0,0],[0,0,np.pi]); assert_route([0,0,0],[0,0,0])
    seq=assert_route([0,-1.1,-np.pi/2],[0,0,-np.pi/2],True)
    assert all(v<0 and w==0 for _,v,w in seq)
    with pytest.raises(ValueError):list(differential_steps([0,0,0],[1,0,0],0,.8,.05))

def test_all_table_routes():
    mp=yaml.safe_load((ROOT/'configs/greenhouse_map.yaml').read_text())
    rows=[r for t in mp['tables'].values() for r in t['rows'].values()]
    destinations=[(r['work'],r['approach']) for r in rows]+[(mp['home'],None)]
    for start,_ in destinations:
        for target,approach in destinations:
            p=start
            for i,dest in enumerate(waypoints(p,target,approach=approach)):
                last=np.asarray(p,float)
                for pose,v,w in differential_steps(p,dest,.35,.8,.05,allow_reverse=i==0):
                    d=pose[:2]-last[:2]
                    assert abs(d[0]*np.sin(last[2])-d[1]*np.cos(last[2]))<1e-8
                    assert abs(v)<=.35+1e-9 and abs(w)<=.8+1e-9 and abs(v*w)<1e-10
                    last=pose
                assert np.allclose(last[:2],dest[:2],atol=1e-8) and abs(wrap(last[2]-dest[2]))<1e-8
                p=last

def test_connection_config():
    c=yaml.safe_load((ROOT/'configs/groot.yaml').read_text())
    assert c['server']==dict(host='host.docker.internal',port=5555,timeout_ms=30000,token_env='GROOT_API_TOKEN')

def test_policy():
    mods={k:{'modality_keys':keys,'delta_indices':idx} for k,keys,idx in [('video',['image'],[0]),('state',STATE,[0]),('action',KEYS,list(range(8)))]};validate_config(mods,4)
    with pytest.raises(ValueError):validate_config(mods,9)
    obs={'video.image':np.zeros((256,320,3),np.uint8),**{'state.'+k:[0.] for k in STATE}};o=batched(obs,'pick');assert o['video.image'].shape==(1,1,256,320,3);assert o['state.x'].shape==(1,1,1)
    a={'action.'+k:np.zeros((1,8,1)) for k in KEYS};assert len(decode(a,4))==4;a['action.x'][0,0,0]=np.nan
    with pytest.raises(ValueError):decode(a,4)
