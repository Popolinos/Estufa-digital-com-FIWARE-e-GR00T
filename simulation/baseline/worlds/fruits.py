"""Fruit-world geometry. Sizes in metres; visual plants do not obstruct the arm."""
import math
from functools import lru_cache
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation

WORLD = 'greenhouse-fruit'
DEFAULT_FRUIT_SCALE = 1.2
FRUIT_SCALE_RANGE = (0.5, 2.0)
COLORS = {'apple': [0.83,0.035,0.055,1.], 'banana': [0.94,0.77,0.045,1.], 'eggplant': [0.26,0.045,0.37,1.]}
# Low-poly closed meshes in physical units, generated deterministically at packaging time.

def shape(name, kind, p, size, rgba, collision=False, rotation=None):
    return dict(name=name,kind=kind,p=np.array(p,dtype=float),size=np.array(size,dtype=float),rgba=np.array(rgba,dtype=float),collision=collision,q=np.array([1.,0,0,0]) if rotation is None else np.roll(rotation.as_quat(),1))

def fruit_geometry(static,bodies,mp):
    # Preserve the real greenhouse shell and all physical work surfaces.
    static=[g for g in static if not any(g['name'].startswith(e['id']+'_plant_') for t,e in mp['tables'].items() if int(t)<=6) and not g['name'].startswith('gh_scale_')]
    bodies=[b for b in bodies if b['name'] not in ('gh_crate_blue','gh_crate_orange','gh_crate_tools')]
    # Raise both existing sorting benches to the cultivation strip (z=0.95 m).
    for g in static:
        if g['name'] in ('gh_sort_top','gh_tools_top'):
            g['p'][2]=.95-g['size'][2]
        elif g['name'].startswith(('gh_sort_leg_','gh_tools_leg_')):
            g['size'][2]=(.95-.09)/2
            g['p'][2]=g['size'][2]
    def add(*args,**kw): static.append(shape(*args,**kw))
    for t,e in mp['tables'].items():
        if int(t)>6: continue
        for r,pt in e['rows'].items():
            kind=pt['fruit']; x,y,_=pt['far_plant']; key=f'fruit_crop_{t}_{r}'; z=.96
            if kind=='apple':
                add(key+'_trunk','cylinder',[x,y,z+.16],[.024,.16],[.36,.20,.10,1])
                for i,(dx,dy,dz) in enumerate([(-.10,0,.34),(.10,0,.34),(0,.06,.43)]):
                    add(key+f'_crown_{i}','ellipsoid',[x+dx,y+dy,z+dz],[.125,.12,.14],[.20,.46,.16,1])
                for i,(dx,dy) in enumerate([(-.10,-.105),(.10,.09)]):
                    add(key+f'_apple_{i}','ellipsoid',[x+dx,y+dy,z+.34],[.031,.031,.032],COLORS['apple'])
            elif kind=='banana':
                add(key+'_stem','cylinder',[x,y,z+.22],[.025,.22],[.32,.52,.17,1])
                for i in range(5):
                    a=i*2*math.pi/5; rot=Rotation.from_euler('z',a)*Rotation.from_euler('y',-.28)
                    add(key+f'_leaf_{i}','ellipsoid',[x+.10*math.cos(a),y+.10*math.sin(a),z+.43],[.17,.052,.015],[.25,.57,.18,1],rotation=rot)
                for i in range(3):
                    add(key+f'_banana_{i}','ellipsoid',[x+(i-1)*.029,y-.046,z+.31],[.014,.016,.055],COLORS['banana'])
            else:
                add(key+'_stem','cylinder',[x,y,z+.16],[.018,.16],[.24,.43,.14,1])
                for i in range(5):
                    a=i*2*math.pi/5; rot=Rotation.from_euler('z',a)*Rotation.from_euler('y',-.35)
                    add(key+f'_leaf_{i}','ellipsoid',[x+.065*math.cos(a),y+.065*math.sin(a),z+.23],[.11,.065,.018],[.24,.48,.19,1],rotation=rot)
                add(key+'_eggplant','ellipsoid',[x,y-.09,z+.13],[.028,.027,.065],COLORS['eggplant'])
                add(key+'_calyx','ellipsoid',[x,y-.09,z+.182],[.027,.026,.015],[.23,.40,.13,1])
    # Two benches across the aisle: apple/banana south, eggplant north.
    for r,pt in mp['tables'][7]['rows'].items():
        x,y,z=pt['object_position']; color=COLORS[pt['fruit']]; prefix='fruit_bin_'+pt['fruit']
        hx,hy=pt['bin_inner_half_size']; wall=.012; bottom=pt['bin_floor_z']; height=pt['bin_rim_z']-bottom
        add(prefix+'_base','box',[x,y,bottom-.012],[hx+wall,hy+wall,.012],color,True)
        for sign in (-1,1):
            add(prefix+f'_x{sign}','box',[x+sign*(hx+wall/2),y,bottom+height/2],[wall/2,hy+wall,height/2],color,True)
            add(prefix+f'_y{sign}','box',[x,y+sign*(hy+wall/2),bottom+height/2],[hx,wall/2,height/2],color,True)
        # Physical scene marker (not collision): visible from the operator and overhead camera.
        add(prefix+'_marker','box',[x,pt['work'][1],.012],[.16,.13,.006],color)
    return static,bodies

