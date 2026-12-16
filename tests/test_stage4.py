import copy, json, struct, time, uuid
from pathlib import Path
from types import SimpleNamespace as NS
import threading
import numpy as np
import pytest, yaml
from fastapi.testclient import TestClient
from unified import common
ROOT=Path(__file__).resolve().parents[1]; common.ROOT=ROOT
from unified.common import Wire, Contract
from unified.scene_export import GLB, C, position, rotation, export_scene
from gateway import app as gateway
CFG=yaml.safe_load((ROOT/'config.yaml').read_text())
CAT=json.loads((ROOT/'infrastructure/fiware/catalog.json').read_text())

class Bus:
    def __init__(self,*args,**kwargs):self.sent=[];self.connected=threading.Event();self.connected.set()
    def start(self):pass
    def close(self):pass
    def send(self,topic,obj,qos=0,retain=False):self.sent.append((topic,copy.deepcopy(obj),qos,retain));return self.connected.is_set()

def hub(cfg=None):
    h=gateway.Hub(cfg or CFG,Contract(),Bus);w=Wire();h.receive(h.prefix+'/availability/robot',w.make(module='robot',online=True,detail=None),False);return h,w

def req(op='goto',params=None):return {'type':'command','command_id':str(uuid.uuid4()),'op':op,'params':params if params is not None else {'target':{'table':1,'row':2}}}

def test_gateway_admission_schema_lease_and_ack():
    h,w=hub();assert h.attach();assert not h.attach()
    msg=req(); assert h.command(msg)['command_id']==msg['command_id']; lease,command=h.bus.sent[-2:]; assert lease[0].endswith('/lease/godot') and command[0].endswith('/commands/godot');assert command[2]==1 and command[3] is False;Contract().check('command',command[1]);assert command[1]['run_id']==w.run_id
    with pytest.raises(Exception):h.command(req(params={'target':{'table':8,'row':1}}))
    with pytest.raises(ValueError):h.command(msg)
    h.receive(h.prefix+'/acks/'+msg['command_id'],w.make(command_id=msg['command_id'],mission_id=msg['command_id'],status='accepted',reason=None),False)
    h.receive(h.prefix+'/acks/'+msg['command_id'],w.make(command_id=msg['command_id'],mission_id=msg['command_id'],status='succeeded',reason=None),False)
    out,overflow=h.drain();assert not overflow and [m['data']['status'] for m in out if m['topic'].startswith('acks/')]==['accepted','succeeded'];assert not h.pending
    h.detach();assert not h.heartbeat()

def test_gateway_coalesces_telemetry_and_rejects_previous_run():
    h,w=hub();h.attach()
    for i in range(100):h.receive(h.prefix+'/environment/sample/dht001',w.make(device_id='dht001',env_time_s=i,clock_epoch=0,values={'t':20+i,'h':50},sample_seq=i),False)
    out,overflow=h.drain();assert not overflow; samples=[m for m in out if m['topic'].startswith('environment/')];assert len(samples)==1 and samples[0]['data']['sample_seq']==99
    new=Wire();h.receive(h.prefix+'/availability/robot',new.make(module='robot',online=True,detail=None),False)
    h.receive(h.prefix+'/environment/sample/dht001',w.make(device_id='dht001',env_time_s=101,clock_epoch=0,values={'t':21,'h':50},sample_seq=101),False)
    assert 'environment/sample/dht001' not in h.cache;h.last_robot-=100;assert not h.heartbeat()
    with pytest.raises(ValueError):h.command(req())

def test_reliable_mission_transitions_not_coalesced():
    h,w=hub();h.attach();mid=str(uuid.uuid4())
    for state in ['running','paused','running','done']:
        msg=w.make(mission_id=mid,command_id=mid,state=state,phase='holding',target=None,outcome='success' if state=='done' else None,reason=None,mode='manual',evidence_file=None)
        h.receive(h.prefix+'/mission/state',msg,False)
    out,overflow=h.drain();assert not overflow;assert [m['data']['state'] for m in out if m['topic']=='mission/state']==['running','paused','running','done']

def test_gateway_reliable_overflow_and_session_expiry():
    cfg=copy.deepcopy(CFG);cfg['gateway']['max_client_queue']=2;h,w=hub(cfg);h.attach()
    for _ in range(3):h.event({'type':'error'})
    out,overflow=h.drain();assert overflow and len([m for m in out if m['type']=='error'])==2
    h.last_client-=100;assert not h.heartbeat()

def test_rule_validation_preserves_original_fields():
    original=CAT['example_rules'][0]
    raw={k:v['value'] for k,v in original.items() if isinstance(v,dict) and k in {'name','description','enabled','priority','refActuator','action','condition','window','maxMinutes'}};raw['id']=original['id'];assert gateway.validate_rule(raw,CAT)==raw
    raw['refActuator']='invalid';pytest.raises(ValueError,gateway.validate_rule,raw,CAT)

