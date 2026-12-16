"""Publish a deliberate synthetic sample and verify the legacy FIWARE path."""
import json
import os
import threading
import time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError
import paho.mqtt.client as mqtt
import yaml

cfg = yaml.safe_load(Path('/app/config.yaml').read_text())
settings = cfg['mqtt']; fiware = cfg['fiware']
connected = threading.Event(); published = threading.Event(); results = {}
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv5)
client.username_pw_set('esp32', os.environ['MQTT_ESP32_PASSWORD'])
def on_connect(client, userdata, flags, reason_code, properties):
    results['connect'] = reason_code
    connected.set()
def on_publish(client, userdata, mid, reason_code, properties):
    results['publish'] = reason_code
    published.set()
client.on_connect = on_connect
client.on_publish = on_publish
client.connect(settings['host'], settings['port'], keepalive=settings['keepalive_s'])
client.loop_start()
try:
    if not connected.wait(10) or results['connect'].is_failure:
        raise RuntimeError('MQTT authentication failed')
    # This is a diagnostic sample, not a measurement from the real simulation.
    payload = {'t': 27.4, 'h': 61.2}
    client.publish(f'/json/{settings["legacy_api_key"]}/dht001/attrs', json.dumps(payload), qos=1)
    if not published.wait(10) or results['publish'].is_failure:
        raise RuntimeError('MQTT sample rejected')
    published.clear()
    # Verify a sensor credential cannot issue operator commands.
    client.publish('pel220/v1/commands/godot', '{}', qos=1)
    if not published.wait(10) or not results['publish'].is_failure:
        raise RuntimeError('ACL unexpectedly allowed operator topic or no PUBACK received')
    url = f'{fiware["orion"]}/v2/entities/urn:ngsi-ld:AirSensor:001?type=AirSensor&options=keyValues'
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            req = Request(url, headers={'fiware-service': fiware['service'], 'fiware-servicepath': fiware['servicepath'], 'Content-Length':'0', 'Accept':'application/json'})
            with urlopen(req, timeout=5) as response:
                entity = json.load(response)
            if entity.get('temperature') == payload['t'] and entity.get('humidity') == payload['h']:
                print('MQTT authentication, ACL denial and legacy Orion telemetry verified')
                break
        except (URLError, OSError):
            pass
        time.sleep(1)
    else:
        raise RuntimeError('Orion did not receive the synthetic sample')
finally:
    client.disconnect()
    client.loop_stop()
