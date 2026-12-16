"""Official NVIDIA PolicyClient, no custom normalization or action remapping."""
import os,time
import numpy as np
LANG='annotation.human.action.task_description'
KEYS=['x','y','z','roll','pitch','yaw','gripper']
STATE=['x','y','z','rx','ry','rz','rw','gripper']
def batched(obs,instruction,video_keys=('image',)):
    result={LANG:[instruction]}
    for key in video_keys:
        image=np.asarray(obs['video.'+key])
        if image.ndim!=3 or image.shape[-1]!=3 or image.dtype!=np.uint8: raise ValueError(f'Invalid RGB image: {key} {image.shape} {image.dtype}')
        result['video.'+key]=image[None,None]
    for key in STATE: result['state.'+key]=np.asarray(obs['state.'+key],dtype=np.float32).reshape(1,1,1)
    return result

def validate_config(mods,chunk,video_keys=('image',)):
    expected={'video':list(video_keys),'state':STATE,'action':KEYS}
    for kind,keys in expected.items():
        m=mods[kind]; get=lambda k: m[k] if isinstance(m,dict) else getattr(m,k)
        if set(get('modality_keys'))!=set(keys): raise ValueError(f'Incompatible {kind} modalities: server={list(get("modality_keys"))}; requested={keys}. A dual-camera policy must explicitly advertise both camera keys.')
        idx=list(get('delta_indices'))
        if kind!='action' and idx!=[0]: raise ValueError(f'Histórico não suportado: {kind} {idx}')
        if kind=='action' and (idx!=list(range(len(idx))) or not 1<=chunk<=len(idx)): raise ValueError(f'Chunk {chunk} incompatível com horizonte {idx}')

def decode(actions,chunk):
    a={}
    for k in KEYS:
        key='action.'+k; v=np.asarray(actions[key],dtype=np.float32)
        if v.ndim!=3 or v.shape[0]!=1 or v.shape[2]!=1 or v.shape[1]<chunk or not np.isfinite(v).all(): raise ValueError(f'Ação inválida: {key} {v.shape}')
        a[key]=v[0,:chunk]
    return [{k:v[i] for k,v in a.items()} for i in range(chunk)]
class Policy:
    def __init__(self,c):
        from gr00t.policy.server_client import PolicyClient
        server=c['server']; self.chunk=int(c['inference']['n_action_steps']); self.client=PolicyClient(host=server['host'],port=int(server['port']),timeout_ms=server['timeout_ms'],api_token=os.getenv(server['token_env']) or None)
        try:
            camera=c.get('cameras',{}); mode=camera.get('mode','single'); self.video_keys=('image',camera.get('wrist_key','wrist_image')) if mode=='dual' else ('image',)
            if mode not in ('single','diagnostic','dual') or len(set(self.video_keys))!=len(self.video_keys): raise ValueError('Invalid camera mode or wrist key')
            validate_config(self.client.get_modality_config(),self.chunk,self.video_keys); self.client.reset()
        except BaseException:
            self.client.close(); raise
    def infer(self,obs,instruction):
        start=time.monotonic(); actions,_=self.client.get_action(batched(obs,instruction,self.video_keys)); return decode(actions,self.chunk),time.monotonic()-start
    def close(self): self.client.close()
