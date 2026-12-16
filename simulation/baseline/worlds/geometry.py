"""Convert the original primitive MJCF geometry to SAPIEN 2 actors.
No MuJoCo dependency. MJCF source is retained, including all visual geometries.
"""
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
from scipy.spatial.transform import Rotation
ROOT=Path(__file__).resolve().parents[1]
def arr(s): return np.array([float(x) for x in s.split()])
def quat(rot): return np.roll(rot.as_quat(),1)
def parse(path=ROOT/'original/estufa.xml'):
    root=ET.parse(path).getroot(); materials={m.get('name'):arr(m.get('rgba','0.45 0.46 0.45 1')) for m in root.findall('./asset/material')}
    def geom(g):
        kind=g.get('type'); size=arr(g.get('size')); p=arr(g.get('pos','0 0 0')); rot=Rotation.from_euler('XYZ',arr(g.get('euler','0 0 0')),degrees=True)
        if 'fromto' in g.attrib:
            a,b=arr(g.get('fromto')).reshape(2,3); d=b-a; length=np.linalg.norm(d); p=(a+b)/2
            if length<1e-9: raise ValueError(g.get('name'))
            u=d/length; z=np.array([0,0,1.]); cross=np.cross(z,u); norm=np.linalg.norm(cross)
            rot=Rotation.from_rotvec(cross/norm*np.arctan2(norm,np.dot(z,u))) if norm>1e-9 else Rotation.from_rotvec([np.pi if u[2]<0 else 0,0,0])
            size=np.array([size[0],length/2])
        if kind=='plane': kind='box'; size=np.array([size[0],size[1],.025]); p=p-np.array([0,0,.025])
        if kind not in ('box','cylinder','ellipsoid'): raise ValueError(f'Unsupported {kind}')
        return dict(name=g.get('name'),kind=kind,p=p,q=quat(rot),size=size,rgba=materials[g.get('material')],collision=g.get('contype','1')!='0' and g.get('conaffinity','1')!='0')
    world=root.find('worldbody'); static=[geom(g) for g in world.findall('geom')]; bodies=[]
    for b in world.findall('body'):
        assert not b.findall('body'), 'nested bodies not implemented'
        bodies.append(dict(name=b.get('name'),p=arr(b.get('pos','0 0 0')),dynamic=b.find('freejoint') is not None or b.find('joint') is not None,geoms=[geom(g) for g in b.findall('geom')]))
    return static,bodies

def add_geom(builder, renderer, sapien, g, meshes):
    pose=sapien.Pose(g['p'],g['q']); s=g['size']; rgba=g['rgba']; mat=renderer.create_material(); mat.base_color=rgba; mat.roughness=.7; mat.metallic=0.
    if g['kind']=='box':
        builder.add_box_visual(pose=pose,half_size=s,material=mat)
        if g['collision']: builder.add_box_collision(pose=pose,half_size=s)
    else:
        scale=[s[0],s[0],s[1]] if g['kind']=='cylinder' else s.tolist()
        mesh=str(meshes[g['kind']]); builder.add_visual_from_file(mesh,pose=pose,scale=scale,material=mat)
        if g['collision']: builder.add_collision_from_file(mesh,pose=pose,scale=scale)

def friendly_geometry(config,mp):
    """Minimal open greenhouse: matte benches, low-detail planting strip, no glass.
    Keep table/row addresses and central aisle. All objects have clear approach.
    """
    geoms=[]; top=float(config['friendly_table_height']); half=float(config['friendly_table_half_depth'])
    def box(name,p,size,color,collision=True):
        geoms.append(dict(name=name,kind='box',p=np.asarray(p),q=np.array([1.,0,0,0]),size=np.asarray(size),rgba=np.asarray(color),collision=collision))
    box('gh_floor',[0,0,-.1],[6,4,.1],[.53,.56,.54,1])
    # Plain backdrop outside the working corridor, no transparent panels.
    for sign in (-1,1):
        box(f'wall_{sign}',[0,sign*3.85,1.3],[6,.05,1.3],[.74,.79,.72,1])
    for t,entry in mp['tables'].items():
        x,y,_=entry['center']; sign=1 if y>0 else -1; hx=entry['half_size'][0]
        box(f'table_{t}',[x,y,top-.04],[hx,half,.04],[.66,.59,.46,1])
        for dx in (-hx+.12,hx-.12):
            for dy in (-half+.08,half-.08):
                box(f'leg_{t}_{dx}_{dy}',[x+dx,y+dy,(top-.08)/2],[.045,.045,(top-.08)/2],[.36,.39,.36,1])
        # Low planter behind the manipulation area, visual only foliage.
        box(f'planter_{t}',[x,y+sign*(half-.11),top+.035],[hx-.07,.085,.035],[.23,.29,.20,1])
        for r,pt in entry['rows'].items():
            xx=pt['work'][0]
            box(f'plant_{t}_{r}',[xx,y+sign*(half-.11),top+.115],[.065,.065,.05],[.22,.48,.20,1],False)
    return geoms,[]

