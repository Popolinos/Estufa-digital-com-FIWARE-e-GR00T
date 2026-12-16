"""Idempotent FIWARE bootstrap, independent of the physical simulator."""
import json
import time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from urllib.parse import quote
import yaml


def http(method, url, headers, body=None):
    headers = dict(headers)
    data = None
    if body is not None:
        headers['Content-Type'] = 'application/json'
        data = json.dumps(body).encode()
    headers['Content-Length'] = str(len(data or b''))
    headers['Accept'] = 'application/json'
    req = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(req, timeout=10) as response:
            code, text = response.status, response.read().decode()
    except HTTPError as exc:
        code, text = exc.code, exc.read().decode(errors='replace')
    try:
        return code, json.loads(text) if text else None
    except ValueError:
        return code, text


class Provisioner:
    def __init__(self, cfg, catalog, request=http):
        self.cfg = cfg['fiware']
        self.key = cfg['mqtt']['legacy_api_key']
        self.catalog = catalog
        self.zones = cfg["environment"]["zones"]
        self.validate_layout()
        self.request = request
        self.headers = {'fiware-service': self.cfg['service'],
                        'fiware-servicepath': self.cfg['servicepath']}
        self.orion = self.cfg['orion'].rstrip('/')
        self.iota = self.cfg['iot_agent'].rstrip('/')

    def validate_layout(self):
        by_id = {d['device_id']: d for d in self.catalog['devices']}
        if len(self.zones) != 6 or len(by_id) != 18:
            raise ValueError('Expected six zones and eighteen devices')
        for z in self.zones:
            for role in ('soil_sensor', 'irrigation_valve'):
                device = by_id[z[role]]
                bed = next(a['value'] for a in device['static_attributes'] if a['name'] == 'bed')
                if bed != z['id']:
                    raise ValueError('Zone catalog mismatch')
        if self.catalog['greenhouse']['id'] != self.cfg['greenhouse_id']:
            raise ValueError('Greenhouse identity mismatch')
        expected = [{'bed': z['id'], 'crop': z['crop']} for z in self.zones]
        if self.catalog['greenhouse']['beds']['value'] != expected:
            raise ValueError('Crop catalog mismatch; update static provisioning catalog explicitly')

    def call(self, method, url, body=None, allowed=(200, 201, 204)):
        status, payload = self.request(method, url, self.headers, body)
        if status not in allowed:
            raise RuntimeError(f'{method} {url}: HTTP {status}: {payload}')
        return status, payload

    def ready(self, url):
        deadline = time.monotonic() + self.cfg['provision_timeout_s']
        while time.monotonic() < deadline:
            try:
                status, _ = self.request('GET', url, {}, None)
                if status == 200:
                    return
            except (URLError, OSError, TimeoutError):
                pass
            time.sleep(2)
        raise RuntimeError(f'Service not ready: {url}')

    def entity(self, entity):
        url = f'{self.orion}/v2/entities/{quote(entity["id"], safe="")}?type={entity["type"]}'
        status, current = self.call('GET', url, allowed=(200, 404))
        if status == 404:
            self.call('POST', f'{self.orion}/v2/entities', entity)
        elif entity['type'] == 'Greenhouse' and current.get('beds', {}).get('value') != entity['beds']['value']:
            # Fail rather than overwriting an unrelated three-sector deployment.
            raise RuntimeError('Existing Greenhouse has a different sector layout; use the new project volumes or migrate explicitly')

    def run(self):
        self.ready(f'{self.orion}/version')
        self.ready(f'{self.iota}/iot/about')
        self.entity(self.catalog['greenhouse'])
        group = {'apikey': self.key, 'cbroker': self.orion, 'entity_type': 'Thing', 'resource': self.cfg['resource']}
        _, result = self.call('GET', f'{self.iota}/iot/services?limit=100')
        matches = [x for x in result['services'] if x.get('apikey') == self.key and x.get('resource') == group['resource']]
        if not matches:
            self.call('POST', f'{self.iota}/iot/services', {'services': [group]})
        elif any((x.get('cbroker') or x.get('cbHost')) not in (None, self.orion) for x in matches):
            raise RuntimeError('Existing IoT service points to another Context Broker')
        for raw in self.catalog['devices']:
            device = dict(raw, apikey=self.key)
            url = f'{self.iota}/iot/devices/{quote(device["device_id"], safe="")}'
            status, current = self.call('GET', url, allowed=(200, 404))
            if status == 404:
                self.call('POST', f'{self.iota}/iot/devices', {'devices': [device]})
            else:
                for key in ('entity_name', 'entity_type'):
                    if current.get(key) != device[key]:
                        raise RuntimeError(f'Device {device["device_id"]} conflicts on {key}')
            print(f'Device registered: {device["device_id"]}', flush=True)
        for z in self.zones:
            self.entity({'id': f'urn:ngsi-ld:GreenhouseZone:{z["id"]}', 'type': 'GreenhouseZone',
                         'table': {'type': 'Number', 'value': z['table']},
                         'crop': {'type': 'Text', 'value': z['crop']},
                         'refGreenhouse': {'type': 'Relationship', 'value': self.cfg['greenhouse_id']},
                         'refSoilSensor': {'type': 'Relationship', 'value': f'urn:ngsi-ld:SoilSensor:{z["table"]:03}'},
                         'refIrrigationValve': {'type': 'Relationship', 'value': f'urn:ngsi-ld:IrrigationValve:{z["table"]:03}'}})
        _, subscriptions = self.call('GET', f'{self.orion}/v2/subscriptions?limit=100')
        description = self.catalog['subscription_description']
        existing = [x for x in subscriptions if x.get('description') == description]
        if not existing:
            self.call('POST', f'{self.orion}/v2/subscriptions', {
                'description': description,
                'subject': {'entities': [{'idPattern': '.*', 'type': t} for t in self.catalog['history_types']],
                            'condition': {'attrs': self.catalog['history_attrs']}},
                'notification': {'http': {'url': self.cfg['cygnus']}, 'attrs': self.catalog['history_attrs'], 'attrsFormat': 'normalized'}})
        elif existing[0].get('notification', {}).get('http', {}).get('url') != self.cfg['cygnus']:
            raise RuntimeError('Existing history subscription has a different endpoint')
        if self.cfg['example_rules']:
            for rule in self.catalog['example_rules']:
                self.entity(rule)
        print('Provisioning complete', flush=True)


if __name__ == '__main__':
    root = Path(__file__).resolve().parent
    Provisioner(yaml.safe_load((root / 'config.yaml').read_text()),
                json.loads((root / 'catalog.json').read_text())).run()
