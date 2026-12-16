import json
from pathlib import Path
import yaml
from infrastructure.doctor.observe import SampleWindow, checks, p95

ROOT=Path(__file__).resolve().parents[1]

def record(w,key,run='current',retained=False,now=1,**data):
    w.record('pel220/v1/'+key,json.dumps(dict(run_id=run,**data)).encode(),retained,now)

def test_passive_metrics_ignore_stale_and_duplicate_policy_counters():
    w=SampleWindow('pel220/v1')
    record(w,'availability/robot','old',retained=True,online=True)
    record(w,'robot/state','old',physics_time_s=1)
    record(w,'availability/robot',online=True)
    record(w,'scene/state',now=1,physics_time_s=2)
    record(w,'scene/state',now=2,physics_time_s=2)
    record(w,'scene/state',now=3,physics_time_s=3)
    for calls,actions,inf,exe in [(1,1,100,50),(1,1,100,50),(2,2,400,80)]:
        record(w,'policy/state',mission_id='m',calls=calls,actions=actions,inference_ms=inf,execution_ms=exe)
    r=w.report(4)
    assert r['stable_run'] and 'robot/state' not in r['topics']
    assert r['topics']['scene/state']['hz']==.75 and r['scene_distinct_physics_times']==2 and r['rtf_observed']==.5
    assert r['inference_observed_count']==2 and r['inference_observed_p95_ms']==400
    assert r['action_observed_count']==2 and r['action_observed_p95_ms']==80
    assert p95([]) is None

def test_run_change_and_offline_not_accepted():
    w=SampleWindow('pel220/v1'); record(w,'availability/robot',online=True)
    record(w,'availability/robot','other',online=True)
    assert not w.report(10)['stable_run']
    record(w,'availability/robot','other',online=False)
    assert w.report(10)['run_id'] is None

def test_readiness_requires_current_manifest_and_all_devices():
    catalog=json.loads((ROOT/'infrastructure/fiware/catalog.json').read_text()); w=SampleWindow('pel220/v1')
    record(w,'availability/robot',online=True); record(w,'scene/state',physics_time_s=0); record(w,'robot/state')
    for d in catalog['devices']: record(w,'environment/sample/'+d['device_id'])
    report=w.report(20); health={'mqtt':True,'robot':True}; entities=[{'id':d['entity_name']} for d in catalog['devices']]; manifest={'run_id':'current','nodes':{'arm':'n'},'bytes':10}
    assert all(checks(report,catalog,health,entities,manifest).values())
    manifest['run_id']='old'; assert not checks(report,catalog,health,entities,manifest)['scene_manifest_current']
    report['device_ids'].pop(); assert not checks(report,catalog,health,entities,manifest)['all_devices_sampled']

def test_passive_doctor_acl_and_compose():
    acl=(ROOT/'infrastructure/mosquitto/acl').read_text().split('user doctor\n')[1]
    assert 'topic read pel220/v1/scene/state' in acl and 'topic write pel220/v1/commands/' not in acl
    env=yaml.safe_load((ROOT/'docker-compose.yml').read_text())['services']['tests']['environment']
    assert 'MQTT_DOCTOR_PASSWORD' in env and 'OPERATOR_TOKEN' in env
