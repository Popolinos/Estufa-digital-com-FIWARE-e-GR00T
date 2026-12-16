import json
import sys
from pathlib import Path
from urllib.parse import unquote
import yaml
import pytest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((ROOT / 'config.yaml').read_text())
COMPOSE = yaml.safe_load((ROOT / 'docker-compose.yml').read_text())
CATALOG = json.loads((ROOT / 'infrastructure/fiware/catalog.json').read_text())
TOPICS = yaml.safe_load((ROOT / 'contracts/topics.yaml').read_text())
SCHEMA = json.loads((ROOT / 'contracts/mqtt.schema.json').read_text())
sys.path.insert(0, str(ROOT / 'infrastructure/fiware'))
from provision import Provisioner


def test_versions_and_local_bindings():
    services = COMPOSE['services']
    assert services['orion']['image'] == 'quay.io/fiware/orion:4.1.0'
    assert services['iot-agent']['image'] == 'quay.io/fiware/iotagent-json:3.7.0-distroless'
    assert services['mosquitto']['image'] == 'eclipse-mosquitto:2.0.18'
    assert services['cygnus']['image'] == 'quay.io/fiware/cygnus-ngsi:3.11.0'
    assert services['mongo-db']['image'] == 'mongo:6.0'
    assert services['mysql-db']['image'] == 'mysql:8.0'
    assert all(p.startswith('127.0.0.1:') for s in services.values() for p in s.get('ports', []))
    assert 'ports' not in services['mongo-db'] and 'ports' not in services['mysql-db']
    assert 'estufa-simulada' not in services
    assert services['groot']['profiles'] == ['groot']
    assert 'ports' not in services['groot']
    assert services['simulation']['networks'] == ['default', 'vla']


def test_six_sectors_and_contract():
    devices = {d['device_id']: d for d in CATALOG['devices']}
    assert len(devices) == 18
    assert set(devices) == set(TOPICS['legacy_by_device']) == set(SCHEMA['$defs']['device_id']['enum'])
    assert [z['table'] for z in CFG['environment']['zones']] == list(range(1, 7))
    assert len({z['soil_sensor'] for z in CFG['environment']['zones']}) == 6
    assert len({z['irrigation_valve'] for z in CFG['environment']['zones']}) == 6
    Provisioner(CFG, CATALOG)
    for i in range(4, 7):
        for prefix, payload in [('solo', {'m': .25, 'a': 2055}), ('valv', {'s': 'ON'})]:
            device = f'{prefix}{i:03}'
            sample = {'v': 1, 'run_id': 'b68a3a30-5a61-42df-b21a-7940d8f238e4', 'seq': 1,
                      'ts': '2026-12-11T23:00:00Z', 'device_id': device, 'env_time_s': 1,
                      'clock_epoch': 0, 'sample_seq': 1, 'values': payload}
            validator = Draft202012Validator({'$defs': SCHEMA['$defs'], '$ref': '#/$defs/sample'})
            assert validator.is_valid(sample)
            sample['values'] = {'invalid': 1}
            assert not validator.is_valid(sample)


def test_profiles_and_original_policy():
    services = COMPOSE['services']
    for name in ('reference','greenhouse','greenhouse-friendly'):
        service = services[name]
        assert service['profiles'] == [name]
        assert service['command'][-1] == name
        assert 'graphics' in service['environment']['NVIDIA_DRIVER_CAPABILITIES']
        assert service['deploy']['resources']['reservations']['devices'][0]['driver'] == 'nvidia'
    assert CFG['groot']['server']['host'] == 'groot'
    assert CFG['groot']['server']['port'] == 5555
    assert CFG['groot']['checkpoint'] == 'nvidia/GR00T-N1.7-SimplerEnv-Fractal'
    assert CFG['visualization']['vla_camera'] == {'width': 320, 'height': 256, 'preserve_original': True}


def test_auth_init_and_acl():
    s = COMPOSE['services']
    assert s['mosquitto']['depends_on']['mqtt-init']['condition'] == 'service_completed_successfully'
    assert 'allow_anonymous false' in (ROOT / 'infrastructure/mosquitto/mosquitto.conf').read_text()
    acl = (ROOT / 'infrastructure/mosquitto/acl').read_text()
    assert 'topic write pel220/v1/commands/godot' in acl
    assert 'topic write pel220/v1/commands/rules' in acl
    assert 'topic readwrite #' not in acl
    assert s['iot-agent']['depends_on']['mosquitto']['condition'] == 'service_healthy'


class FakeFiware:
    def __init__(self):
        self.entities = {}; self.devices = {}; self.groups = []; self.subs = []; self.posts = 0

    def __call__(self, method, url, headers, body):
        path = unquote(url.split(':', 2)[-1].split('/', 1)[-1].split('?')[0])
        if method == 'GET':
            if path in ('version', 'iot/about'): return 200, {}
            if path == 'iot/services': return 200, {'services': self.groups}
            if path == 'v2/subscriptions': return 200, self.subs
            if path.startswith('v2/entities/'):
                item = self.entities.get(path.removeprefix('v2/entities/'))
            elif path.startswith('iot/devices/'):
                item = self.devices.get(path.removeprefix('iot/devices/'))
            else: raise AssertionError(path)
            return (200, item) if item is not None else (404, {})
        assert method == 'POST'
        self.posts += 1
        if path == 'v2/entities': self.entities[body['id']] = body
        elif path == 'iot/devices': self.devices[body['devices'][0]['device_id']] = body['devices'][0]
        elif path == 'iot/services': self.groups.extend(body['services'])
        elif path == 'v2/subscriptions': self.subs.append(body)
        else: raise AssertionError(path)
        return 201, None


def test_provision_repeat_is_idempotent():
    fake = FakeFiware()
    p = Provisioner(CFG, CATALOG, fake)
    p.run()
    assert len(fake.devices) == 18 and len(fake.groups) == len(fake.subs) == 1
    assert len([x for x in fake.entities.values() if x['type'] == 'GreenhouseZone']) == 6
    before = fake.posts
    p.run()
    assert fake.posts == before


def test_provision_fails_conflicting_device():
    fake = FakeFiware()
    fake.devices['dht001'] = {'entity_name': 'wrong', 'entity_type': 'AirSensor'}
    with pytest.raises(RuntimeError, match='conflicts'):
        Provisioner(CFG, CATALOG, fake).run()


def test_provision_fails_http_error():
    p = Provisioner(CFG, CATALOG, lambda *args: (500, 'error'))
    with pytest.raises(RuntimeError, match='HTTP 500'):
        p.call('POST', 'http://fake/endpoint', {})
