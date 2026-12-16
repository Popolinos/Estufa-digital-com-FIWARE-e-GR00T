"""Independent environmental diagnostics; no access to injected fault flags."""
import math, time, uuid, queue, logging, signal, threading, json
from datetime import datetime, timezone
from urllib.request import Request,urlopen
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from .common import load, Wire, Contract, Bus, ROOT, timestamp
from .plant import configure_beds
from . import fisica
from .science import trace, spec

class Consistency:
    def __init__(self,cfg):
        self.cfg=cfg; self.r=cfg['rules']; self.p=configure_beds(cfg,True); self.z=cfg['environment']['zones']; self.ids=['vent001','tela001']+[z['irrigation_valve'] for z in self.z]; self.sensors=['dht001','ldr001','met001']+[z['soil_sensor'] for z in self.z]; self.reset()
    def reset(self): self.windows={}; self.counts={}; self.previous={}; self.last_t=None; self.last_values=None; self.predicted=None; self.rejected=0; self.residual=None
    def result(self,key,bad,n,evidence):
        self.counts[key]=self.counts.get(key,0)+1 if bad else 0
        return (key,True,evidence) if self.counts[key]>=n else (key,False,evidence) if not bad else None
    def advance(self,x,inputs,climate,dt):
        while dt>1e-8:
            step=min(dt,self.r['expected_integrator_step_s']); x=fisica.passo(x,inputs,climate,self.p,step); dt-=step
        return x
    def process(self,t,values):
        out=[]
        def add(r):
            if r is not None: out.append(r)
        # All devices are sampled on a common environmental tick. Missing inputs invalidate physical windows.
        for d in self.sensors:
            if d not in values: continue
            value=values[d]; prev=self.previous.get(d); self.previous[d]=value.copy()
            if d!='ldr001' or values.get('met001',{}).get('r',0)>=self.r['shade_min_radiation_w_m2']:
                add(self.result(('frozen',d),prev==value,self.r['frozen_repeat_count'],{'sample':value}))
            if prev is not None:
                if d in ('dht001','met001'): delta=abs(value['t']-prev['t']); limit=self.r['noise_delta']['temperature']
                elif d.startswith('solo'): delta=abs(value['m']-prev['m']); limit=self.r['noise_delta']['soil']
                else: delta=abs(value['l']-prev['l']); limit=self.r['noise_delta']['lux']
                add(self.result(('noise',d),delta>limit,self.r['noise_confirmations'],{'delta':delta,'threshold':limit}))
        needed=['dht001','met001','ldr001',*self.ids,*[z['soil_sensor'] for z in self.z]]
        if any(d not in values for d in needed): self.windows.clear(); self.last_t=None; return out
        a=values['dht001']; m=values['met001']; soils=[values[z['soil_sensor']]['m'] for z in self.z]; x=[a['t'],a['h']/100*fisica.chi_sat(a['t']),*soils]; u=[float(values[d]['s']=='ON') for d in self.ids]; climate=fisica.Clima(m['t'],m['h']/100,m['r']); dt=0 if self.last_t is None else t-self.last_t
        if dt<=0 or dt>self.r['max_sample_gap_sim_s']: self.windows.clear(); self.predicted=None; dt=0
        previous=self.last_values; self.last_t=t; self.last_values=(u,climate)
        if self.predicted is None or not dt: self.predicted=x.copy(); self.rejected=0
        else:
            old_u,old_c=previous; mean=fisica.Clima((old_c.t_ext+climate.t_ext)/2,(old_c.ur_ext+climate.ur_ext)/2,(old_c.rs+climate.rs)/2)
            old_in=fisica.Entradas(old_u[0],old_u[1],old_u[2:]); new_in=fisica.Entradas(u[0],u[1],u[2:])
            self.predicted=self.advance(self.predicted,old_in,mean,dt/2)
            self.predicted=self.advance(self.predicted,new_in,mean,dt/2)
            self.residual=x[0]-self.predicted[0]
            if abs(self.residual)>self.r['temp_residual_limit_c'] and self.rejected<self.r['max_isolated_rejections']:
                self.rejected+=1; self.windows.clear(); return out
            self.rejected=0
            self.predicted=[v+(x[i]-v)*(self.r['correction_air'] if i<2 else self.r['correction_soil']) for i,v in enumerate(self.predicted)]
        if m['r']>=self.r['shade_min_radiation_w_m2']:
            effect=max(0,min(1.5,(1-values['ldr001']['l']/(120*self.p.tau*m['r']))/self.p.sombra)); add(self.result(('effect','tela001'),(effect>=.5)!=bool(u[1]),self.r['shade_confirmations'],{'effect':effect}))
        for i,d in enumerate(self.ids):
            if i==1: continue
            if not u[i]: self.windows.pop(d,None); self.counts[('effect',d)]=0; continue # no excitation: do not resolve without a successful test
            if d not in self.windows or not dt or previous is None or not previous[0][i]: self.windows[d]=(t,x.copy(),x.copy()); continue
            t0,h0,h1=self.windows[d]; inp=previous[0].copy(); c=previous[1]; zero=inp.copy(); zero[i]=0
            h0=self.advance(h0,fisica.Entradas(zero[0],zero[1],zero[2:]),c,dt); h1=self.advance(h1,fisica.Entradas(inp[0],inp[1],inp[2:]),c,dt); self.windows[d]=(t0,h0,h1)
            if t-t0 < (self.r['fan_window_sim_s'] if i==0 else self.r['valve_window_sim_s']): continue
            self.windows.pop(d)
            if i==0:
                measure=lambda h:[h[0]/self.r['temp_sigma_c'],100*fisica.umidade_relativa(h[0],h[1])/self.r['rh_sigma_pct']]
            else: measure=lambda h:[h[i]/self.r['soil_sigma']]
            y0,y1,actual=measure(h0),measure(h1),measure(x); delta=[b-a for a,b in zip(y0,y1)]; residual=[b-a for a,b in zip(y0,actual)]; norm=sum(v*v for v in delta)
            if math.sqrt(norm)<self.r['hypothesis_separation_sigma']: continue
            effect=sum(a*b for a,b in zip(delta,residual))/norm
            add(self.result(('effect',d),effect<self.r['min_effect'],self.r['fan_confirmations'] if i==0 else self.r['valve_confirmations'],{'effect':effect,'separation_sigma':math.sqrt(norm),'window_sim_s':t-t0}))
        return out

