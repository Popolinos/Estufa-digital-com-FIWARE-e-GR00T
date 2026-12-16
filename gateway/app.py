"""Authenticated local WebSocket gateway. MQTT remains the command transport.
Latest telemetry is coalesced; reliable events overflow by closing the session.
"""
import asyncio, hmac, json, logging, os, re, threading, time, uuid
from collections import deque
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from unified.common import Bus, Contract, Wire, load, ROOT, timestamp
from unified.rules import Orion, OrionError
from unified.science import trace, spec

TERMINAL={'rejected','succeeded','failed','aborted','timed_out','paused','resumed'}
UUID=r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'
def expiry(s): return datetime.fromtimestamp(time.time()+s,timezone.utc).isoformat()

class Hub:
    def __init__(self,cfg,contract,bus_factory=Bus):
        self.cfg=cfg; self.contract=contract; self.prefix=cfg['mqtt']['prefix']; self.wire=Wire(); self.run=None; self.online=False; self.lock=threading.RLock(); self.cache={}; self.dirty=set(); self.events=deque(); self.limit=cfg['gateway']['max_client_queue']; self.overflow=False; self.session=False; self.last_client=0.; self.last_robot=0.; self.loop=None; self.wake=None; self.pending={}
        self.bus=bus_factory(cfg,'gateway',self.wire,[(self.prefix+'/'+s,q) for s,q in [('availability/+',1),('mission/state',1),('alerts/+',1),('acks/+',1),('environment/sample/+',0),('scene/state',0),('robot/state',0),('policy/state',0)]],self.receive,self.disconnect)
    def notify(self):
        if self.loop and self.wake: self.loop.call_soon_threadsafe(self.wake.set)
    def disconnect(self):
        with self.lock: self.online=False
        self.notify()
    def receive(self,topic,data,retained):
        key=topic.removeprefix(self.prefix+'/'); kind={'robot/state':'robot_state','scene/state':'scene_state','policy/state':'policy_state','mission/state':'mission'}.get(key)
        if key.startswith('availability/'): kind='availability'
        elif key.startswith('environment/sample/'): kind='sample'
        elif key.startswith('alerts/'): kind='alert'
        elif key.startswith('acks/'): kind='ack'
        if not kind:return
        self.contract.check(kind,data)
        with self.lock:
            if key=='availability/robot':
                if data['online']:
                    if retained and time.time()-timestamp(data['ts'])>self.cfg['gateway']['robot_stale_s']:return
                    if self.run!=data['run_id']:
                        self.cache={k:v for k,v in self.cache.items() if k.startswith('availability/') and k!='availability/robot'}; self.dirty=set(self.cache); self.events.clear(); self.pending.clear()
                    self.run=data['run_id']; self.wire.run_id=self.run; self.last_robot=time.monotonic()
                elif data['run_id']!=self.run and self.run:return
                self.online=data['online']
            elif kind!='availability' and data['run_id']!=self.run:return
            msg={'type':'event','topic':key,'data':data}
            if kind=='ack':
                if data['command_id'] not in self.pending:return
                if data['status'] in TERMINAL:self.pending.pop(data['command_id'],None)
                self.event(msg)
            else:
                old=self.cache.get(key,{}).get('data',{})
                if old.get('run_id')==data['run_id'] and old.get('seq',-1)>=data['seq']:return
                # Resolved alerts are evicted rather than retained forever in gateway memory.
                if kind=='alert' and data['status']=='resolved':
                    self.cache.pop(key,None); self.dirty.discard(key); self.event(msg)
                else:
                    if kind=='alert' and key not in self.cache and sum(k.startswith('alerts/') for k in self.cache)>=self.cfg['gateway']['max_active_alerts']:
                        self.overflow=True; self.notify(); return
                    self.cache[key]=msg
                    if spec() and kind in ('robot_state','sample'):
                        trace('gateway_applied',kind=kind,run_id=data['run_id'],seq=data['seq'],pose=data.get('pose'),device_id=data.get('device_id'),values=data.get('values'))
                    if kind in ('alert','mission') and self.session:
                        # Preserve transitions; duplicate retained heartbeats were filtered above.
                        self.dirty.discard(key); self.event(msg)
                    else:self.dirty.add(key)
        self.notify()
    def event(self,msg):
        if not self.session:return
        if len(self.events)>=self.limit:self.overflow=True
        else:self.events.append(msg)
    def attach(self):
        with self.lock:
            if self.session:return False
            self.session=True; self.last_client=time.monotonic(); self.events.clear(); self.pending.clear(); self.overflow=False; self.dirty=set(self.cache);return True
    def detach(self):
        with self.lock:self.session=False; self.events.clear(); self.pending.clear(); self.last_client=0
    def alive(self):return self.online and self.bus.connected.is_set() and time.monotonic()-self.last_robot<=self.cfg['gateway']['robot_stale_s']
    def heartbeat(self):
        with self.lock:
            if self.session and self.alive() and time.monotonic()-self.last_client<self.cfg['missions']['operator_lease_s']:
                return self.bus.send(self.prefix+'/lease/godot',self.wire.make(operator_id='godot',expires_at=expiry(self.cfg['missions']['operator_lease_s'])))
        return False
    def command(self,request):
        with self.lock:
            if not self.session or not self.alive():raise ValueError('Robot unavailable')
            if set(request)!= {'type','command_id','op','params'}:raise ValueError('Invalid command envelope')
            cid=request['command_id']; msg=self.wire.make(command_id=cid,expires_at=expiry(self.cfg['missions']['admission_ttl_s']),op=request['op'],params=request['params']); self.contract.check('command',msg)
            if cid in self.pending:raise ValueError('Command already pending')
            if len(self.pending)>=self.limit:raise ValueError('Too many pending commands')
            self.last_client=time.monotonic()
            if not self.heartbeat():raise ValueError('Lease publish failed')
            self.pending[cid]=time.monotonic()+self.cfg['missions']['mission_timeout_s']+10
            if not self.bus.send(self.prefix+'/commands/godot',msg,1):self.pending.pop(cid,None);raise ValueError('MQTT publish failed')
            return {'type':'submitted','command_id':cid}
    def drain(self):
        with self.lock:
            now=time.monotonic()
            for cid,end in list(self.pending.items()):
                if now>end:self.pending.pop(cid);self.event({'type':'error','command_id':cid,'message':'ACK timeout; state unknown'})
            events=list(self.events); self.events.clear(); latest=[self.cache[k] for k in sorted(self.dirty) if k in self.cache];self.dirty.clear()
            availability=[m for m in latest if m['topic']=='availability/robot']
            return availability+events+[m for m in latest if m['topic']!='availability/robot'],self.overflow


