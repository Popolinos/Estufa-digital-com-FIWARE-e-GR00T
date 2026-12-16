"""Read-only, authenticated checks from the running gateway container."""
import json
import os
import sys
from collections import Counter
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from unified.common import load
from unified.rules import Orion


def main():
    cfg=load(); mode=sys.argv[1] if len(sys.argv)>1 else 'rules'
    if mode not in ('rules','scene'):raise SystemExit('Usage: diagnose rules|scene')
    base='http://127.0.0.1:'+str(cfg['gateway']['port'])
    headers={'Authorization':'Bearer '+os.environ['OPERATOR_TOKEN'],'Accept':'application/json','Content-Length':'0'}
    def get(path):
        try:
            with urlopen(Request(base+path,headers=headers),timeout=10) as r:return json.load(r)
        except HTTPError as exc:raise RuntimeError(f'Gateway GET {path}: HTTP {exc.code}: {exc.read(768).decode(errors="replace")}') from exc
    failed=False
    if mode=='rules':
        for name,call in [('Orion version',lambda:Orion(cfg).call('GET','/version')),('Orion ControlRule',lambda:Orion(cfg).call('GET','/v2/entities?type=ControlRule&options=keyValues&limit=1000')),('Gateway rules',lambda:get('/rules')),('Gateway automation',lambda:get('/automation')),('Robot automation status',lambda:get('/automation/status'))]:
            try:
                data=call()
                if isinstance(data,list):
                    print(f'{name}: {len(data)} rules')
                    for rule in data: print(' ',rule.get('id'), 'enabled='+str(rule.get('enabled')), 'active='+str(rule.get('active')))
                    if not data: print('  No rules returned. If examples are expected, run tasks.sh provision.');failed=True
                else: print(name+': '+json.dumps(data,ensure_ascii=False))
            except Exception as exc: print(f'{name}: FAIL: {exc}');failed=True
    else:
        try:
            manifest=get('/scene'); warnings=manifest.get('warnings',[])
            print(json.dumps({k:manifest[k] for k in ('run_id','world','bytes')},indent=2)); print(f'Moving nodes: {len(manifest.get("nodes",{}))}; export warnings: {len(warnings)}')
            for reason,n in Counter(s.split(': ',1)[-1] for s in warnings).most_common(20): print(f'  {n} x {reason}')
            failed=bool(warnings)
        except Exception as exc:print(f'Scene check failed: {exc}');failed=True
    if failed:raise SystemExit(1)

if __name__=='__main__':main()
