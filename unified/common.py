"""Shared wire contract and bounded MQTT transport."""
import json, os, time, uuid, threading, logging
from datetime import datetime, timezone
from pathlib import Path
import yaml
from jsonschema import Draft202012Validator, FormatChecker
ROOT = Path(os.getenv('PROJECT_ROOT', '/app'))
def load():
    from .science import configure
    return configure(yaml.safe_load((ROOT/'config.yaml').read_text()))
def utc(): return datetime.now(timezone.utc).isoformat()
def timestamp(s): return datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
class Wire:
    def __init__(self,run_id=None): self.run_id=run_id or str(uuid.uuid4()); self.seq=0; self.lock=threading.Lock()
    def make(self,**fields):
        with self.lock:
            self.seq+=1; return dict(v=1,run_id=self.run_id,seq=self.seq,ts=utc(),**fields)
class Contract:
    def __init__(self): self.defs=json.loads((ROOT/'contracts/mqtt.schema.json').read_text())['$defs']; self.validators={}
    def check(self,kind,obj):
        if kind not in self.validators: self.validators[kind]=Draft202012Validator({'$defs':self.defs,'$ref':'#/$defs/'+kind},format_checker=FormatChecker())
        self.validators[kind].validate(obj); return obj
class Bus:
    def __init__(self,cfg,role,wire,subscriptions,handler,disconnect=lambda:None,announce=True,initial_online=True):
        import paho.mqtt.client as mqtt
        self.cfg=cfg['mqtt']; self.prefix=cfg['mqtt']['prefix']; self.role=role; self.wire=wire; self.connected=threading.Event(); self.handler=handler; self.subscriptions=subscriptions; self.disconnect=disconnect; self.announce=announce; self.initial_online=initial_online
        self.client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id=f'estufa-{role}-{uuid.uuid4().hex[:8]}',protocol=mqtt.MQTTv311)
        self.client.username_pw_set(role,os.environ['MQTT_'+role.upper()+'_PASSWORD']); self.client.max_queued_messages_set(self.cfg['queue_events']); self.client.max_inflight_messages_set(20)
        if announce: self.client.will_set(self.prefix+'/availability/'+role,json.dumps(wire.make(module=role,online=False,detail='connection lost')),1,True)
        self.client.on_connect=self.on_connect; self.client.on_disconnect=self.on_disconnect; self.client.on_message=self.on_message
    def start(self):
        self.client.connect_async(self.cfg['host'],self.cfg['port'],self.cfg['keepalive_s']); self.client.loop_start()
    def on_connect(self,c,u,f,reason,p):
        if reason.is_failure: logging.error('MQTT connect: %s',reason); return
        for topic,qos in self.subscriptions: c.subscribe(topic,qos)
        self.connected.set()
        if self.announce: self.send(self.prefix+'/availability/'+self.role,self.wire.make(module=self.role,online=self.initial_online,detail=None if self.initial_online else "initializing"),1,True)
    def on_disconnect(self,*args): self.connected.clear(); self.disconnect()
    def on_message(self,c,u,m):
        try:
            if len(m.payload)>self.cfg['max_payload_bytes']: raise ValueError('Payload too large')
            data=json.loads(m.payload); self.handler(m.topic,data,m.retain)
        except Exception: logging.exception('Rejected inbound message on %s',m.topic)
    def send(self,topic,obj,qos=0,retain=False):
        if not self.connected.is_set(): return False
        payload=json.dumps(obj,separators=(',',':'),allow_nan=False)
        if len(payload.encode())>self.cfg['max_payload_bytes']: logging.error('Oversize %s',topic); return False
        rc=self.client.publish(topic,payload,qos,retain).rc
        if rc: logging.warning('Publish failed %s: %s',topic,rc)
        return rc==0
    def close(self):
        if self.announce and self.connected.is_set():
            msg=self.client.publish(self.prefix+'/availability/'+self.role,json.dumps(self.wire.make(module=self.role,online=False,detail='shutdown')),1,True)
            try: msg.wait_for_publish(timeout=2)
            except RuntimeError: pass
        self.client.disconnect(); self.client.loop_stop()
