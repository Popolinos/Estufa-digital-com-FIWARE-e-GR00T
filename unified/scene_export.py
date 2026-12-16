"""Export a one-time GLB from SAPIEN 2 visual bodies, never from collision geometry.
No SAPIEN imports at module scope: conversion can be unit tested without a GPU.
"""
import json, logging, struct, os
from pathlib import Path
import numpy as np

C = np.array([[1.,0,0],[0,0,1],[0,-1,0]])

def position(p): return (C @ np.asarray(p)).tolist()
def rotation(q):
    w,x,y,z=map(float,q)
    return [x,z,-y,w]

def atomic(path,data):
    path=Path(path); tmp=path.with_suffix(path.suffix+'.tmp'); tmp.write_bytes(data); os.replace(tmp,path)

def mesh_arrays(body,shape):
    # SAPIEN 2 primitives have distinct scale semantics; use explicit primitives.
    kind=body.type
    if kind=='box':
        scale=np.asarray(body.half_lengths,dtype=float)
        v=np.array([[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],[-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]],float)*scale
        f=np.array([[0,2,1],[0,3,2],[4,5,6],[4,6,7],[0,1,5],[0,5,4],[1,2,6],[1,6,5],[2,3,7],[2,7,6],[3,0,4],[3,4,7]])
        # Split the faces for flat normals.
        v=v[f].reshape(-1,3); f=np.arange(len(v)).reshape(-1,3)
    elif kind=='mesh':
        scale=np.asarray(body.scale,dtype=float)
        mesh=shape.mesh
        v=np.asarray(mesh.vertices,dtype=float).reshape(-1,3)*scale
        f=np.asarray(mesh.indices,dtype=np.int64).reshape(-1,3)
    elif kind in ('sphere','capsule'):
        import trimesh
        if kind=='sphere': m=trimesh.creation.icosphere(subdivisions=2,radius=float(body.radius))
        else:
            # SAPIEN capsules are along the X axis, trimesh uses Z.
            m=trimesh.creation.capsule(height=2*float(body.half_length),radius=float(body.radius),count=[12,12])
            # Old trimesh versions put the cylinder base at z=0; recent versions center it.
            m.apply_translation([0,0,-float(m.bounds[:,2].mean())]); m.apply_transform(trimesh.transformations.rotation_matrix(np.pi/2,[0,1,0]))
        v,f=np.asarray(m.vertices),np.asarray(m.faces)
    else: raise ValueError(f'Unsupported visual body type: {kind}')
    if not len(v) or not len(f) or f.min()<0 or f.max()>=len(v): raise ValueError('Invalid visual mesh')
    t=np.asarray(body.local_pose.to_transformation_matrix()); v=(v @ t[:3,:3].T+t[:3,3]) @ C.T
    if not np.isfinite(v).all(): raise ValueError('Nonfinite vertex')
    return v,f

def color(shape):
    try:
        m=shape.material; rgba=np.asarray(m.base_color,dtype=float).reshape(-1)
        if len(rgba)!=4 or not np.isfinite(rgba).all(): raise ValueError()
        return tuple(np.clip(rgba,0,1).round(4))
    except (AttributeError,TypeError,ValueError): return (.65,.68,.70,1.)