def pose(p=(0,0,0),q=(1,0,0,0),local=None):return NS(p=p,q=q,to_transformation_matrix=lambda:np.eye(4) if local is None else local)
def actor(name,kind='box'):
    shape=NS(material=NS(base_color=[.2,.5,.6,1]),mesh=NS(vertices=[[0,0,0],[1,0,0],[0,1,0]],indices=[0,1,2]));b=NS(type=kind,half_lengths=[.5,.5,.5],scale=[.5,.5,.5],local_pose=pose(),get_render_shapes=lambda:[shape]);return NS(name=name,pose=pose((1,2,3)),get_visual_bodies=lambda:[b])
def glb_document(raw):
    magic,version,size=struct.unpack_from('<4sII',raw);assert magic==b'glTF' and version==2 and size==len(raw);n,tag=struct.unpack_from('<I4s',raw,12);assert tag==b'JSON';return json.loads(raw[20:20+n])

def test_coordinate_transform_glb_and_manifest(tmp_path):
    assert position([1,2,3])==[1,3,-2];assert np.linalg.det(C)==pytest.approx(1);assert rotation([.707,0,0,.707])==[0,.707,0,.707]
    a=actor('robot_link');b=actor('gr_demo_1_1','mesh');s=actor('floor');env=NS(world='greenhouse',robot=NS(get_links=lambda:[a]),candidates=lambda:[b],actors=[s],mp={'tables':{1:{'center':[0,1,.8],'half_size':[1,.5],'rows':{1:{'demo_object':b.name,'object_position':[0,1,.9]}}}}});rid=str(uuid.uuid4());export_scene(env,rid,tmp_path,1_000_000);m=json.loads((tmp_path/'scene_manifest.json').read_text());assert set(m['nodes'])=={a.name,b.name} and len(m['tables'])==1 and not m['warnings'];raw=(tmp_path/m['file']).read_bytes();doc=glb_document(raw);assert len(doc['nodes'])==3 and doc['nodes'][0]['translation']==[1,3,-2];assert len(doc['materials'])==1;assert m['bytes']==len(raw)
    for view in doc['bufferViews']:assert view['byteOffset']%4==0 and view['byteOffset']+view['byteLength']<=doc['buffers'][0]['byteLength']

def test_glb_limit_and_bad_mesh_report(tmp_path):
    g=GLB();ok,errors=g.actor(actor('unknown','unknown'),'n');assert not ok and errors
    env=NS(world='greenhouse',robot=NS(get_links=lambda:[actor('robot_link')]),candidates=lambda:[],actors=[],mp={'tables':{}})
    with pytest.raises(RuntimeError,match='limit'):export_scene(env,str(uuid.uuid4()),tmp_path,1)
    assert not (tmp_path/'scene_manifest.json').exists()

def test_authenticated_http_and_websocket(tmp_path):
    h,w=hub();app=gateway.create_app(CFG,h,'test-token',tmp_path);headers={'Authorization':'Bearer test-token'}
    with TestClient(app) as client:
        assert client.get('/config').status_code==401
        assert client.get('/config',headers=headers).json()['visualization']['vla_camera']['width']==320
        assert client.get('/scene',headers=headers).status_code==404
        assert client.get('/inspection/other.jpg',headers=headers).status_code==404
        with client.websocket_connect('/ws',headers=headers) as ws:
            assert ws.receive_json()['type']=='health'
            ws.send_json({'type':'heartbeat'});message=req();ws.send_json(message)
            for _ in range(6):
                got=ws.receive_json()
                if got.get('type')=='submitted':break
            assert got['type']=='submitted' and got['command_id']==message['command_id']
        assert not h.session

def test_compose_gateway_local_and_doctor_fixed():
    s=yaml.safe_load((ROOT/'docker-compose.yml').read_text())['services'];assert s['gateway']['ports'][0].startswith('127.0.0.1:');assert 'OPERATOR_TOKEN' in s['gateway']['environment'];assert 'libxext6' in (ROOT/'infrastructure/doctor/Dockerfile').read_text();assert (ROOT/'godot/project.godot').is_file()

def test_automation_rule_map_is_validated():
    a={'auto_inspection':True,'auto_pick':False,'automatic_by_rule':{'packet_loss':'inspect','effect:valv006':'manual'}}
    assert gateway.validate_automation(a,CAT)==a
    a['automatic_by_rule']['effect:unknown']='pick';pytest.raises(ValueError,gateway.validate_automation,a,CAT)