def original_geometry(mp):
    """Remove the corridor-facing plants/drips and add solid manipulation strips."""
    static,bodies=parse(); prefixes=[]
    for entry in mp['tables'].values():
        x,y,_=entry['center']; side=1 if y<0 else -1
        for i in range(4):
            prefixes.extend([f"{entry['id']}_plant_{i}_{side}_", f"{entry['id']}_drip_{i}_{side}"])
    static=[g for g in static if not any(g['name'].startswith(p) for p in prefixes)]
    for entry in mp['tables'].values():
        x,y,_=entry['center']; side=1 if y<0 else -1
        static.append(dict(name=entry['id']+'_manipulation_strip',kind='box',p=np.array([x,y+side*.23,.93]),q=np.array([1.,0,0,0]),size=np.array([1.02,.19,.02]),rgba=np.array([.68,.62,.50,1.]),collision=True))
    return static,bodies

def build_scene(scene,renderer,sapien,config,mp,friendly=False,fruit=False):
    from worlds.fruits import fruit_geometry, fruit_actor
    # Sorting station is not a cultivation bed.
    beds={**mp,"tables":{t:e for t,e in mp["tables"].items() if int(t)<=6}}
    meshes={k:ROOT/'worlds'/f'{k}.obj' for k in ('cylinder','ellipsoid')}; static,bodies=friendly_geometry(config,beds) if friendly else original_geometry(beds); actors=[]
    if fruit: static,bodies=fruit_geometry(static,bodies,mp)
    # Split into small batches for manageable render/collision objects.
    floor=[g for g in static if g["name"] in ("gh_floor","gh_ground","gh_approach")]
    b=scene.create_actor_builder()
    for g in floor: add_geom(b,renderer,sapien,g,meshes)
    actors.append(b.build_static(name="greenhouse_floor"))
    static=[g for g in static if g["name"] not in ("gh_floor","gh_ground","gh_approach")]
    for i in range(0,len(static),40):
        b=scene.create_actor_builder()
        for g in static[i:i+40]: add_geom(b,renderer,sapien,g,meshes)
        actors.append(b.build_static(name=f'greenhouse_static_{i//40}'))
    for item in bodies:
        b=scene.create_actor_builder()
        for g in item['geoms']: add_geom(b,renderer,sapien,g,meshes)
        a=b.build(name=item['name']) if item['dynamic'] else b.build_static(name=item['name']); a.set_pose(sapien.Pose(item['p'])); actors.append(a)
    targets={}; r=config['cylinder_radius']; h=config.get('friendly_cylinder_half_height',config['cylinder_half_height']) if friendly else config['cylinder_half_height']; density=config['cylinder_density']; physical=scene.create_physical_material(1.1,1.0,0.)
    for table,entry in mp['tables'].items():
        for row,point in entry['rows'].items():
            if int(table)>6: continue
            if fruit:
                targets[(int(table),int(row))]=fruit_actor(scene,renderer,sapien,ROOT,point,config); continue
            pos=point['object_position']
            b=scene.create_actor_builder(); mat=renderer.create_material(); mat.base_color=[1.,.32,.025,1.]; mat.roughness=.55
            scale=[r,r,h]; mesh=str(meshes['cylinder']); b.add_visual_from_file(mesh,scale=scale,material=mat)
            b.add_collision_from_file(mesh,scale=scale,material=physical,density=density)
            a=b.build(name=point['demo_object']); a.set_pose(sapien.Pose(pos)); targets[(int(table),int(row))]=a
    return actors,targets