class GLB:
    def __init__(self):
        self.bin=bytearray(); self.doc={'asset':{'version':'2.0','generator':'Estufa Digital'},'scene':0,'scenes':[{'nodes':[]}],'nodes':[],'meshes':[],'materials':[],'bufferViews':[],'accessors':[],'buffers':[{'byteLength':0}]}; self.colors={}
    def accessor(self,arr,target,typ,component):
        arr=np.ascontiguousarray(arr); start=len(self.bin); self.bin.extend(arr.tobytes()); self.bin.extend(b'\0'*((-len(self.bin))%4)); views=self.doc['bufferViews']; vi=len(views); views.append(dict(buffer=0,byteOffset=start,byteLength=arr.nbytes,target=target)); a=dict(bufferView=vi,componentType=component,count=len(arr),type=typ)
        if typ=='VEC3' and target==34962: a.update(min=arr.min(axis=0).tolist(),max=arr.max(axis=0).tolist())
        ai=len(self.doc['accessors']); self.doc['accessors'].append(a); return ai
    def material(self,rgba):
        if rgba not in self.colors:
            self.colors[rgba]=len(self.doc['materials']); m={'pbrMetallicRoughness':{'baseColorFactor':list(rgba),'metallicFactor':0.,'roughnessFactor':.75},'doubleSided':True}
            if rgba[3]<.99: m['alphaMode']='BLEND'
            self.doc['materials'].append(m)
        return self.colors[rgba]
    def primitive(self,v,f,rgba):
        v=np.asarray(v,dtype='<f4'); f=np.asarray(f,dtype='<u4'); normals=np.zeros_like(v); a,b,c=v[f[:,0]],v[f[:,1]],v[f[:,2]]; fn=np.cross(b-a,c-a)
        for i in range(3): np.add.at(normals,f[:,i],fn)
        n=np.linalg.norm(normals,axis=1); normals[n>1e-12]/=n[n>1e-12,None]; normals[n<=1e-12]=[0,1,0]
        return dict(attributes={'POSITION':self.accessor(v,34962,'VEC3',5126),'NORMAL':self.accessor(normals,34962,'VEC3',5126)},indices=self.accessor(f.flatten(),34963,'SCALAR',5125),material=self.material(rgba),mode=4)
    def actor(self,actor,node_name):
        groups={}; errors=[]
        for body in actor.get_visual_bodies():
            try:
                shapes=body.get_render_shapes()
                if not shapes: continue
            except Exception as exc:
                errors.append(f'{actor.name}: render shapes: {exc}'); continue
            for shape in shapes:
                try:
                    v,f=mesh_arrays(body,shape); rgba=color(shape); group=groups.setdefault(rgba,[[],[],0]); group[0].append(v); group[1].append(f+group[2]); group[2]+=len(v)
                except Exception as exc: errors.append(f'{actor.name}: {body.type}: {exc}')
        if not groups: return False,errors
        primitives=[self.primitive(np.concatenate(v),np.concatenate(f),rgba) for rgba,(v,f,_) in groups.items()]; mi=len(self.doc['meshes']); self.doc['meshes'].append({'primitives':primitives}); ni=len(self.doc['nodes']); self.doc['nodes'].append(dict(name=node_name,mesh=mi,translation=position(actor.pose.p),rotation=rotation(actor.pose.q))); self.doc['scenes'][0]['nodes'].append(ni); return True,errors
    def encode(self):
        self.doc['buffers'][0]['byteLength']=len(self.bin); j=json.dumps(self.doc,separators=(',',':'),allow_nan=False).encode(); j+=b' '*((-len(j))%4); total=12+8+len(j)+8+len(self.bin); return struct.pack('<4sII',b'glTF',2,total)+struct.pack('<I4s',len(j),b'JSON')+j+struct.pack('<I4s',len(self.bin),b'BIN\0')+self.bin

def export_scene(env,run_id,folder,limit):
    folder=Path(folder); folder.mkdir(parents=True,exist_ok=True); glb=GLB(); nodes={}; errors=[]
    links=list(env.robot.get_links()); candidates=list(env.candidates()); extra=list(getattr(env,'actors',[]));
    if env.world=='reference': extra=[a for a in env.raw._scene.get_all_actors() if a.name not in {o.name for o in candidates+links}]
    moving={a.name for a in links+candidates+[a for a in extra if a.name.startswith('gh_crate')]}; seen=set()
    for actor in links+candidates+extra:
        if actor.name in seen: continue
        seen.add(actor.name); name=f'actor_{len(seen):04d}'
        try: ok,err=glb.actor(actor,name); errors.extend(err)
        except Exception as exc: ok=False; errors.append(f'{actor.name}: {exc}')
        if ok and actor.name in moving: nodes[actor.name]=name
    if not glb.doc['nodes']: raise RuntimeError('No exportable visual geometry')
    data=glb.encode()
    if len(data)>limit: raise RuntimeError('Scene GLB exceeds configured limit')
    tables=[]
    if env.world!='reference':
        for t,entry in env.mp['tables'].items():
            tables.append(dict(table=int(t),center=list(entry['center']),half_size=list(entry['half_size']),rows=[dict(row=int(r),object_id=p['demo_object'],position=list(p['object_position']),**({'fruit':p['fruit']} if 'fruit' in p else {})) for r,p in entry['rows'].items()]))
    # Publish manifest last; the immutable run-specific GLB can never mismatch it.
    file=f'scene_{run_id}.glb'; atomic(folder/file,data)
    atomic(folder/'scene_manifest.json',json.dumps(dict(run_id=run_id,world=env.world,file=file,nodes=nodes,tables=tables,warnings=errors,bytes=len(data)),allow_nan=False).encode()); logging.info('Exported scene %s: %s bytes, %s moving nodes, %s warnings',env.world,len(data),len(nodes),len(errors))
    if errors:
        from collections import Counter
        logging.warning('Scene export warnings (first 10 groups): %s', Counter(x.split(': ',1)[-1] for x in errors).most_common(10))
    # Only remove prior generated GLBs after publishing the new manifest.
    for old in folder.glob('scene_*.glb'):
        if old.name!=file: old.unlink(missing_ok=True)