def validate_rule(data,catalog):
    if not isinstance(data,dict):raise ValueError('Rule must be an object')
    fields={'id','name','description','enabled','priority','refActuator','action','condition','window','maxMinutes'}
    if set(data)!=fields:raise ValueError('Rule fields do not match the editor contract')
    if not re.fullmatch(r'urn:ngsi-ld:ControlRule:[A-Za-z0-9_-]{1,64}',str(data['id'])):raise ValueError('Invalid rule id')
    devices={d['entity_name']:d for d in catalog['devices']}; act=devices.get(data['refActuator'],{})
    if not act.get('commands') or data['action'] not in ('on','off'):raise ValueError('Invalid actuator/action')
    if type(data['enabled']) is not bool or not isinstance(data['name'],str) or not data['name'].strip() or len(data['name'])>128 or not isinstance(data['description'],str) or len(data['description'])>512:raise ValueError('Invalid rule metadata')
    def num(x,low,high):return type(x) in (int,float) and low<=x<=high
    if not num(data['priority'],0,100) or not num(data['maxMinutes'],0,1440):raise ValueError('Invalid priority/duration')
    c=data['condition']; w=data['window']
    if not isinstance(c,dict) or not isinstance(w,dict):raise ValueError('Invalid condition/window')
    if c:
        if set(c)!={'sensor','attribute','operator','trigger','release','holdMinutes'}:raise ValueError('Invalid condition fields')
        dev=devices.get(c['sensor'],{}); attrs={a['name'] for a in dev.get('attributes',[]) if a.get('type')=='Number'}
        if c['attribute'] not in attrs or c['operator'] not in ('above','below') or not all(num(c[k],-1e7,1e7) for k in ('trigger','release')) or not num(c['holdMinutes'],0,1440):raise ValueError('Invalid sensor condition')
        if (c['operator']=='above' and c['release']>c['trigger']) or (c['operator']=='below' and c['release']<c['trigger']):raise ValueError('Invalid hysteresis')
    if w and (set(w)!={'from','to'} or any(not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',str(v)) for v in w.values())):raise ValueError('Invalid time window')
    return data

def validate_automation(data,catalog):
    if not isinstance(data,dict) or set(data)!={'auto_inspection','auto_pick','automatic_by_rule'}:raise ValueError('Invalid automation fields')
    if type(data['auto_inspection']) is not bool or type(data['auto_pick']) is not bool:raise ValueError('Expected boolean permissions')
    kinds={'effect','packet_loss','frozen','noise'}; devices={d['device_id'] for d in catalog['devices']}; by=data['automatic_by_rule']
    if not isinstance(by,dict) or len(by)>len(kinds)*(len(devices)+1):raise ValueError('Invalid rule map')
    for key,action in by.items():
        parts=key.split(':')
        if parts[0] not in kinds or len(parts)>2 or (len(parts)==2 and parts[1] not in devices) or action not in ('inspect','pick','manual'):raise ValueError('Invalid rule or action: '+key)
    return data

def create_app(cfg=None,hub=None,token=None,results=None):
    cfg=cfg or load(); token=token or os.environ['OPERATOR_TOKEN']; hub=hub or Hub(cfg,Contract()); results=Path(results or os.environ.get('RESULTS_DIR','/results')); catalog=json.loads((ROOT/'infrastructure/fiware/catalog.json').read_text()); orion=Orion(cfg)
    @asynccontextmanager
    async def lifespan(app):
        hub.loop=asyncio.get_running_loop(); hub.wake=asyncio.Event(); hub.bus.start()
        try:yield
        finally:hub.bus.close();hub.loop=None
    app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
    @app.exception_handler(OrionError)
    async def orion_error(_request,exc):
        logging.error('%s',exc)
        return JSONResponse(status_code=502,content={'detail':str(exc)[:768]})
    def auth(request):
        if not hmac.compare_digest(request.headers.get('authorization',''),'Bearer '+token):raise HTTPException(401,'Unauthorized')
    def get_manifest():
        try:m=json.loads((results/'scene_manifest.json').read_text())
        except (OSError,ValueError):raise HTTPException(404,'Scene not available')
        if not hub.alive() or m['run_id']!=hub.run:raise HTTPException(404,'Scene belongs to an inactive run')
        return m
    @app.get('/health')
    def health():return {'mqtt':hub.bus.connected.is_set(),'robot':hub.alive()}
    @app.get('/config')
    def config(request:Request):
        auth(request);return {'visualization':cfg['visualization'],'zones':cfg['environment']['zones'],'missions':{k:cfg['missions'][k] for k in ('default_instruction','operator_lease_s','mission_timeout_s')},'devices':catalog['devices'],'faults':cfg['faults'],'gateway':{k:cfg['gateway'][k] for k in ('reconnect_s','robot_stale_s','max_scene_bytes')},'automatic_by_rule':cfg['rules']['automatic_by_rule']}
    @app.get('/scene')
    def scene(request:Request):auth(request);return get_manifest()
    @app.get('/scene/{run}.glb')
    def mesh(run:str,request:Request):
        auth(request); m=get_manifest()
        if not re.fullmatch(UUID,run) or run!=m['run_id']:raise HTTPException(404)
        return FileResponse(results/f'scene_{run}.glb',media_type='model/gltf-binary')
    @app.get('/preview')
    def preview(request:Request):
        auth(request)
        if not hub.alive():raise HTTPException(404,'Robot unavailable')
        p=results/f'preview_{hub.run}.jpg'
        if not p.is_file():raise HTTPException(404)
        return FileResponse(p,media_type='image/jpeg',headers={'Cache-Control':'no-store'})
    @app.get('/wrist')
    def wrist(request:Request):
        auth(request)
        if not hub.alive():raise HTTPException(404,'Robot unavailable')
        p=results/f'wrist_{hub.run}.jpg'
        if not p.is_file():raise HTTPException(404,'Wrist camera not available; enable diagnostic mode and run VLA')
        return FileResponse(p,media_type='image/jpeg',headers={'Cache-Control':'no-store'})
    @app.get('/automation/status')
    def automation_status(request:Request):
        auth(request)
        with hub.lock:
            m=hub.cache.get('mission/state',{}).get('data',{})
            return {'robot_online':hub.alive(),'mode':m.get('mode'),'state':m.get('state'),'reason':m.get('reason')}
    @app.get('/inspection/{name}')
    def inspection(name:str,request:Request):
        auth(request)
        if not re.fullmatch('inspection_'+UUID+r'\.jpg',name) or not (results/name).is_file():raise HTTPException(404)
        return FileResponse(results/name,media_type='image/jpeg')
    @app.get('/rules')
    def rules(request:Request):auth(request);return orion.call('GET','/v2/entities?type=ControlRule&options=keyValues&limit=1000')
    @app.put('/rules')
    async def save_rule(request:Request):
        auth(request);raw=await request.body()
        if len(raw)>cfg['mqtt']['max_payload_bytes']:raise HTTPException(413)
        try:data=validate_rule(json.loads(raw),catalog)
        except (ValueError,TypeError,KeyError) as exc:raise HTTPException(422,str(exc))
        fields=dict(data);rid=fields.pop('id');fields['refGreenhouse']=cfg['fiware']['greenhouse_id'];await asyncio.to_thread(orion.upsert,rid,'ControlRule',fields);return {'saved':rid}
    @app.get('/automation')
    def get_automation(request:Request):
        auth(request)
        twins=orion.call('GET','/v2/entities?type=DigitalTwin&options=keyValues&limit=100')
        twin=next((x for x in twins if x['id']=='urn:ngsi-ld:DigitalTwin:001'),{})
        return twin.get('robotAutomation',{'auto_inspection':cfg['missions']['auto_inspection'],'auto_pick':cfg['missions']['auto_pick'],'automatic_by_rule':cfg['rules']['automatic_by_rule']})
    @app.put('/automation')
    async def put_automation(request:Request):
        auth(request);raw=await request.body()
        if len(raw)>cfg['mqtt']['max_payload_bytes']:raise HTTPException(413)
        try:data=validate_automation(json.loads(raw),catalog)
        except (ValueError,TypeError,KeyError) as exc:raise HTTPException(422,str(exc))
        await asyncio.to_thread(orion.upsert,'urn:ngsi-ld:DigitalTwin:001','DigitalTwin',{'robotAutomation':data});return {'saved':True}
    @app.get('/history')
    def history(request:Request,minutes:int=60):
        auth(request); minutes=max(1,min(minutes,1440));
        with urlopen(cfg['fiware']['history']+f'/v1/series?minutos={minutes}&pontos=120',timeout=cfg['fiware']['request_timeout_s']+10) as r:return json.load(r)
    @app.websocket('/ws')
    async def ws(socket:WebSocket):
        if not hmac.compare_digest(socket.headers.get('authorization',''),'Bearer '+token) or not hub.attach():await socket.close(code=1008);return
        try:
            await socket.accept()
        except BaseException:
            hub.detach()
            raise
        # Cached availability and mission are delivered after the first health packet.
        async def sender():
            interval=cfg['gateway']['flush_interval_s']; heartbeat=cfg['missions']['operator_lease_s']/3; last=0
            while True:
                if time.monotonic()-hub.last_client>cfg['missions']['operator_lease_s']:return
                if time.monotonic()-last>=heartbeat:
                    last=time.monotonic();hub.heartbeat();await socket.send_json({'type':'health','mqtt':hub.bus.connected.is_set(),'robot':hub.alive(),'run_id':hub.run})
                hub.wake.clear();messages,overflow=hub.drain()
                if overflow:return
                for m in messages:await asyncio.wait_for(socket.send_json(m),cfg['gateway']['send_timeout_s'])
                try:await asyncio.wait_for(hub.wake.wait(),interval)
                except asyncio.TimeoutError:pass
        async def receiver():
            while True:
                raw=await socket.receive_text();obj=None
                if len(raw)>cfg['mqtt']['max_payload_bytes']:return
                try:
                    obj=json.loads(raw)
                    if obj=={'type':'heartbeat'}:hub.last_client=time.monotonic();continue
                    if not isinstance(obj,dict):raise ValueError('Expected object')
                    result=hub.command(obj)
                except Exception as exc:result={'type':'error','command_id':obj.get('command_id') if isinstance(locals().get('obj'),dict) else None,'message':str(exc)[:512]}
                with hub.lock:hub.event(result)
                hub.notify()
        tasks=[asyncio.create_task(sender()),asyncio.create_task(receiver())]
        try:
            await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
        finally:
            for t in tasks:t.cancel()
            # Release the lease/session even if the ASGI transport cancels cleanup.
            hub.detach()
            try:
                await asyncio.gather(*tasks,return_exceptions=True)
            finally:
                try:await socket.close()
                except (RuntimeError,WebSocketDisconnect):pass
    return app

def main():
    import uvicorn
    cfg=load();uvicorn.run(create_app(cfg),host='0.0.0.0',port=cfg['gateway']['port'],ws_max_size=cfg['mqtt']['max_payload_bytes'],workers=1)
if __name__=='__main__': main()
