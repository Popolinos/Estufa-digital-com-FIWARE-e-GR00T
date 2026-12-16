"""Web UI + serialized simulator worker; no concurrent SAPIEN access."""
import argparse,io,os,queue,threading,time,traceback,json,csv
from pathlib import Path
import cv2,numpy as np,yaml
from flask import Flask,Response,jsonify,request,send_from_directory
from worlds.environment import Environment,LANG
from robot.policy import Policy,KEYS
from robot.task import TaskCheck
ROOT=Path(__file__).resolve().parents[1]
def load(name): return yaml.safe_load((ROOT/'configs'/f'{name}.yaml').read_text())
class Runner:
    def __init__(self,world):
        self.world=world; self.cfg=load('robot'); self.mp=load('greenhouse_friendly_map' if world=='greenhouse-friendly' else 'greenhouse_map'); self.perf=self.cfg.get('performance',{}); self.last_overview=0.; self.image_seq={'camera':0,'overview':0}; self.q=queue.Queue(1); self.stop=threading.Event(); self.lock=threading.RLock(); self.state={'state':'STARTING','error':'','world':world,'instruction':'','success':None,'actions':0,'calls':0,'inference_ms':None,'execution_ms':None,'elapsed_s':0}; self.images={}; self.camera_events=[]; self.env=None; self.last_frame=0; self.busy=True
        threading.Thread(target=self.run,daemon=True).start()
    def update(self,**kw):
        with self.lock: self.state.update(kw)
    def update_camera(self):
        with self.lock:
            events,self.camera_events=self.camera_events,[]
        if not events or self.env is None or self.world=='reference': return False
        for event in events: self.env.orbit.apply(event)
        self.update(camera_follow=self.env.orbit.follow)
        return True
    def store_frame(self,name,frame):
        ok,b=cv2.imencode('.jpg',cv2.cvtColor(frame,cv2.COLOR_RGB2BGR),[cv2.IMWRITE_JPEG_QUALITY,int(self.perf.get('jpeg_quality',75))])
        if ok:
            with self.lock:
                self.images[name]=b.tobytes(); self.image_seq[name]+=1
                self.state['image_seq']=dict(self.image_seq)
    def render_overview(self,force=False):
        now=time.monotonic()
        if not force and now-self.last_overview<float(self.perf.get('overview_interval_s',.5)): return False
        self.store_frame('overview',self.env.overview_frame()); self.last_overview=time.monotonic(); return True
    def publish(self,full=True,force=False):
        e=self.env; self.update(pose=e.pose(),joints=e.robot.get_qpos().tolist(),target=e.target,base_velocity=e.base_velocity,carried_object=e.carried_name(),carry_locked=e.carry.drive is not None)
        now=time.monotonic(); camera_changed=self.update_camera()
        if full and (force or now-self.last_frame>=float(self.perf.get('camera_interval_s',.25))):
            self.store_frame('camera',e.frame()); self.last_frame=now
        if full or camera_changed: self.render_overview(force=force or camera_changed)
    def reset(self):
        if self.env: self.env.close(); self.env=None
        self.env=Environment(self.world,self.cfg,self.mp); self.last_frame=0; self.last_overview=0; self.publish(force=True); self.update(state='READY',error='',instruction=self.env.obs[LANG],success=None,actions=0,calls=0,inference_ms=None,execution_ms=None,elapsed_s=0,task_mode=None,end_reason=None,grasped=None,lift_m=None,last_action=None,camera_follow=False)
    def run(self):
        try:self.reset()
        except Exception as exc: self.update(state='ERROR',error=str(exc)); traceback.print_exc()
        finally:
            with self.lock: self.busy=False
        while True:
            try: name,data=self.q.get(timeout=.10)
            except queue.Empty:
                try:
                    if self.update_camera(): self.render_overview(force=True)
                except Exception: traceback.print_exc()
                continue
            try:
                if name=='reset': self.reset()
                elif self.env is None: raise RuntimeError('Ambiente indisponível; reset ou logs')
                elif name in ('goto','home'):
                    if name=='goto':
                        t,r=int(data['table']),int(data['row']); row=self.mp['tables'][t]['rows'][r]; target=row['work']; approach=row['approach']
                    else: target=self.mp['home']; approach=None
                    self.update(state='NAVIGATING',success=None,end_reason=None,task_mode=None,grasped=None,lift_m=None)
                    if self.env.navigate(target,self.stop,self.publish,approach=approach):
                        if name=='goto': self.env.select_target(t,r)
                        else: self.env.target=None
                        self.publish(force=True); self.update(state='READY')
                    else:self.update(state='STOPPED')
                elif name=='vla': self.vla(data)
                elif name=='gripper':
                    # Action goes through the official sticky gripper wrapper.
                    from robot.manual import gripper_command
                    if not bool(data['close']): self.env.carry.clear()
                    self.env.clear_sticky(); self.update(state='MANUAL',success=None,end_reason=None); a={'action.'+k:np.array([0.],np.float32) for k in KEYS}; a['action.gripper'][0]=gripper_command(bool(data['close']),self.cfg.get('manual',{}))
                    for _ in range(int(self.cfg.get('manual',{}).get('gripper_steps',15))):
                        if self.stop.is_set():break
                        self.env.step(a); self.publish()
                    self.env.clear_sticky()
                    if bool(data['close']): self.env.lock_carry()
                    self.publish(force=True)
                    self.update(state='STOPPED' if self.stop.is_set() else 'READY')
                elif name in ('arm_initial','arm_transport'):
                    self.update(state='ARM_TRANSPORT' if name=='arm_transport' else 'ARM_INITIAL',success=None,end_reason=None,task_mode=None)
                    complete=self.env.initial_arm(self.stop,self.publish,transport=name=='arm_transport')
                    self.publish(force=True)
                    self.update(state='READY' if complete else 'STOPPED')
            except Exception as exc: self.update(state='ERROR',error=str(exc)); traceback.print_exc()
            finally:
                with self.lock: self.busy=False
    def vla(self,data):
        env=self.env; cfg=load('groot'); instruction=str(data.get('instruction') or env.obs[LANG]).strip()
        if not instruction or len(instruction)>512: raise ValueError('Instrução inválida')
        if self.world!='reference' and env.target is None: raise ValueError('Selecione uma fileira')
        max_actions=int(cfg['inference']['max_actions'])
        if not 1<=max_actions<=2000: raise ValueError('max_actions deve estar entre 1 e 2000')
        mode=str(data.get('success_mode','auto'))
        env.begin_task(mode,instruction)
        if self.world!='reference':
            grasp,lifted,height=env.grasp_status()
            task=TaskCheck(instruction,mode,grasp,lifted,int(cfg['inference'].get('confirmation_steps',6)))
            mode=task.mode
        else: task=None; mode='reference'; grasp=height=None
        success=None if mode=='manual' else False
        self.update(state='CONNECTING',instruction=instruction,success=success,actions=0,calls=0,inference_ms=None,execution_ms=None,elapsed_s=0,task_mode=mode,end_reason=None,last_action=None,grasped=grasp,lift_m=height,log_file=None)
        start=time.monotonic(); policy=Policy(cfg); count=calls=0; reason=None
        out=ROOT/'results'; out.mkdir(exist_ok=True); path=out/f'{self.world}_{time.time_ns()}.csv'; self.update(log_file=path.name)
        try:
            with path.open('w',newline='') as f:
                writer=csv.writer(f); writer.writerow(['action','call','inference_ms','execution_ms','success','grasped','lift_m','task_mode']+KEYS)
                while count<max_actions and not self.stop.is_set() and reason is None:
                    self.update(state='INFERENCE'); actions,lat=policy.infer(env.obs,instruction); calls+=1; self.update(calls=calls,inference_ms=round(lat*1000,1)); self.update(state='EXECUTING')
                    for action in actions:
                        if self.stop.is_set() or count>=max_actions:break
                        env.carry.unlock(); t=time.monotonic(); ok,done,truncated,info=env.step(action); elapsed=time.monotonic()-t; count+=1
                        if self.world=='reference': success=bool(success or ok)
                        else:
                            grasp,lifted,height=env.grasp_status(); success=task.update(grasp,lifted)
                        self.update(actions=count,execution_ms=round(elapsed*1000,1),elapsed_s=round(time.monotonic()-start,2),success=success,grasped=grasp,lift_m=height,last_action={k:float(v[0]) for k,v in action.items()}); self.publish()
                        writer.writerow([count,calls,round(lat*1000,1),round(elapsed*1000,1),success,grasp,height,mode]+[float(action['action.'+k][0]) for k in KEYS]); f.flush()
                        if success: reason='success'
                        elif truncated: reason='environment_limit'
                        elif done and self.world=='reference': reason='environment_done'
                        if reason:break
        finally:
            policy.close()
            if self.world!='reference': env.lock_carry()
        if self.stop.is_set(): reason='stopped'
        elif reason is None: reason='action_limit'
        self.update(state='STOPPED' if reason=='stopped' else 'FINISHED',success=success,end_reason=reason,elapsed_s=round(time.monotonic()-start,2)); self.publish(force=True)
    def command(self,name,data):
        if name=='stop': self.stop.set(); return
        if name=='camera':
            if self.world=='reference': raise ValueError('Câmera livre disponível na estufa')
            kind=data.get('kind')
            if kind not in ('orbit','pan','zoom','reset','follow'): raise ValueError('Comando de câmera inválido')
            if kind in ('orbit','pan','zoom'):
                dx,dy=float(data.get('dx',0)),float(data.get('dy',0))
                if not np.isfinite([dx,dy]).all(): raise ValueError('Delta inválido')
                data={'kind':kind,'dx':float(np.clip(dx,-500,500)),'dy':float(np.clip(dy,-500,500))}
            with self.lock:
                if kind=='reset': self.camera_events=[]
                if len(self.camera_events)>=128: self.camera_events.pop(0)
                self.camera_events.append(data)
            return
        if name not in ('reset','goto','home','vla','gripper','arm_initial','arm_transport'):raise ValueError('Comando não suportado nesta versão')
        with self.lock:
            if self.busy: raise RuntimeError('Robô ocupado; use stop e aguarde')
            self.stop.clear(); self.busy=True; self.state.update(state='QUEUED',error='');
            if name=='vla': self.state.update(success=None,actions=0,calls=0,end_reason=None,last_action=None,task_mode=None,inference_ms=None,execution_ms=None,elapsed_s=0,grasped=None,lift_m=None,log_file=None)
            self.q.put_nowait((name,data))

