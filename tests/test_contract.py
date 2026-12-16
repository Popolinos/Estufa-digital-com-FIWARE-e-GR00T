import json
from pathlib import Path
from copy import deepcopy
import pytest
from jsonschema import Draft202012Validator, FormatChecker

SCHEMA = json.loads((Path(__file__).parents[1] / 'contracts/mqtt.schema.json').read_text())
BASE = {'v': 1, 'run_id': 'b68a3a30-5a61-42df-b21a-7940d8f238e4', 'seq': 1, 'ts': '2026-12-11T23:00:00Z'}
CMD = {**BASE, 'command_id': 'c68a3a30-5a61-42df-b21a-7940d8f238e4', 'expires_at': '2026-12-11T23:00:05Z', 'op': 'goto', 'params': {'target': {'table': 1, 'row': 2}}}

def valid(kind, data):
    return Draft202012Validator({'$schema': SCHEMA['$schema'], '$defs': SCHEMA['$defs'], '$ref': '#/$defs/' + kind}, format_checker=FormatChecker()).is_valid(data)

def test_schema():
    Draft202012Validator.check_schema(SCHEMA)

def test_legacy():
    assert valid('legacy_air', {'t': 27.4, 'h': 61.2})
    assert valid('legacy_cmd', {'on': ''})
    assert not valid('legacy_cmd', {'on': '', 'off': ''})
    assert valid('legacy_actuator', {'s': 'ON'})

def test_command():
    assert valid('command', CMD)
    invalid = deepcopy(CMD); invalid['params']['target']['table'] = 8
    assert not valid('command', invalid)
    invalid = deepcopy(CMD); invalid['op'] = 'abort'
    assert not valid('command', invalid)

def test_sample_device_binding():
    sample = {**BASE, 'device_id':'dht001','env_time_s':32400, 'clock_epoch':0,'sample_seq':1,'values':{'t':27.4,'h':61.2}}
    assert valid('sample', sample)
    sample['values'] = {'s':'ON'}
    assert not valid('sample', sample)

def test_bad_id():
    invalid = deepcopy(CMD); invalid['command_id'] = 'invalid'
    assert not valid('command', invalid)

def test_lease():
    assert valid('lease', {**BASE,'operator_id':'godot','expires_at':'2026-12-11T23:00:05Z'})