def fruit_scale(config,kind):
    """Uniform scale for movable fruit; the same factor is used by both meshes."""
    scales=config.get('fruit_scale',{})
    if not isinstance(scales,dict):
        raise ValueError('robot.scene.fruit_scale must be a mapping')
    value=scales.get(kind,DEFAULT_FRUIT_SCALE)
    if isinstance(value,bool) or not isinstance(value,(int,float)):
        raise ValueError(f'fruit_scale.{kind} must be numeric')
    scale=float(value)
    if not math.isfinite(scale) or not FRUIT_SCALE_RANGE[0]<=scale<=FRUIT_SCALE_RANGE[1]:
        raise ValueError(f'fruit_scale.{kind} must be between 0.5 and 2.0')
    return scale

@lru_cache(maxsize=8)
def mesh_min_z(path):
    with Path(path).open() as f:
        return min(float(parts[3]) for line in f if (parts:=line.split()) and parts[0]=='v')

def fruit_spawn_position(pt,mesh,scale):
    # Keep the original lower surface and clearance above the work surface.
    # Preserve XY so target alignment and navigation do not change.
    pos=np.array(pt['object_position'],dtype=float,copy=True)
    low=mesh_min_z(str(mesh))
    if 'surface_z' in pt:
        pos[2]=float(pt['surface_z'])+.002-scale*low
    else:
        pos[2]+=(1.-scale)*low
    return pos

def fruit_actor(scene,renderer,sapien,root,pt,config):
    kind=pt['fruit']; factor=fruit_scale(config,kind); scale=[factor]*3
    b=scene.create_actor_builder(); mat=renderer.create_material(); mat.base_color=COLORS[kind]; mat.roughness=.68
    mesh=str(root/'worlds'/f'{kind}.obj')
    b.add_visual_from_file(mesh,material=mat,scale=scale)
    physical=scene.create_physical_material(1.1,1.0,0.)
    density=float(config.get('fruit_density',650.))
    b.add_collision_from_file(mesh,scale=scale,material=physical,density=density)
    if kind=='apple':
        stem=renderer.create_material(); stem.base_color=[.27,.13,.035,1.]; stem.roughness=.9
        b.add_box_visual(pose=sapien.Pose([0,0,.033*factor]),half_size=[.003*factor,.003*factor,.008*factor],material=stem)
    elif kind=='banana':
        # Brown blossom end and greenish stem distinguish an actual banana from a yellow capsule.
        for p0,half,col in [([-.057,.018,0],[.004,.005,.004],[.29,.15,.045,1]),([.057,.023,0],[.005,.005,.004],[.44,.49,.13,1])]:
            tip=renderer.create_material(); tip.base_color=col; tip.roughness=.85
            b.add_box_visual(pose=sapien.Pose(np.asarray(p0)*factor),half_size=np.asarray(half)*factor,material=tip)
    elif kind=='eggplant':
        calyx=renderer.create_material(); calyx.base_color=[.23,.42,.12,1.]; calyx.roughness=.8
        b.add_visual_from_file(str(root/'worlds'/'ellipsoid.obj'),pose=sapien.Pose(np.array([.041,0,0])*factor),scale=np.array([.010,.011,.010])*factor,material=calyx)
        b.add_box_visual(pose=sapien.Pose(np.array([.052,0,0])*factor),half_size=np.array([.006,.003,.003])*factor,material=calyx)
    a=b.build(name=pt['demo_object']); a.set_pose(sapien.Pose(fruit_spawn_position(pt,mesh,factor))); return a

