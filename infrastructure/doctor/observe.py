"""Read-only runtime checks and passive telemetry measurements (no commands/lease)."""
import argparse
import json
import math
import os
import threading
import time
from collections import defaultdict
from pathlib import Path
from urllib.request import Request, urlopen

import yaml


def p95(values):
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * .95) - 1)] if ordered else None


class SampleWindow:
    def __init__(self, prefix):
        self.prefix = prefix + '/'
        self.runs = set()
        self.run = None
        self.data = defaultdict(list)
        self.bad = 0
        self.lock = threading.Lock()

    def record(self, topic, payload, retained=False, now=None):
        if not topic.startswith(self.prefix):
            return
        key = topic[len(self.prefix):]
        try:
            value = json.loads(payload)
            run = value['run_id']
            if not isinstance(run, str):
                raise ValueError('Invalid run')
        except (ValueError, TypeError, KeyError):
            with self.lock:
                self.bad += 1
            return
        with self.lock:
            if key == 'availability/robot':
                if not retained and value.get('online') is True:
                    self.runs.add(run)
                    self.run = run
                elif not retained and run == self.run:
                    self.run = None
                return
            if retained:
                return
            # Keep only scalar measurement metadata, not the full scene transforms.
            fields = ('physics_time_s', 'mission_id', 'calls', 'actions', 'inference_ms', 'execution_ms')
            small = {k: value[k] for k in fields if k in value}
            if key == 'scene/state' and not isinstance(small.get('physics_time_s'), (int,float)):
                self.bad += 1
                return
            self.data[(run, key)].append((time.monotonic() if now is None else now, len(payload), small))

    def report(self, duration):
        with self.lock:
            run = self.run
            groups = {key: list(records) for (rid, key), records in self.data.items() if rid == run}
            runs = len(self.runs)
            bad = self.bad
        topics = {}
        for key, records in sorted(groups.items()):
            sizes = [r[1] for r in records]
            topics[key] = {'count': len(records), 'hz': round(len(records)/duration, 3),
                           'payload_p95_bytes': p95(sizes), 'payload_max_bytes': max(sizes)}
        scene = groups.get('scene/state', [])
        delta = scene[-1][2]['physics_time_s']-scene[0][2]['physics_time_s'] if len(scene)>1 else None
        elapsed = scene[-1][0]-scene[0][0] if len(scene)>1 else 0
        # Policy telemetry is throttled: repeated counters are not independent measurements.
        inf, exe = {}, {}
        for _, _, msg in groups.get('policy/state', []):
            mission = msg.get('mission_id')
            for counter, field, dest in [('calls','inference_ms',inf),('actions','execution_ms',exe)]:
                if msg.get(counter,0)>0 and isinstance(msg.get(field),(int,float)) and math.isfinite(msg[field]):
                    dest[(mission,msg[counter])] = msg[field]
        return {'run_id':run, 'stable_run':bool(run and runs==1), 'duration_s':round(duration,3),
                'invalid_messages':bad, 'topics':topics,
                'device_ids':sorted(k.rsplit('/',1)[1] for k in groups if k.startswith('environment/sample/')),
                'scene_distinct_physics_times':len({r[2]['physics_time_s'] for r in scene}),
                'rtf_observed':round(delta/elapsed,3) if delta is not None and elapsed>0 and delta>=0 else None,
                'inference_observed_count':len(inf), 'inference_observed_p95_ms':p95(inf.values()),
                'action_observed_count':len(exe), 'action_observed_p95_ms':p95(exe.values())}


def fetch(url, headers=None):
    with urlopen(Request(url, headers={"Accept":"application/json","Content-Length":"0",**(headers or {})}), timeout=5) as response:
        return json.load(response)


def checks(report, catalog, health, entities, manifest):
    devices={d['device_id'] for d in catalog['devices']}
    entity_ids={d['entity_name'] for d in catalog['devices']}
    present={e['id'] for e in entities}
    return {'stable_live_run':report['stable_run'], 'gateway_online':bool(health.get('mqtt') and health.get('robot')),
            'robot_telemetry':report['topics'].get('robot/state',{}).get('count',0)>0,
            'scene_telemetry':report['topics'].get('scene/state',{}).get('count',0)>0,
            'all_devices_sampled':devices <= set(report['device_ids']),
            'all_device_entities_present':entity_ids <= present,
            'scene_manifest_current':bool(report['run_id'] and manifest.get('run_id')==report['run_id'] and manifest.get('nodes') and manifest.get('bytes',0)>0),
            'valid_json_envelopes':report['invalid_messages']==0}


def main():
    import paho.mqtt.client as mqtt
    parser=argparse.ArgumentParser(); parser.add_argument('mode',choices=['check','bench']); parser.add_argument('seconds',type=float,nargs='?'); args=parser.parse_args()
    root=Path(os.getenv('PROJECT_ROOT','/app')); cfg=yaml.safe_load((root/'config.yaml').read_text()); settings=cfg['mqtt']; diag=cfg['diagnostics']
    seconds=args.seconds if args.seconds is not None else diag['check_window_s' if args.mode=='check' else 'benchmark_window_s']
    if not math.isfinite(seconds) or not 5<=seconds<=300: parser.error('Duration must be between 5 and 300 seconds')
    window=SampleWindow(settings['prefix']); ready=threading.Event(); disconnected=threading.Event()
    client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,protocol=mqtt.MQTTv5)
    client.username_pw_set('doctor',os.environ['MQTT_DOCTOR_PASSWORD'])
    subscriptions=['availability/robot','robot/state','scene/state','policy/state','environment/sample/+']
    def on_connect(c,u,f,reason,p):
        if not reason.is_failure: c.subscribe([(settings['prefix']+'/'+key,0) for key in subscriptions])
    def on_subscribe(c,u,mid,reasons,p):
        if not any(r.is_failure for r in reasons): ready.set()
    client.on_connect=on_connect; client.on_subscribe=on_subscribe
    client.on_message=lambda c,u,m: window.record(m.topic,m.payload,m.retain)
    client.on_disconnect=lambda *a: disconnected.set()
    client.connect(settings['host'],settings['port'],settings['keepalive_s']); client.loop_start()
    try:
        if not ready.wait(10): raise RuntimeError('MQTT subscription failed')
        start=time.monotonic(); disconnected.wait(seconds); report=window.report(time.monotonic()-start)
        report['mqtt_disconnected']=disconnected.is_set()
    finally:
        client.disconnect(); client.loop_stop()
    if args.mode=='check':
        base=f"http://{cfg['gateway']['host']}:{cfg['gateway']['port']}"; f=cfg['fiware']; errors={}
        def safe(name, fn, fallback):
            try: return fn()
            except Exception as exc: errors[name]=str(exc); return fallback
        health=safe('gateway',lambda:fetch(base+'/health'),{})
        manifest=safe('manifest',lambda:fetch(base+'/scene',{'Authorization':'Bearer '+os.environ['OPERATOR_TOKEN']}),{})
        entities=safe('orion',lambda:fetch(f['orion']+'/v2/entities?limit=1000&options=keyValues',{'fiware-service':f['service'],'fiware-servicepath':f['servicepath']}),[])
        catalog=json.loads((root/'infrastructure/fiware/catalog.json').read_text())
        report['checks']=checks(report,catalog,health,entities,manifest); report['http_errors']=errors; report['scene_warnings']=manifest.get('warnings',[])
    print(json.dumps(report,indent=2,allow_nan=False),flush=True)
    if report['mqtt_disconnected'] or not report['stable_run'] or (args.mode=='check' and not all(report['checks'].values())): raise SystemExit(1)


if __name__=='__main__': main()