def main():
    p=argparse.ArgumentParser();p.add_argument('--world',choices=['reference','greenhouse','greenhouse-friendly'],default='reference');a=p.parse_args();r=Runner(a.world);app=Flask(__name__,static_folder=None)
    @app.after_request
    def no_cache(resp):resp.headers['Cache-Control']='no-store';return resp
    @app.get('/')
    def index():return send_from_directory(ROOT/'web','index.html')
    @app.get('/favicon.ico')
    def favicon():return '',204
    @app.get('/api/state')
    def status():
        with r.lock:return jsonify(robot=dict(r.state))
    @app.get('/api/health')
    def health():return jsonify(state=r.state['state']),200 if r.env is not None and r.state['state']!='ERROR' else 503
    @app.get('/api/map')
    def map_():return jsonify(r.mp)
    @app.get('/api/image/<name>')
    def image(name):
        with r.lock:b=r.images.get(name)
        return Response(b,mimetype='image/jpeg') if b else ('Imagem indisponível',503)
    @app.post('/api/<name>')
    def command(name):
        try:r.command(name,request.get_json(silent=True) or {});return jsonify(ok=True)
        except Exception as exc:return jsonify(error=str(exc)),409
    app.run(host='0.0.0.0',port=8080,threaded=True,use_reloader=False)
if __name__=='__main__':main()