class Control:
    """Port of hysteresis, simulated-time hold, maximum duration and priority."""
    def __init__(self): self.states={}
    def evaluate(self,rules,values,t,manual=()):
        result={}; winners={}; changed=[]; minutes=t/60; hour=(minutes/60)%24
        def parse(s): h,m=map(int,s.split(':')); return h+m/60
        for r in sorted(rules,key=lambda x:x['id']):
            ident=r['id']; definition=json.dumps({k:r.get(k) for k in ('enabled','condition','window','maxMinutes','priority','refActuator','action')},sort_keys=True); st=self.states.get(ident)
            if st is None or st['definition']!=definition: st=self.states[ident]={'definition':definition,'active':False,'locked':False,'since':minutes,'hold':None}
            old=st['active']; c=r.get('condition') or {}; w=r.get('window') or {}; inside=True
            if w:
                a,b=parse(w['from']),parse(w['to']); inside=a<=hour<b if a<b else hour>=a or hour<b
            value=values.get((c.get('sensor'),c.get('attribute'))) if c else None; has_data=not c or value is not None; trigger=release=False
            if has_data:
                if c:
                    above=c['operator']=='above'; trigger=value>=c['trigger'] if above else value<=c['trigger']; threshold=c.get('release',c['trigger']); release=not trigger if threshold==c['trigger'] else (value<=threshold if above else value>=threshold)
                else: trigger=inside; release=not inside
            if not r.get('enabled'): st.update(active=False,locked=False,hold=None)
            elif not inside: st.update(active=False,hold=None); st['locked']=False if not c else st['locked']
            elif has_data:
                if release: st.update(active=False,locked=False,hold=None)
                elif st['active'] and r.get('maxMinutes',0)>0 and minutes-st['since']>=r['maxMinutes']: st.update(active=False,locked=True,hold=None)
                elif not st['active'] and trigger and not st['locked']:
                    if st['hold'] is None: st['hold']=minutes
                    if minutes-st['hold']>=c.get('holdMinutes',0): st.update(active=True,since=minutes,hold=None)
                elif not trigger: st['hold']=None
            if old!=st['active'] or r.get('active')!=st['active']: changed.append((ident,st.copy()))
            if not r.get('enabled'): continue
            act=r['refActuator']; result.setdefault(act,'off')
            if st['active'] and r.get('priority',1)>winners.get(act,-math.inf): winners[act]=r.get('priority',1); result[act]=r.get('action','on')
        return {a:v for a,v in result.items() if a not in manual},changed

