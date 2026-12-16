"""Host orchestrator: deterministic plan, distinct Compose project, fresh scene per episode."""
from __future__ import annotations
import argparse,hashlib,json,os,platform,random,re,subprocess,sys,time,uuid
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
RESULTS=ROOT/'results'/'experiments'
EXPS=tuple('E%02d'%x for x in range(1,10))  # original --full profile; preserve it
ALL_EXPS=EXPS+('E10',)
HORIZONS=(1,3,8)
FRUITS={'apple':1,'eggplant':3,'banana':4}
SHORT_EXPS=('E03','E05','E08')
def dump(path,body):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(body,indent=2,ensure_ascii=False)+'\n');os.replace(tmp,path)
def plan(name,settings,selected,pilot=False):
    rng=random.Random(settings['seed']);out=[]
    def item(ex,cond,i,**kw):
        src=kw.pop('seed',settings['seed']+1000*int(ex[1:])+i)
        key=f'{ex}:{cond}:{i}:{kw.get("fruit","")}'
        tid=str(uuid.uuid5(uuid.NAMESPACE_URL,name+':'+key))
        timeout=kw.pop('timeout_s',{'E02':120,'E03':60,'E04':90,'E05':60,'E06':60,'E07':60,'E08':180,'E09':90}.get(ex,60))
        return dict(experiment=ex,condition=cond,rep=i,trial_id=tid,trial_rel=f'{name}/{ex}/{tid}',seed=src,
                    world='greenhouse-fruit' if ex in ('E05','E06','E07','E08','E10') else 'greenhouse',
                    timeout_s=timeout,startup_timeout_s=settings['startup_timeout_s'],pilot=pilot,baseline=settings['baseline'],**kw)
    def group(ex,conditions,n,**kw):
        batch=[item(ex,c,i,**kw) for c in conditions for i in range(n)]
        rng.shuffle(batch);out.extend(batch)
    n=settings['repeats_robot']; half=n//2
    if n<2 or n%2 or n%3:raise ValueError('repeats_robot must be divisible by 6')
    if 'E01' in selected:out.append(item('E01','profiles',0,blocks=1 if pilot else settings['mqtt_blocks'],messages_per_block=10 if pilot else settings['mqtt_messages'],connections=3 if pilot else settings['mqtt_connections']))
    if 'E02' in selected:group('E02',['static','moving'],1 if pilot else settings['repeats_sync'])
    if 'E03' in selected:group('E03',['normal','loss','disabled'],1 if pilot else settings['repeats_detection'])
    if 'E04' in selected:
        # zone distinguishes case identity in addition to repeat index
        group4=[item('E04',f'zone_{table}',i,zone=table,target={'table':table,'row':1}) for table in (1,2,3) for i in range(1 if pilot else n//3)]
        rng.shuffle(group4);out.extend(group4)
    pairs=[]; perturb=[]
    for fi,(fruit,table) in enumerate(FRUITS.items()):
        for cond in ('fixed','shifted'):
            for i in range(1 if pilot else settings.get('repeats_pick_per_position',half)):
                seed=settings['seed']+10000+fi*1000+(0 if cond=='fixed' else 500)+i
                r=random.Random(seed);offset=[0,0] if cond=='fixed' else [round(r.uniform(-.02,.02),6) for _ in range(2)]
                shared=dict(seed=seed,fruit=fruit,target={'table':table,'row':1},offset_xy=offset,pair_id=f'{fruit}:{cond}:{i}',position=cond)
                batch=[item(ex,cond,i,**shared) for ex in ('E05','E06') if ex in selected]
                if i%2:batch.reverse()
                if batch:pairs.append(batch)
                if cond=='fixed' and i<(1 if pilot else min(n//3,settings.get('repeats_pick_per_position',half))) and 'E07' in selected:
                    perturb.extend([item('E07','camera',i,pitch_delta_deg=5,**shared),item('E07','light',i,light_factor=.7,**shared)])
    rng.shuffle(pairs)
    for pair in pairs:out.extend(pair)
    rng.shuffle(perturb);out.extend(perturb)
    if 'E08' in selected:
        batch=[item('E08','automatic',i,fruit=f,target={'table':t,'row':1}) for f,t in FRUITS.items() for i in range(1 if pilot else settings.get('repeats_integrated_per_fruit',n//3))]
        batch += [item('E08',c,i,fruit='apple',target={'table':1,'row':1}) for c in ('normal','disabled') for i in range(1 if pilot else settings.get('repeats_integrated_control',3))]
        rng.shuffle(batch);out.extend(batch)
    if 'E09' in selected:group('E09',['control','duplicate','disconnect'],1 if pilot else settings['repeats_reliability'],target={'table':3,'row':1})
    if 'E10' in selected:
        # Thirty matched scenarios, each run at all three horizons. One pilot
        # triplet is separate and never enters the definitive sample.
        from itertools import permutations
        hrng=random.Random(settings['seed']+100_010+(1_000_000 if pilot else 0))
        scenario_ids=list(range(1 if pilot else 30))
        hrng.shuffle(scenario_ids)
        orders=list(permutations(HORIZONS))*(1 if pilot else 5)
        hrng.shuffle(orders)
        for block,rep in enumerate(scenario_ids):
            seed=settings['seed']+200_010+rep+(1_000_000 if pilot else 0)
            position='fixed' if rep<15 else 'shifted'
            srng=random.Random(seed)
            offset=[0,0] if position=='fixed' else [round(srng.uniform(-.02,.02),6) for _ in range(2)]
            for index,h in enumerate(orders[block]):
                out.append(item('E10',f'horizon_{h}',rep,seed=seed,fruit='banana',
                                target={'table':FRUITS['banana'],'row':1},
                                pair_id=f'E10:banana:{rep:02d}',position=position,offset_xy=offset,
                                n_action_steps=h,block_order=block,within_block_order=index))
    assert len({x['trial_id'] for x in out})==len(out)
    return out

def run(args,settings,cases,folder):
    if not (ROOT/'.env').exists():raise SystemExit('Run bash tasks.sh setup first.')
    if (RESULTS/'active.json').exists():raise SystemExit('Another campaign or stale research stack exists. See README before clearing active.json.')
    base=['docker','compose','--project-directory',str(ROOT),'-f',str(ROOT/'docker-compose.yml')]
    # Refuse a second GPU simulation. Do not stop the user's normal project implicitly.
    if any(c['experiment']!='E01' for c in cases):
        active=subprocess.check_output(base+['--profile','integrated','--profile','reference','--profile','greenhouse','--profile','greenhouse-friendly','ps','--status','running','--services'],cwd=ROOT,text=True).splitlines()
        if set(active)&{'simulation','reference','greenhouse','greenhouse-friendly'}:
            raise SystemExit('Normal simulator running. Close Godot and run bash tasks.sh stop before starting the scientific campaign.')
    env=os.environ.copy();env.update({k:str(v) for k,v in settings['ports'].items()});env['SCIENCE_UID']=str(os.getuid());env['SCIENCE_GID']=str(os.getgid())
    runtime=folder/'runtime';runtime.mkdir(exist_ok=True);env['SCIENCE_RUNTIME_DIR']=str(runtime)
    project='estufa-science-'+hashlib.sha256(args.name.encode()).hexdigest()[:10]
    compose=base+['-p',project,'-f',str(ROOT/'experiments/compose.yml'),'--profile','integrated','--profile','science']
    def cmd(*opts,check=True,stdout=None):
        return subprocess.run(compose+list(opts),cwd=ROOT,env=env,check=check,stdout=stdout,stderr=subprocess.STDOUT if stdout else None)
    dump(folder/'compose_project.json',{'project':project,'ports':settings['ports'],'runtime':str(runtime)})
    need_sim=any(c['experiment']!='E01' for c in cases)
    from .live import LiveReport
    report=LiveReport(folder)
    def refresh():
        try:report.update()
        except Exception as exc:print(f'Partial report failed: {exc}; raw data preserved.',file=sys.stderr,flush=True)
    refresh()
    analyzed_through=0
    def publish_figures():
        analysis=cmd('run','--rm','-T','--no-deps','science-tools','python','-m','experiments.analyze',args.name,check=False)
        if analysis.returncode:print('Figure analysis failed; partial report and raw data preserved.',file=sys.stderr,flush=True)
        return analysis.returncode==0
    print(f'Partial report: {folder/"partial"/"index.html"}',flush=True)
    try:
        cmd('build','science-tools')
        if need_sim:
            cmd('up','-d','--build','mosquitto','orion','iot-agent','cygnus','historico','preparador')
            cmd('wait','preparador')
            cmd('build','simulation','rules','gateway')
            cmd('up','-d','--no-deps','--no-build','context')
        with (folder/'images.txt').open('w') as f:cmd('images',check=False,stdout=f)
        for i,c in enumerate(cases,1):
            dest=RESULTS/c['trial_rel'];dest.mkdir(parents=True,exist_ok=True)
            if (dest/'status.json').exists():continue
            print(f'[{i}/{len(cases)}] {c["experiment"]} {c["condition"]} {c.get("fruit","")}',flush=True)
            dump(dest/'trial.json',c);dump(RESULTS/'active.json',c)
            # No concurrent campaigns: active.json is intentionally a single pointer.
            code=1;wall_start=time.monotonic();utc_start=time.time()
            with (dest/'execution.log').open('w') as log:
                if c['experiment']=='E01':
                    code=cmd('run','--rm','-T','--no-deps','science-tools','python','-m','experiments.mqtt_bench',check=False,stdout=log).returncode
                else:
                    up=cmd('up','-d','--no-deps','--no-build','--force-recreate','simulation','rules','gateway',check=False,stdout=log)
                    if up.returncode==0:
                        code=cmd('run','--rm','-T','--no-deps','science-tools','python','-m','experiments.client',check=False,stdout=log).returncode
                    cmd('logs','--no-color','--tail','100','simulation','rules','gateway',check=False,stdout=log)
                    cmd('stop','simulation','rules','gateway',check=True,stdout=log)
            dump(dest/'status.json',{'returncode':code,'status':'collected' if code==0 else 'incomplete','elapsed_wall_s':time.monotonic()-wall_start,'started_unix_s':utc_start,'ended_unix_s':time.time()})
            refresh()
            if code!=0:print('Incomplete episode; inspect execution.log. No synthetic results.',flush=True)
            # Publication plots at each experiment boundary; no need to wait for E08.
            # The E05/E06 full plan is interleaved, so only emit when the entire
            # experiment has finished (not at each pair transition).
            periodic_e10=(c['experiment']=='E10' and c['within_block_order']==2 and (c['block_order']+1)%10==0)
            if periodic_e10 or not any(x['experiment']==c['experiment'] for x in cases[i:]):
                if publish_figures():analyzed_through=i
            if code!=0 and args.fail_fast:break
        if analyzed_through<i:publish_figures()
    finally:
        refresh()
        cmd('down','--remove-orphans',check=False)
        (RESULTS/'active.json').unlink(missing_ok=True)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('name');ap.add_argument('--only',help='explicit subset of experiments');ap.add_argument('--pilot',action='store_true')
    profile=ap.add_mutually_exclusive_group();profile.add_argument('--full',action='store_true',help='original sample sizes and all nine experiments unless --only is set');profile.add_argument('--short',action='store_true',help='short profile (default without --only)')
    ap.add_argument('--execute',action='store_true');ap.add_argument('--fail-fast',action='store_true')
    ap.add_argument('--settings',default=str(ROOT/'experiments/settings.json'))
    args=ap.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,50}',args.name):ap.error('invalid campaign name')
    if args.name.startswith('pilot-') and not args.pilot:ap.error('pilot- names require --pilot')
    if args.pilot and not args.name.startswith('pilot-'):ap.error('pilot campaign name must start with pilot-')
    explicit=args.only.upper().split(',') if args.only else None
    short=args.short or (not args.full and (explicit is None or set(explicit)<=set(SHORT_EXPS)))
    selected=explicit if explicit else list(SHORT_EXPS if short else EXPS)
    if short and not set(selected)<=set(SHORT_EXPS):ap.error('short profile contains E03,E05,E08; use --full --only for other tests')
    if 'E07' in selected and 'E05' not in selected:ap.error('E07 requires E05 nominal reference in same campaign')
    if not set(selected)<=set(ALL_EXPS):ap.error('invalid experiment list')
    settings=json.loads(Path(args.settings).read_text())
    if short:
        overrides=json.loads((ROOT/'experiments/short_profile.json').read_text())
        settings.update(overrides)
        if args.pilot:settings['seed']+=1_000_000
    for key in ('repeats_detection','repeats_pick_per_position','repeats_integrated_per_fruit','repeats_integrated_control'):
        if key in settings and (not isinstance(settings[key],int) or settings[key]<1):ap.error(f'{key}: positive integer required')
    cases=plan(args.name,settings,selected,args.pilot)
    print('Profile:', 'E10' if selected==['E10'] else 'short' if short else 'full/subset',flush=True)
    from collections import Counter
    print(json.dumps(dict(Counter(c['experiment'] for c in cases)),indent=2))
    if 'E10' in selected:print('E10 horizons:',json.dumps(dict(sorted(Counter(c['n_action_steps'] for c in cases if c['experiment']=='E10').items())),indent=2))
    if not args.execute:
        print('Plan only. Use --execute when ready.');return
    RESULTS.mkdir(parents=True,exist_ok=True)
    # flock is available on the user's Linux machine; lock is released on process exit.
    import fcntl
    with (RESULTS/'.campaign.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        folder=RESULTS/args.name
        if folder.exists():raise SystemExit('Campaign exists; choose a new name (raw files never overwritten).')
        folder.mkdir()
        code={}
        for d in ('unified','gateway','experiments','maps','contracts','simulation/baseline/worlds','simulation/baseline/robot'):
            for p in sorted((ROOT/d).rglob('*')):
                if p.is_file() and '__pycache__' not in p.parts:code[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest()
        article_files=('docs/artigo/main_etapa2_reduzida.tex','docs/artigo/referencias_etapa2_reduzida.bib') if short or 'E10' in selected else ('docs/artigo/main_etapa2.tex','docs/artigo/referencias_etapa2.bib')
        if 'E10' in selected:article_files+=('docs/artigo/experimento_e10.tex',)
        for f in ('config.yaml','docker-compose.yml','groot/revisions.lock',*article_files):
            code[f]=hashlib.sha256((ROOT/f).read_bytes()).hexdigest()
        host={}
        for k,command in [('gpu',['nvidia-smi','--query-gpu=name,driver_version,memory.total','--format=csv']),('docker',['docker','version','--format','{{.Server.Version}}']),('cpu',['lscpu'])]:
            try:host[k]=subprocess.check_output(command,text=True,stderr=subprocess.DEVNULL).strip()
            except Exception:host[k]=None
        dump(folder/'manifest.json',{'name':args.name,'profile':'E10' if selected==['E10'] else 'short' if short else 'full','pilot':args.pilot,'planned_trials':len(cases),'settings':settings,'file_sha256':code,'host':host,'platform':platform.platform(),'external_policy_seed_controlled':False,'clock':'host monotonic_ns; UTC ns retained'})
        # Capture the locally resolved GR00T snapshot if this is the managed deployment.
        for src,dest in ((ROOT/'.local/groot-state/model.json','groot-model.json'),
                         (ROOT/'.local/groot-source-commit.txt','groot-source-commit.txt'),
                         (ROOT/'results/runtime-manifest.json','runtime-manifest.json')):
            if src.is_file(): (folder/dest).write_bytes(src.read_bytes())
        dump(folder/'plan.json',cases)
        (folder/'config.snapshot.yaml').write_bytes((ROOT/'config.yaml').read_bytes())
        run(args,settings,cases,folder)
if __name__=='__main__':main()
