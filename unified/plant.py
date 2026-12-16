"""Six-zone RK4 plant and the legacy virtual ESP32 payloads."""
import queue, random, threading, time, logging
from . import fisica, dispositivos
from .common import Bus
from .science import trace

def configure_beds(cfg,expected=False):
    env=cfg['environment']; beds=[]
    for z in env['zones']:
        c=env['crop_parameters'][z['crop']]
        beds.append(fisica.Canteiro(z['id'],z['crop'],1.0 if expected else c['coefficient'],c['initial_soil']))
    if not expected: dispositivos.CANTEIROS=tuple(beds)
    return fisica.Parametros(area=env['area_m2'],volume=env['volume_m3'],canteiros=tuple(beds),**(cfg['rules']['expected_physics'] if expected else env['plant_parameters']))

class Plant:
    def __init__(self,cfg):
        self.cfg=cfg; e=cfg['environment']; p=configure_beds(cfg); self.model=fisica.Estufa(p=p,hora_inicial=e['initial_hour'],semente=e['seed'],dt=e['max_integrator_step_sim_s']); self.devices=dispositivos.catalogo(); self.scale=e['time_scale']; self.epoch=0; self.sample_seq=0; self.rng=random.Random(e['seed']); self.loss={}; self.expiry={}; self.noise={}
    def command(self,device,action):
        d=self.devices[device]
        if d.papel!='atuador' or action not in ('on','off'): raise ValueError('Invalid actuator command')
        return d.executar(action)
    def fault(self,p):
        d=self.devices[p['device_id']]; k=p['kind']; enabled=p['enabled'] and k!='none'
        if k=='stuck_actuator' and d.papel!='atuador' or k in ('frozen_sensor','noisy_sensor') and (d.papel!='sensor' or d.device_id=='gw001'): raise ValueError('Fault incompatible with device')
        self.loss.pop(d.device_id,None); self.noise.pop(d.device_id,None); self.expiry.pop(d.device_id,None); d.definir_falha('nenhuma',self.model.t_s)
        if enabled:
            if k=='packet_loss': self.loss[d.device_id]=p.get('probability',self.cfg['faults']['packet_loss_probability'])
            elif k=='noisy_sensor': self.noise[d.device_id]=True
            else: d.definir_falha({'stuck_actuator':'defeito','frozen_sensor':'travado'}[k],self.model.t_s)
            duration=p.get('duration_s',self.cfg['faults']['default_duration_s']);
            if duration: self.expiry[d.device_id]=time.monotonic()+duration
    def configure(self,p):
        if 'time_scale' in p: self.scale=p['time_scale']
        if 'climate' in p: self.model.modo_clima=p['climate']
        if 'hour' in p: self.model.ir_para_hora(p['hour']); self.epoch+=1
    def tick(self,dt):
        for d,t in list(self.expiry.items()):
            if time.monotonic()>=t: self.fault({'device_id':d,'kind':'none','enabled':False})
        self.model.avancar(dt*self.scale,dispositivos.entradas(self.devices))
    def samples(self):
        self.sample_seq+=1
        for name,d in self.devices.items():
            if self.rng.random()<self.loss.get(name,0):
                trace('sample_dropped',device_id=name,sample_seq=self.sample_seq,physics_time_s=self.model.t_s); continue
            values=d.ler(self.model,self.rng,self.scale)
            if name in self.noise:
                # Alternating large deviations are detectable independently of fault flags.
                sign=1 if self.sample_seq%2 else -1; n=self.cfg['faults']['noise_amplitude']
                if 't' in values: values['t']=round(values['t']+sign*n['temperature'],1)
                elif 'a' in values:
                    values['a']=max(0,min(4095,values['a']+sign*n['adc'])); values['m']=round((dispositivos.ADC_SECO-values['a'])/dispositivos.ADC_INCLINACAO,3)
                elif 'l' in values: values['l']=max(0,values['l']+sign*n['lux'])
            yield name,values
def sample_interval_s(cfg, scale):
    # Keep the original 5 s cadence at 60x; faster clocks need denser observations.
    e=cfg['environment']; r=cfg['rules']
    cap=float(r.get('sample_interval_max_sim_s',300.0))
    return max(e['tick_s'],min(e['publish_interval_s'],cap/max(float(scale),1.0)))

class PlantWorker:
    def __init__(self,cfg,wire):
        self.plant=Plant(cfg); self.cfg=cfg; self.wire=wire; self.inbox=queue.Queue(cfg['mqtt']['queue_events']); self.stop=threading.Event(); self.prefix=cfg['mqtt']['prefix']; self.key=cfg['mqtt']['legacy_api_key']; self.bus=Bus(cfg,'esp32',wire,[(f'/{self.key}/+/cmd',0)],self.legacy)
    def legacy(self,topic,data,retained):
        if retained or not isinstance(data,dict) or len(data)!=1: return
        op=next(iter(data)); self.inbox.put_nowait(('legacy',{'device_id':topic.split('/')[2],'action':op},None))
    def submit(self,op,params,callback): self.inbox.put_nowait((op,params,callback))
    def start(self): self.bus.start(); self.thread=threading.Thread(target=self.run,daemon=True); self.thread.start()
    def run(self):
        e=self.cfg['environment']; last=time.monotonic(); last_pub=-float('inf')
        while not self.stop.wait(e['tick_s']):
            now=time.monotonic(); self.plant.tick(now-last); last=now
            for _ in range(self.cfg['mqtt']['queue_events']):
                try: op,p,cb=self.inbox.get_nowait()
                except queue.Empty: break
                try:
                    if op in ('legacy','actuate'):
                        result=self.plant.command(p['device_id'],p['action'])
                        if op=='legacy': self.bus.send(f'/json/{self.key}/{p["device_id"]}/cmdexe',{p['action']:result})
                    elif op=='fault':
                        self.plant.fault(p)
                        trace('fault_applied' if p['enabled'] and p['kind']!='none' else 'fault_removed',device_id=p['device_id'],kind=p['kind'],probability=p.get('probability'),physics_time_s=self.plant.model.t_s)
                        logging.info('Fault configuration applied: %s',p)
                    elif op=='configure': self.plant.configure(p)
                    if cb: cb(True, ('fault_applied; detection depends on sensor evidence and observation window' if p['enabled'] and p['kind']!='none' else 'fault_removed') if op=='fault' else None)
                except Exception as exc:
                    logging.exception('Plant command failed');
                    if cb: cb(False,str(exc))
            if now-last_pub>=sample_interval_s(self.cfg,self.plant.scale):
                last_pub=now
                for device,values in self.plant.samples():
                    self.bus.send(f'/json/{self.key}/{device}/attrs',values)
                    msg=self.wire.make(device_id=device,env_time_s=self.plant.model.t_s,clock_epoch=self.plant.epoch,values=values,sample_seq=self.plant.sample_seq)
                    trace('sample_generated',run_id=self.wire.run_id,seq=msg['seq'],device_id=device,sample_seq=self.plant.sample_seq,values=values,physics_time_s=self.plant.model.t_s)
                    self.bus.send(f'{self.prefix}/environment/sample/{device}',msg)
    def close(self): self.stop.set(); self.thread.join(timeout=3); self.bus.close()