class OrionError(RuntimeError): pass

class Orion:
    def __init__(self,cfg): self.c=cfg['fiware']; self.headers={'fiware-service':self.c['service'],'fiware-servicepath':self.c['servicepath'],'Accept':'application/json'}
    def call(self,method,path,body=None):
        payload=json.dumps(body,allow_nan=False).encode() if body is not None else None
        headers=dict(self.headers, **{'Content-Length':str(len(payload or b''))})
        if payload is not None: headers['Content-Type']='application/json'
        req=Request(self.c['orion'].rstrip('/')+path,headers=headers,data=payload,method=method)
        try:
            with urlopen(req,timeout=self.c['request_timeout_s']) as r:
                raw=r.read(); return json.loads(raw) if raw else None
        except HTTPError as exc:
            raise OrionError(f'Orion {method} {path}: HTTP {exc.code}: {exc.read(512).decode(errors="replace")}') from exc
        except (URLError,TimeoutError,OSError,ValueError) as exc:
            raise OrionError(f'Orion {method} {path}: {exc}') from exc
    def upsert(self,id,kind,fields):
        attrs={k:{'type':'DateTime' if k in ('lastSeen','lastChange') else 'Relationship' if k=='refGreenhouse' else 'Boolean' if isinstance(v,bool) else 'Number' if isinstance(v,(int,float)) else 'Text' if isinstance(v,str) else 'StructuredValue','value':v} for k,v in fields.items() if v is not None}
        self.call('POST','/v2/op/update',{'actionType':'append','entities':[dict(id=id,type=kind,**attrs)]})

