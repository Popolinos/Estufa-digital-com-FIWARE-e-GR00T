"""Low-frequency Orion projection, outside the simulator thread."""
import logging, queue, time, signal, threading
from .common import load,Wire,Bus,Contract
from .rules import Orion

def main():
    cfg=load(); prefix=cfg['mqtt']['prefix']; wire=Wire(); contract=Contract(); orion=Orion(cfg); latest={}; lock=threading.Lock(); stop=threading.Event(); pending=queue.Queue(cfg['mqtt']['queue_events']); active_run=None; mission_seq={}
    def receive(topic,data,retained):
        nonlocal active_run
        if topic.endswith('/availability/robot'):
            if data.get('online'): active_run=data['run_id']
            return
        if data.get('run_id')!=active_run:return
        if topic.endswith('/robot/state'):
            contract.check('robot_state',data)
            with lock:latest['robot']=data
        elif topic.endswith('/policy/state'):
            contract.check('policy_state',data)
            with lock:latest['policy']=data
        elif topic.endswith('/mission/state'):
            contract.check('mission',data)
            if data['mission_id'] and data['seq']>mission_seq.get(data['mission_id'],-1):
                mission_seq[data['mission_id']]=data['seq']
                if len(mission_seq)>cfg['missions']['dedup_capacity']: mission_seq.pop(next(iter(mission_seq)))
                try:pending.put_nowait(data)
                except queue.Full:logging.error('Context mission queue full')
    bus=Bus(cfg,'gateway',wire,[(prefix+'/availability/robot',1),(prefix+'/robot/state',0),(prefix+'/policy/state',0),(prefix+'/mission/state',1)],receive,announce=False)
    signal.signal(signal.SIGTERM,lambda *_:stop.set()); signal.signal(signal.SIGINT,lambda *_:stop.set()); bus.start(); last={}; retry=None
    try:
        while not stop.wait(1/cfg['fiware']['robot_context_hz']):
            try:
                with lock:r=latest.get('robot'); p=latest.get('policy')
                if r and r['run_id']==active_run and r!=last:
                    fields={'pose':r['pose'],'jointPositions':r['joints'],'jointNames':r['joint_names'],'missionState':r['state'],'carriedObject':r['carried_object'] or '', 'target':r['target'] or {},'lastSeen':r['ts'],'runId':r['run_id'],'refGreenhouse':cfg['fiware']['greenhouse_id']}
                    if p and p['run_id']==r['run_id'] and p['inference_ms'] is not None:fields['inferenceLatency']=p['inference_ms']
                    orion.upsert('urn:ngsi-ld:Robot:001','Robot',fields); last=r
                for _ in range(cfg['mqtt']['queue_events']):
                    if retry is None:
                        try:retry=pending.get_nowait()
                        except queue.Empty:break
                    m=retry; orion.upsert('urn:ngsi-ld:Mission:'+m['mission_id'],'Mission',{'state':m['state'],'phase':m['phase'],'outcome':m['outcome'] or '', 'reason':m['reason'] or '', 'target':m['target'] or {},'runId':m['run_id'],'mode':m.get('mode','manual'),'evidenceFile':m.get('evidence_file') or '', 'lastSeen':m['ts'],'refGreenhouse':cfg['fiware']['greenhouse_id']}); retry=None
            except Exception:logging.exception('Context projection failed')
    finally:bus.close()
if __name__=='__main__':logging.basicConfig(level=logging.INFO); main()