class RuleService:
    def __init__(self,cfg):
        self.cfg=cfg; self.wire=Wire(); self.contract=Contract(); self.prefix=cfg['mqtt']['prefix']; self.inbox=queue.Queue(cfg['mqtt']['queue_events']); self.bus=Bus(cfg,'rules',self.wire,[(self.prefix+'/environment/sample/+',0),(self.prefix+'/mission/state',1),(self.prefix+'/commands/+',1),(self.prefix+'/acks/+',1),(self.prefix+'/availability/robot',1)],self.receive); self.engine=Consistency(cfg); self.control=Control(); self.orion=Orion(cfg); self.devices={d['device_id']:d for d in json.loads((ROOT/'infrastructure/fiware/catalog.json').read_text())['devices']}; self.active={}; self.run_id=None; self.epoch=None; self.batch={}; self.last={}; self.seq=None; self.t=0; self.mission=None; self.robot_online=False; self.definitions=[]; self.manual={}; self.pending_auto={}; self.ack_cache={}; self.stop=threading.Event(); self.started=time.monotonic(); self.last_rule_poll=0; self.last_control=0; self.last_cmd={}; self.auto_sent=set(); self.context_pending={}; self.loss_counts={}; self.last_sample_seq={}; self.twin={}; self.last_alert_republish=0; self.auto_reasons={}; self.auto_retry={}; self.auto_attempts={}; self.auto_pending_since={}; self.automation_available=False
    def receive(self,topic,data,retained):
        try: self.inbox.put_nowait((topic,data,retained))
        except queue.Full: logging.warning('Rule inbox full; samples may be lost')
    def alert(self,key,bad,evidence):
        kind,d=key; a=self.active.get(key)
        if not bad and not a:return
        if bad and a:return
        z=next((z for z in self.cfg['environment']['zones'] if d in (z['soil_sensor'],z['irrigation_valve'])),None)
        aid=a['alert_id'] if a else str(uuid.uuid4()); target={'table':z['table'],'row':z['inspection_row']} if z else self.cfg['rules']['global_inspection_target']; fields=dict(alert_id=aid,rule_id=kind+':'+d,entity_id=self.devices[d]['entity_name'],zone_id=z['id'] if z else 'global',status='open' if bad else 'resolved',severity='warning',env_time_s=self.t,clock_epoch=self.epoch or 0,message=f'{kind}: {d}',evidence=evidence,target=target)
        if bad:self.active[key]=fields
        else:self.active.pop(key,None)
        trace('alert_open' if bad else 'alert_resolved',run_id=self.run_id,alert_id=aid,rule_id=fields['rule_id'],device_id=d,target=target,evidence=evidence)
        self.emit_alert(fields)
    def emit_alert(self,fields):
        msg=self.wire.make(**fields); self.bus.send(self.prefix+'/alerts/'+fields['alert_id'],msg,1,True); self.context_pending[fields['alert_id']]=fields.copy()
    def flush_context(self):
        for aid,fields in list(self.context_pending.items()):
            self.orion.upsert('urn:ngsi-ld:AnomalyAlert:'+aid,'AnomalyAlert',dict(fields,refGreenhouse=self.cfg['fiware']['greenhouse_id'])); self.context_pending.pop(aid,None)
    def reset_run(self,run,epoch):
        # Close previous windows/alerts; a clock jump is not evidence of recovery.
        for a in self.active.values():
            ended=dict(a,status='resolved',evidence={'reason':'run_or_clock_epoch_changed'})
            self.emit_alert(ended)
        self.wire.run_id=run; self.run_id=run; self.epoch=epoch; self.engine.reset(); self.control=Control(); self.batch={}; self.last={}; self.seq=None; self.active={}; self.auto_sent=set(); self.pending_auto={}; self.started=time.monotonic(); self.loss_counts={}; self.last_sample_seq={}; self.mission=None; self.robot_online=False; self.auto_reasons={}; self.auto_retry={}; self.auto_attempts={}; self.auto_pending_since={}
    def flush(self):
        if not self.batch:return
        values={d:v['values'] for d,v in self.batch.items()}; self.t=next(iter(self.batch.values()))['env_time_s']
        for key,bad,evidence in self.engine.process(self.t,values): self.alert(key,bad,evidence)
        self.batch={}
    def sample(self,data):
        self.contract.check('sample',data)
        if self.run_id!=data['run_id'] or self.epoch!=data['clock_epoch']: self.reset_run(data['run_id'],data['clock_epoch'])
        seq=data['sample_seq']; d=data['device_id'];
        if self.seq is not None and seq<self.seq:return
        if seq!=self.seq:self.flush(); self.seq=seq
        old=self.last_sample_seq.get(d)
        if old is not None and seq<=old:return
        if old is not None:
            history=self.loss_counts.setdefault(d,[]); history.append((max(0,seq-old-1),seq-old)); del history[:-self.cfg['rules']['loss_window_samples']]
        self.last_sample_seq[d]=seq
        self.batch[d]=data; self.last[d]=(time.monotonic(),data['values'])
        if len(self.batch)==len(self.devices): self.flush()
    def send_command(self,op,p,alert_id=None):
        now=time.time(); expiry=datetime.fromtimestamp(now+self.cfg['missions']['admission_ttl_s'],timezone.utc).isoformat(); cid=str(uuid.uuid4()); msg=self.wire.make(command_id=cid,expires_at=expiry,op=op,params=p)
        trace('command_published',command_id=cid,run_id=self.run_id,op=op,alert_id=alert_id,params=p,source='rules')
        if self.bus.send(self.prefix+'/commands/rules',msg,1): return cid
        trace('command_publish_failed',command_id=cid)
    def auto_reason(self,aid,reason):
        if self.auto_reasons.get(aid)!=reason:
            self.auto_reasons[aid]=reason; logging.info('Automation alert=%s: %s',aid,reason)
    def auto(self):
        automation=self.twin.get('robotAutomation',{})
        by=automation.get('automatic_by_rule',self.cfg['rules']['automatic_by_rule'])
        now=time.monotonic()
        for cid,since in list(self.auto_pending_since.items()):
            if now-since>self.cfg['missions']['mission_timeout_s']+10:
                aid=self.pending_auto.pop(cid,None); self.auto_pending_since.pop(cid,None)
                if aid: self.auto_reason(aid,'ack_timeout_no_replay')
        for a in self.active.values():
            aid=a['alert_id']; action=by.get(a['rule_id'],by.get(a['rule_id'].split(':')[0]))
            if aid in self.auto_sent:continue
            if not self.robot_online or not self.run_id or not self.mission: self.auto_reason(aid,'robot_or_mission_unavailable'); continue
            if self.mission.get('mode')!='autonomous': self.auto_reason(aid,'manual_mode'); continue
            if not a['target'] or action not in ('inspect','pick'): self.auto_reason(aid,'no_automatic_action_for_'+a['rule_id']); continue
            flag='auto_'+('inspection' if action=='inspect' else 'pick')
            if not automation.get(flag,self.cfg['missions'][flag]): self.auto_reason(aid,flag+'_disabled'); continue
            if self.mission['state'] not in ('idle','done','aborted') or self.pending_auto: self.auto_reason(aid,'waiting_for_robot_idle'); continue
            if now<self.auto_retry.get(aid,0): continue
            p={'target':a['target']}; p.update(alert_id=aid) if action=='inspect' else p.update(instruction=self.cfg['missions']['default_instruction'])
            cid=self.send_command(action,p,aid)
            if cid:
                self.auto_sent.add(aid); self.pending_auto[cid]=aid; self.auto_pending_since[cid]=now; self.auto_attempts[aid]=self.auto_attempts.get(aid,0)+1
                self.auto_reason(aid,'dispatched_'+action+' command='+cid)
            else: self.auto_reason(aid,'mqtt_publish_failed')
            break
    def handle(self,topic,data,retained):
        if '/environment/sample/' in topic and not retained:self.sample(data)
        elif topic.endswith('/mission/state'):
            self.contract.check('mission',data)
            if data['run_id']==self.run_id and (not self.mission or data['seq']>=self.mission['seq']):self.mission=data
        elif topic.endswith('/availability/robot'): self.robot_online=data.get('online',False) and data.get('run_id')==self.run_id
        elif '/commands/' in topic and not retained:
            self.contract.check('command',data)
            if data['run_id']!=self.run_id or timestamp(data['expires_at'])<=time.time():return
            if data['op']=='actuate' and topic.endswith('/godot'): self.manual[data['params']['device_id']]=time.monotonic()+self.cfg['rules']['manual_override_s']
            if data['op']=='ack_alert':
                cid=data['command_id']
                if cid in self.ack_cache: self.bus.send(self.prefix+'/acks/'+cid,self.ack_cache[cid],1); return
                a=next((a for a in self.active.values() if a['alert_id']==data['params']['alert_id']),None)
                if a:a['status']='acknowledged';self.emit_alert(a)
                ack=self.wire.make(command_id=cid,mission_id=None,status='succeeded' if a else 'rejected',reason=None if a else 'unknown_alert'); self.ack_cache[cid]=ack;
                if len(self.ack_cache)>self.cfg['missions']['dedup_capacity']: self.ack_cache.pop(next(iter(self.ack_cache)))
                self.bus.send(self.prefix+'/acks/'+cid,ack,1)
        elif '/acks/' in topic:
            if data.get('run_id')!=self.run_id:return
            cid=data.get('command_id')
            if cid in self.pending_auto and data.get('status') in ('rejected','failed','aborted','timed_out','succeeded'):
                aid=self.pending_auto.pop(cid); self.auto_pending_since.pop(cid,None); status=data['status']; reason=data.get('reason')
                self.auto_reason(aid,f'{status}: {reason}')
                # Retry only explicit pre-admission busy rejection, never a started/failed pick.
                if status=='rejected' and reason=='robot_not_ready_or_busy' and self.auto_attempts.get(aid,0)<3:
                    self.auto_sent.discard(aid); self.auto_retry[aid]=time.monotonic()+self.cfg['rules']['command_retry_s']
    def control_tick(self,now):
        if not self.run_id:return
        if now-self.last_rule_poll>=self.cfg['rules']['definition_refresh_s']:
            self.last_rule_poll=now; self.automation_available=False
            if spec() and not getattr(self,'science_automation_configured',False):
                desired={'auto_inspection':False,'auto_pick':spec()['experiment']=='E08','automatic_by_rule':{'packet_loss:dht001':'pick'}}
                self.orion.upsert('urn:ngsi-ld:DigitalTwin:001','DigitalTwin',{'robotAutomation':desired})
                self.science_automation_configured=True
                trace('orion_automation_configured',automation=desired)
            self.definitions=self.orion.call('GET','/v2/entities?type=ControlRule&options=keyValues&limit=1000')
            twins=self.orion.call('GET','/v2/entities?type=DigitalTwin&options=keyValues&limit=100'); self.twin=next((t for t in twins if t['id']=='urn:ngsi-ld:DigitalTwin:001'),{}); self.automation_available=True
        from .plant import sample_interval_s
        scale=self.last.get('gw001',(0,{}))[1].get('x',self.cfg['environment']['time_scale'])
        if now-self.last_control<sample_interval_s(self.cfg,scale):return
        self.last_control=now; values={}; by_entity={}
        for d,(when,p) in self.last.items():
            if now-when>self.cfg['rules']['stale_real_s']:continue
            entry=self.devices[d]; by_entity[entry['entity_name']]=d
            for attr in entry['attributes']:
                if attr['object_id'] in p: values[(entry['entity_name'],attr['name'])]=p[attr['object_id']]
        override={self.devices[d]['entity_name'] for d,until in self.manual.items() if until>now}; override.update(self.twin.get('manualActuators',[]))
        if spec() or not self.twin.get('automaticControl',self.cfg['rules']['automatic_control']): override.update(by_entity)
        if 'gw001' not in self.last or now-self.last['gw001'][0]>self.cfg['rules']['stale_real_s']: return
        desired,changed=self.control.evaluate(self.definitions,values,self.t,override)
        for id,st in changed:self.orion.upsert(id,'ControlRule',{'active':st['active'],'locked':st['locked'],'activeSince':st['since'],'lastReason':'Rule active' if st['active'] else 'Rule inactive','lastChange':datetime.now(timezone.utc).isoformat()})
        for entity,action in desired.items():
            d=by_entity.get(entity)
            if not d or values.get((entity,'state'))==action.upper():continue
            if now-self.last_cmd.get(d,-math.inf)<self.cfg['rules']['command_retry_s']:continue
            self.last_cmd[d]=now
            # Preserve legacy IoT Agent command path and command results.
            self.orion.call('PATCH','/v2/entities/'+quote(entity,safe='')+'/attrs?type='+self.devices[d]['entity_type'],{action:{'type':'command','value':''}})
    def run(self):
        self.bus.start()
        while not self.stop.is_set():
            try:
                topic,data,retained=self.inbox.get(timeout=.2); self.handle(topic,data,retained)
            except queue.Empty:pass
            except Exception:logging.exception('Rule input rejected')
            now=time.monotonic()
            if self.run_id:
                for d in self.devices:
                    elapsed=now-self.last.get(d,(self.started,None))[0]; history=self.loss_counts.get(d,[]); total=sum(v[1] for v in history); fraction=sum(v[0] for v in history)/total if total else 0
                    self.alert(('packet_loss',d),(not spec() or self.cfg['rules'].get('packet_loss_enabled',True)) and (elapsed>self.cfg['rules']['packet_loss_real_s'] or (len(history)>=self.cfg['rules']['loss_min_samples'] and fraction>=self.cfg['rules']['loss_fraction'])),{'age_s':elapsed,'loss_fraction':fraction})
                if now-self.last_alert_republish>=self.cfg["mqtt"]["heartbeat_s"]*5:
                    self.last_alert_republish=now
                    for a in self.active.values(): self.bus.send(self.prefix+"/alerts/"+a["alert_id"],self.wire.make(**a),1,True)
                try:self.control_tick(now)
                except Exception:logging.exception('Orion rule evaluation failed; environmental diagnostics remain active')
                if self.automation_available: self.auto()
                else:
                    for alert in self.active.values(): self.auto_reason(alert['alert_id'],'automation_authorization_unavailable')
                if now>=getattr(self,'next_context_retry',0):
                    try:self.flush_context()
                    except Exception:
                        self.next_context_retry=now+max(1,self.cfg['rules']['definition_refresh_s'])
                        logging.exception('Orion alert projection failed; MQTT alerts remain active')
        self.bus.close()

def main():
    logging.basicConfig(level=logging.INFO); s=RuleService(load()); signal.signal(signal.SIGTERM,lambda *_:s.stop.set()); signal.signal(signal.SIGINT,lambda *_:s.stop.set()); s.run()
if __name__=='__main__':main()
