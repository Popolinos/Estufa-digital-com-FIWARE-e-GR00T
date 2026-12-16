"""Derive metrics from immutable raw traces. Blanks are missing, never synthetic samples."""
from __future__ import annotations
import argparse,bisect,csv,json,math,random,statistics,os
from collections import defaultdict
from pathlib import Path
from .horizon import planned as horizon_plan, verify_and_measure, rollup as horizon_rollup

def rows(path):
    if not path.exists():return []
    with path.open(newline='',encoding='utf-8') as f:return list(csv.DictReader(f))
def write(path,records,fields=None):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fields=fields or sorted({k for r in records for k in r})
    with path.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(records)
def jsonl(path):
    with path.open(encoding='utf-8') as f:
        for i,line in enumerate(f,1):
            try:yield json.loads(line)
            except ValueError as exc:raise ValueError(f'{path}:{i}: invalid JSON') from exc
def quantile(values,p):
    x=sorted(values)
    if not x:return None
    a=(len(x)-1)*p;i=int(a);return x[i]+(x[min(i+1,len(x)-1)]-x[i])*(a-i)
def wilson(k,n):
    if not n:return None,None
    z=1.95996398454;p=k/n;d=1+z*z/n
    m=(p+z*z/(2*n))/d;h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return max(0,m-h),min(1,m+h)
def bootstrap(vals,fn=statistics.median,seed=220,n=2000):
    if not vals:return None,None
    rng=random.Random(seed); estimates=[fn(rng.choices(vals,k=len(vals))) for _ in range(n)]
    return quantile(estimates,.025),quantile(estimates,.975)
def bootstrap_blocks(values, seed=220):
    if not values:return None,None
    rng=random.Random(seed)
    med=[statistics.median([x for block in rng.choices(values,k=len(values)) for x in block]) for _ in range(2000)]
    return quantile(med,.025),quantile(med,.975)
def elapsed(a,b):
    if not a or not b:return None
    d=(b['monotonic_ns']-a['monotonic_ns'])/1e9
    return d if d>=0 else None
def event(ev,name,cid=None):
    return next((e for e in ev if e['event']==name and (cid is None or e.get('command_id')==cid)),None)
def events(ev,name,cid=None):
    return [e for e in ev if e['event']==name and (cid is None or e.get('command_id')==cid)]
def number(x):
    try:y=float(x);return y if math.isfinite(y) else None
    except (ValueError,TypeError):return None
def stats(vals):
    vals=[v for v in vals if v is not None]
    lo,hi=bootstrap(vals)
    return dict(n=len(vals),median=quantile(vals,.5),p95=quantile(vals,.95),iqr=(quantile(vals,.75)-quantile(vals,.25)) if vals else None,median_ci_low=lo,median_ci_high=hi)
def partition(ev,cid,start,end):
    """Disjoint wall-clock intervals; pairs by command and call/kind; missing boundaries flagged."""
    if start is None or end is None or end<=start:return {}
    intervals=[];pending={}
    for e in ev:
        if e.get('command_id')!=cid:continue
        for prefix in ('inference','motion'):
            if e['event'] in (prefix+'_begin',prefix+'_end'):
                key=(prefix,e.get('call_id',e.get('kind')))
                if e['event'].endswith('_begin'):
                    if key in pending:return {}
                    pending[key]=e['monotonic_ns']
                else:
                    if key not in pending:return {}
                    a=pending.pop(key);b=e['monotonic_ns']
                    if b<a:return {}
                    if max(a,start)<min(b,end):intervals.append((max(a,start),min(b,end),prefix))
    if pending:return {}
    cuts=sorted({start,end,*[v for a,b,k in intervals for v in (a,b)]})
    result=dict(inference_only_s=0.,motion_only_s=0.,overlap_s=0.,remaining_s=0.)
    for a,b in zip(cuts,cuts[1:]):
        kinds={k for x,y,k in intervals if x<=a and y>=b}
        key='overlap_s' if len(kinds)==2 else 'inference_only_s' if kinds=={'inference'} else 'motion_only_s' if kinds=={'motion'} else 'remaining_s'
        result[key]+=(b-a)/1e9
    return result

def sync_metrics(ev,trial_id):
    begin=event(ev,'observation_begin');end=event(ev,'observation_end')
    if not begin or not end:return [],[]
    lo,hi=begin['monotonic_ns'],end['monotonic_ns']
    src=events(ev,'sim_pose');app=[e for e in events(ev,'gateway_applied') if e.get('kind')=='robot_state']
    pub={(e.get('run_id'),e.get('seq')):e for e in events(ev,'robot_published')}
    aidx=[e['monotonic_ns'] for e in src];bidx=[e['monotonic_ns'] for e in app]
    out=[]; matched=[]
    for t in range(lo,hi,100_000_000):
        i=bisect.bisect_right(aidx,t)-1;j=bisect.bisect_right(bidx,t)-1
        if i<0 or j<0:continue
        s,g=src[i],app[j];p=pub.get((g['run_id'],g['seq']))
        if not p or p.get('origin_ns') is None or p['origin_ns']>t:continue
        x,y,yaw=s['pose'];a,b,z=g['pose'];err=abs(math.degrees((yaw-z+math.pi)%(2*math.pi)-math.pi))
        out.append(dict(trial_id=trial_id,time_s=(t-lo)/1e9,position_error_m=math.hypot(x-a,y-b),yaw_error_deg=err,
                        age_s=(t-p['origin_ns'])/1e9,seq=g['seq'],sim_x=x,sim_y=y,gateway_x=a,gateway_y=b,layer='gateway_cache_not_Godot'))
    gen={(e.get('run_id'),e.get('seq')):e for e in events(ev,'sample_generated')}
    for g in events(ev,'gateway_applied'):
        if g.get('kind')!='sample' or not lo<=g['monotonic_ns']<=hi:continue
        p=gen.get((g.get('run_id'),g.get('seq')))
        if p:matched.append(dict(trial_id=trial_id,device_id=g['device_id'],seq=g['seq'],concordant=p['values']==g['values'],latency_s=elapsed(p,g)))
    return out,matched

def derive(s,ev,review):
    ex=s['experiment'];cond=s['condition'];tid=s['trial_id'];base=dict(trial_id=tid,experiment=ex,condition=cond,fruit=s.get('fruit'),pair_id=s.get('pair_id'),seed=s['seed'],position=s.get('position'),pilot=s['pilot'])
    base.update(horizon_plan(s))
    clocks={e.get('clock_fingerprint') for e in ev if e.get('clock_fingerprint')}
    if len(clocks)>1 or 'unverified' in clocks:return dict(base,eligible=False,status='clock_unverified',reason='incompatible/unverified host monotonic clocks')
    started=event(ev,'trial_started')
    if not started:return dict(base,eligible=False,status='not_run',reason=(event(ev,'trial_not_run') or event(ev,'setup_or_runtime_error') or {}).get('reason','no trial start'))
    row=dict(base,eligible=True,status='observed',success=None)
    primary=event(ev,'primary_command');cid=primary.get('command_id') if primary else None
    sent=event(ev,'command_published',cid) if cid else None
    received=event(ev,'command_received',cid) if cid else None
    verified=event(ev,'task_verified',cid) if cid else None
    finish=event(ev,'mission_finished',cid) if cid else None
    img=event(ev,'image_available',cid) if cid else None
    fault=event(ev,'fault_applied'); onset=fault or event(ev,'control_onset')
    begin=event(ev,'observation_begin');end=event(ev,'observation_end')
    alerts=[a for a in events(ev,'alert_open') if a.get('rule_id')=='packet_loss:dht001']
    detect=next((a for a in alerts if onset and a['monotonic_ns']>=onset['monotonic_ns'] and (not end or a['monotonic_ns']<=end['monotonic_ns'])),None)
    if sent:row['communication_s']=elapsed(sent,received)
    if finish:row.update(outcome=finish.get('outcome'),reason=finish.get('reason'))
    if verified and sent:row['response_s']=elapsed(sent,verified)
    row['command_id']=cid
    if received and verified:row.update(partition(ev,cid,received['monotonic_ns'],verified['monotonic_ns']))
    calls={e['call_id']:e for e in events(ev,'inference_begin',cid)} if cid else {}
    durations=[elapsed(calls.get(e.get('call_id')),e) for e in events(ev,'inference_end',cid)] if cid else []
    durations=[d for d in durations if d is not None]
    if durations:row.update(inference_calls=len(durations),inference_total_s=sum(durations),inference_median_s=statistics.median(durations))
    if ex=='E02':return row
    if ex=='E03':
        # All observed normal/control episodes are retained, including false positives.
        row.update(detected=bool(detect),detection_s=elapsed(fault,detect),fault_applied=bool(fault),baseline_alert=any(begin and a['monotonic_ns']<begin['monotonic_ns'] for a in alerts))
        removed=event(ev,'fault_removed')
        resolution=next((a for a in events(ev,'alert_resolved') if a.get('rule_id')=='packet_loss:dht001' and removed and a['monotonic_ns']>=removed['monotonic_ns']),None)
        row['recovery_s']=elapsed(removed,resolution)
        # No effective injection -> incomplete protocol, not a fabricated false negative.
        if not onset or not end:row.update(status='incomplete_protocol',eligible=False)
        else:row['success']=bool(detect) if cond=='loss' else not bool(detect)
    elif ex in ('E05','E06','E07'):
        judge=any(e.get('success') is True for e in events(ev,'pick_sample',cid)) if cid else False
        row.update(pick_verified=judge,success=bool(judge and verified and finish and finish['outcome']=='success' and row.get('response_s',1e9)<=60))
    elif ex=='E10':
        return verify_and_measure(s,ev,row,cid,sent,verified,finish)
    elif ex=='E04':
        arr=event(ev,'arrival',cid) if cid else None
        if arr:
            x,y,yaw=arr['pose'];a,b,z=arr['goal'];row['arrival_error_m']=math.hypot(x-a,y-b);row['arrival_error_deg']=abs(math.degrees((yaw-z+math.pi)%(2*math.pi)-math.pi))
        arrival=bool(arr and row['arrival_error_m']<=.25 and row['arrival_error_deg']<=15)
        lat=elapsed(arr,img)
        auto=bool(arrival and verified and img and lat is not None and lat<=10 and row.get('response_s',1e9)<=90)
        human=review.get(tid,'').lower().strip()
        row.update(arrival=arrival,image=bool(img),image_latency_s=lat,automated_success=auto,human_review=human or None,
                   success=(False if not auto else True if human=='yes' else False if human=='no' else None))
    elif ex=='E08':
        auto=[a for a in events(ev,'command_published') if a.get('source')=='rules' and a.get('op')=='pick']
        if onset:auto=[a for a in auto if a['monotonic_ns']>=onset['monotonic_ns']]
        correlated=[a for a in auto if detect and a.get('alert_id')==detect.get('alert_id')]
        row.update(detected=bool(detect),detection_s=elapsed(fault,detect),auto_count=len(auto),dispatch=bool(correlated),prescription_s=elapsed(detect,sent),
                   system_s=elapsed(fault,verified),image_latency_s=elapsed(verified,img),arrival=bool(cid and event(ev,'arrival',cid)),image=bool(img),
                   pick_verified=bool(cid and any(e.get('success') for e in events(ev,'pick_sample',cid))))
        if cond!='automatic':
            row['success']=not auto if onset and end else None
        else:
            row['action_success']=bool(fault and detect and len(auto)==1 and len(correlated)==1 and row['arrival'] and row['pick_verified'] and verified and finish and finish.get('outcome')=='success' and row.get('system_s') is not None and row['system_s']<=180)
            row['success']=bool(row['action_success'] and row.get('image_latency_s') is not None and row['image_latency_s']<=10)
    elif ex=='E09':
        nstart=sum(e.get('status')=='started' for e in events(ev,'ack_emitted',cid)) if cid else 0
        row['executions']=nstart;inject=event(ev,'link_interrupted')
        if cond=='duplicate':row.update(duplicate_sent=bool(event(ev,'duplicate_sent')),success=(nstart==1 and bool(event(ev,'duplicate_sent'))))
        elif cond=='disconnect':
            first=None;stop_at=None
            for e in events(ev,'sim_pose'):
                if not inject or e['monotonic_ns']<inject['monotonic_ns']:continue
                stable=max(abs(x) for x in e['base_velocity'])<=.01 and e['joint_speed_max']<=.05
                if stable:
                    if first is None:first=e
                    if e['physics_time_s']-first['physics_time_s']>=1.:stop_at=first;break
                else:first=None
            lat=elapsed(inject,stop_at)
            new_motion=sum(e['monotonic_ns']>inject['monotonic_ns'] for e in events(ev,'motion_begin',cid)) if inject else None
            row.update(stop_s=lat,interruption=bool(inject),rest_verified=stop_at is not None,new_motion_after_loss=new_motion,success=bool(lat is not None and lat<=5 and new_motion==0))
        else:row['success']=bool(finish and finish.get('outcome')=='success')
    return row

def summaries(trials):
    groups=defaultdict(list)
    for r in trials:
        if r.get('eligible'):groups[(r['experiment'],r['condition'],r.get('fruit') or '')].append(r)
    out=[]
    for (ex,cond,fruit),g in groups.items():
        observed=[r for r in g if r.get('success') is not None];k=sum(bool(r['success']) for r in observed);n=len(observed)
        lo,hi=wilson(k,n)
        out.append(dict(experiment=ex,condition=cond,fruit=fruit,metric='success',n=n,planned_observed=len(g),pending=len(g)-n,successes=k,rate=k/n if n else None,ci_low=lo,ci_high=hi))
        for metric in ('communication_s','response_s','detection_s','recovery_s','prescription_s','system_s','inference_total_s','inference_median_s','image_latency_s','stop_s','inference_only_s','motion_only_s','overlap_s','remaining_s','age_s','position_error_m','yaw_error_deg','update_hz','concordance'):
            vals=[number(r.get(metric)) for r in g];vals=[v for v in vals if v is not None]
            if vals:out.append(dict(experiment=ex,condition=cond,fruit=fruit,metric=metric,**stats(vals)))
        if ex=='E10':
            for metric in ('task_duration_s','inference_calls_started','inference_calls','inference_censored_calls','inference_observed_s','actions_executed'):
                vals=[number(r.get(metric)) for r in g];vals=[v for v in vals if v is not None]
                if vals:out.append(dict(experiment=ex,condition=cond,fruit=fruit,metric=metric,**stats(vals)))
    def proportion(ex,cond,metric,group,key):
        observed=[r for r in group if r.get(key) is not None];n=len(observed);k=sum(bool(r[key]) for r in observed)
        if n:
            lo,hi=wilson(k,n);out.append(dict(experiment=ex,condition=cond,metric=metric,n=n,successes=k,rate=k/n,ci_low=lo,ci_high=hi))
    for cond,metric in [('loss','sensitivity'),('normal','false_alarm_rate'),('disabled','disabled_alert_rate')]:
        proportion('E03',cond,metric,[r for r in trials if r.get('eligible') and r['experiment']=='E03' and r['condition']==cond],'detected')
    labelled=[r for r in trials if r.get('eligible') and r['experiment']=='E03' and r['condition'] in ('loss','normal')]
    tp=sum(r['condition']=='loss' and r.get('detected') is True for r in labelled)
    fp=sum(r['condition']=='normal' and r.get('detected') is True for r in labelled)
    fn=sum(r['condition']=='loss' and r.get('detected') is False for r in labelled)
    tn=sum(r['condition']=='normal' and r.get('detected') is False for r in labelled)
    if labelled:
        if tp+fp:
            lo,hi=wilson(tp,tp+fp)
            out.append(dict(experiment='E03',condition='normal/loss',metric='precision',n=tp+fp,successes=tp,rate=tp/(tp+fp),ci_low=lo,ci_high=hi))
        if 2*tp+fp+fn:
            out.append(dict(experiment='E03',condition='normal/loss',metric='f1',n=len(labelled),score=2*tp/(2*tp+fp+fn),tp=tp,fp=fp,fn=fn,tn=tn))
    proportion('E05','all','pick_success_overall',[r for r in trials if r.get('eligible') and r['experiment']=='E05'],'success')
    for metric,key in [('arrival_rate','arrival'),('image_delivery_rate','image'),('automated_success_rate','automated_success')]:
        proportion('E04','all',metric,[r for r in trials if r.get('eligible') and r['experiment']=='E04'],key)
    for key in ('detected','dispatch','arrival','pick_verified','action_success','image','success'):
        proportion('E08','automatic',key+'_rate',[r for r in trials if r.get('eligible') and r['experiment']=='E08' and r['condition']=='automatic'],key)
    for h in (1,3,8):
        for pos in ('fixed','shifted'):
            g=[r for r in trials if r.get('eligible') and r['experiment']=='E10' and r.get('n_action_steps')==h and r.get('position')==pos]
            proportion('E10',f'horizon_{h}/{pos}','pick_success_by_position',g,'success')
    return out
def paired(trials):
    out=[]
    def compare(a,b,label):
        aa={r['pair_id']:r for r in a if r.get('pair_id') and r.get('success') is not None}
        bb={r['pair_id']:r for r in b if r.get('pair_id') and r.get('success') is not None}
        keys=sorted(set(aa)&set(bb));d=[int(bb[k]['success'])-int(aa[k]['success']) for k in keys]
        if not d:return
        x=d.count(1);y=d.count(-1);m=x+y
        p=min(1,2*sum(math.comb(m,i) for i in range(min(x,y)+1))/2**m) if m else 1
        lo,hi=bootstrap(d,statistics.mean)
        out.append(dict(comparison=label,metric='delta_success_pp',n=len(d),value=100*statistics.mean(d),ci_low=100*lo,ci_high=100*hi,mcnemar_p_exploratory=p))
        times=[bb[k]['response_s']-aa[k]['response_s'] for k in keys if aa[k]['success'] and bb[k]['success'] and aa[k].get('response_s') is not None and bb[k].get('response_s') is not None]
        if times:
            lo,hi=bootstrap(times);out.append(dict(comparison=label,metric='delta_time_s',n=len(times),value=statistics.median(times),ci_low=lo,ci_high=hi))
    for c in ('fixed','shifted'):
        compare([r for r in trials if r['experiment']=='E06' and r['condition']==c],[r for r in trials if r['experiment']=='E05' and r['condition']==c],f'C1-C0 {c}')
    for c in ('camera','light'):
        compare([r for r in trials if r['experiment']=='E05' and r['condition']=='fixed'],[r for r in trials if r['experiment']=='E07' and r['condition']==c],f'{c}-nominal')
    for h1,h2 in ((1,3),(1,8),(3,8)):
        compare([r for r in trials if r['experiment']=='E10' and r.get('eligible') and r.get('n_action_steps')==h1],
                [r for r in trials if r['experiment']=='E10' and r.get('eligible') and r.get('n_action_steps')==h2],f'E10 H{h2}-H{h1}')
    return out

def analyze(folder,completed_only=False):
    folder=Path(folder);plan=json.loads((folder/'plan.json').read_text());out=folder/'analysis';out.mkdir(exist_ok=True)
    review_path=folder/'image_review.csv';review={r['trial_id']:r.get('legible','') for r in rows(review_path)}
    trials=[];all_events=[];telemetry=[];agreement=[];images=[];messages=[];connections=[];review_template=[]
    raw_tmp=out/'events.jsonl.tmp'
    with raw_tmp.open('w',encoding='utf-8') as event_file:
        for s in plan:
            d=folder.parent/s['trial_rel'];logs=list(d.glob('events_*.jsonl'))
            collection=None
            if completed_only:
                status_path=d/'status.json'
                collection=json.loads(status_path.read_text()) if status_path.exists() else {}
                if collection.get('status')!='collected' or collection.get('returncode')!=0:
                    trials.append(dict(trial_id=s['trial_id'],experiment=s['experiment'],condition=s['condition'],fruit=s.get('fruit'),seed=s['seed'],pilot=s['pilot'],eligible=False,
                                       status='incomplete_collection' if collection else 'not_run',collection_status=collection.get('status','pending'),**horizon_plan(s)))
                    continue
            try:ev=sorted([e for p in logs for e in jsonl(p)],key=lambda e:e['monotonic_ns'])
            except Exception as exc:trials.append(dict(trial_id=s['trial_id'],experiment=s['experiment'],condition=s['condition'],eligible=False,status='log_corrupt',reason=str(exc),**horizon_plan(s)));continue
            if s['experiment']!='E10':all_events.extend(ev)
            for e in ev:event_file.write(json.dumps(e,ensure_ascii=False)+'\n')
            if s['experiment']=='E01':
                messages.extend(rows(d/'messages.csv'));connections.extend(rows(d/'connections.csv'));continue
            r=derive(s,ev,review)
            if completed_only:r.update(collection_status='collected',elapsed_wall_s=collection.get('elapsed_wall_s'))
            trials.append(r)
            if s['experiment']=='E02' and r['eligible']:
                metrics,matched=sync_metrics(ev,s['trial_id']);telemetry.extend(metrics);agreement.extend(matched)
                begin=event(ev,'observation_begin');end=event(ev,'observation_end');duration=elapsed(begin,end)
                if metrics:
                    for k in ('age_s','position_error_m','yaw_error_deg'):r[k]=quantile([x[k] for x in metrics],.95)
                    r['update_hz']=len({x['seq'] for x in metrics})/duration if duration else None
                if matched:r['concordance']=sum(x['concordant'] for x in matched)/len(matched)
                r['sync_samples']=len(metrics)
            for e in events(ev,'image_available'):
                img=dict(trial_id=s['trial_id'],experiment=s['experiment'],path=str(Path(s['trial_rel'])/e['path']),sha256=e['sha256'],width=e['width'],height=e['height'],bytes=e['bytes'],legible=review.get(s['trial_id'],''))
                images.append(img)
                if s['experiment']=='E04':review_template.append(dict(trial_id=s['trial_id'],path=img['path'],legible=img['legible']))
    os.replace(raw_tmp,out/'events.jsonl')
    # Keep existing evaluations, append newly completed E04 image IDs.
    existing=rows(review_path)
    known={r['trial_id'] for r in existing}
    additional=[r for r in review_template if r['trial_id'] not in known]
    if additional or not review_path.exists():write(review_path,existing+additional,['trial_id','path','legible'])
    write(out/'trials.csv',trials);write(out/'telemetry.csv',telemetry);write(out/'state_agreement.csv',agreement)
    write(out/'snapshots.csv',images);write(out/'messages.csv',messages);write(out/'connections.csv',connections)
    aggregate=summaries(trials);pair=paired(trials)
    for profile in ('P0','P1','P2'):
        group=[r for r in messages if r['profile']==profile]
        vals=[];blocks=defaultdict(list)
        for r in group:
            if int(r['within_window'])>0:
                d=(int(r['received_ns'])-int(r['sent_ns']))/1e6;vals.append(d);blocks[r['block']].append(d)
        if group:
            result=stats(vals);result['median_ci_low'],result['median_ci_high']=bootstrap_blocks(list(blocks.values()))
            aggregate.append(dict(experiment='E01',condition=profile,metric='delivery_ms',**result))
            n=len(group);k=len(vals);lo,hi=wilson(k,n)
            aggregate.append(dict(experiment='E01',condition=profile,metric='unique_delivery',n=n,successes=k,rate=k/n,ci_low=lo,ci_high=hi,duplicates=sum(max(0,int(r['receipts'])-1) for r in group)))
        co=[number(r['latency_ns'])/1e6 for r in connections if r['profile']==profile and number(r['latency_ns']) is not None]
        if co:aggregate.append(dict(experiment='E01',condition=profile,metric='connection_ms',**stats(co)))
    write(out/'metrics.csv',aggregate);write(out/'paired.csv',pair)
    if any(r['experiment']=='E10' for r in trials):
        write(out/'E10_resumo.csv',horizon_rollup(trials))
    plots(out,trials,messages,connections,telemetry,aggregate,all_events,pair)
    print(f'Analysis: {out}; {len(trials)} planned simulator trials (including not run).')

def plots(out,trials,messages,connections,telemetry,aggregate,all_events,pair):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from collections import Counter
    def save(name):
        plt.tight_layout();plt.savefig(out/(name+'.pdf'));plt.savefig(out/(name+'.png'),dpi=160);plt.close()
    def bx(name,groups,unit):
        groups={k:v for k,v in groups.items() if v}
        if not groups:return
        plt.figure(figsize=(9,4));plt.boxplot(list(groups.values()),tick_labels=list(groups));plt.ylabel(unit);plt.xticks(rotation=25,ha='right');plt.grid(axis='y',alpha=.2);save(name)
    def rates(name,vals):
        if not vals:return
        plt.figure(figsize=(max(6,len(vals)*.7),4));labels=[];y=[];low=[];high=[]
        for label,k,n in vals:
            if not n:continue
            a,b=wilson(k,n);p=k/n
            labels.append(f'{label}\n{k}/{n}');y.append(100*p);low.append(max(0,100*(p-a)));high.append(max(0,100*(b-p)))
        if not labels:plt.close();return
        plt.bar(range(len(y)),y,yerr=[low,high],capsize=3,color='#357d7c');plt.xticks(range(len(y)),labels,rotation=25,ha='right');plt.ylabel('Sucesso (%)');plt.ylim(0,105);save(name)
    def completion(name,groups,metric):
        plt.figure(figsize=(8,4));any_data=False
        for label,g in groups.items():
            eligible=[r for r in g if r.get('success') is not None]
            times=sorted(r[metric] for r in eligible if r['success'] and r.get(metric) is not None)
            if not eligible:continue
            plt.step([0]+times,[0]+[(i+1)/len(eligible) for i in range(len(times))],where='post',label=label);any_data=True
        if not any_data:plt.close();return
        plt.xlabel('Tempo (s)');plt.ylabel('Fração de conclusão bem-sucedida');plt.ylim(0,1.02);plt.legend();save(name)
    e1=defaultdict(list);e1c=defaultdict(list)
    for r in messages:
        if int(r['within_window'])>0:e1[r['profile']].append((int(r['received_ns'])-int(r['sent_ns']))/1e6)
    for r in connections:
        if number(r.get('latency_ns')) is not None:e1c[r['profile']].append(float(r['latency_ns'])/1e6)
    bx('E01_entrega',e1,'Latência (ms)');bx('E01_conexao',e1c,'Conexão (ms)')
    if e1:
        plt.figure(figsize=(7,4))
        for p,v in e1.items():
            x=sorted(v);plt.step(x,[(i+1)/len(x) for i in range(len(x))],where='post',label=p)
        plt.xlabel('Latência (ms)');plt.ylabel('Fração de mensagens recebidas');plt.legend();save('E01_ecdf')
        rates('E01_taxa_entrega',[(p,len(v),sum(r['profile']==p for r in messages)) for p,v in e1.items()])
    tcond={r['trial_id']:r['condition'] for r in trials};groups=defaultdict(list)
    for t in telemetry:groups[(tcond.get(t['trial_id']),t['trial_id'])].append(t)
    if groups:
        plt.figure(figsize=(8,4))
        for (c,tid),g in groups.items():plt.plot([r['time_s'] for r in g],[r['age_s'] for r in g],alpha=.5,label=c if not any(l.get_label()==c for l in plt.gca().lines) else '_nolegend_')
        plt.xlabel('Tempo (s)');plt.ylabel('Idade da informação (s), cache gateway');plt.legend();save('E02_idade')
        for metric,unit in [('position_error_m','Erro (m)'),('yaw_error_deg','Erro angular (graus)'),('age_s','Idade (s)')]:
            gg=defaultdict(list)
            for (c,_),g in groups.items():gg[c].append(quantile([r[metric] for r in g],.95))
            bx('E02_'+metric,gg,'p95 por episódio — '+unit)
    for ex in ('E03','E04','E05','E06','E07','E08','E09'):
        g=[r for r in trials if r['experiment']==ex and r.get('eligible')]
        vals=defaultdict(list);ts=defaultdict(list)
        metric={'E03':'detection_s','E04':'response_s','E05':'response_s','E06':'response_s','E07':'response_s','E08':'system_s','E09':'stop_s'}[ex]
        for r in g:
            label=r['condition']+(' / '+r['fruit'] if r.get('fruit') else '')
            if r.get('success') is not None:vals[label].append(bool(r['success']))
            if r.get(metric) is not None:ts[label].append(r[metric])
        rates(ex+'_sucesso',[(k,sum(v),len(v)) for k,v in vals.items()])
        bx(ex+'_latencia',ts,'Tempo (s)')
        if ex in ('E05','E06','E07','E08'):
            gg=defaultdict(list)
            for r in g:
                if ex!='E08' or r['condition']=='automatic':gg[r['condition']].append(r)
            completion(ex+'_conclusao',gg,metric)
    hgroups={f'H={h}':[r for r in trials if r['experiment']=='E10' and r.get('eligible') and r.get('n_action_steps')==h] for h in (1,3,8)}
    if any(hgroups.values()):
        def observed(g):return [r for r in g if r.get('success') is not None]
        rates('E10_sucesso',[(h,sum(r['success'] is True for r in observed(g)),len(observed(g))) for h,g in hgroups.items()])
        sub=[]
        for h,g in hgroups.items():
            for p,label in [('fixed','nominal'),('shifted','deslocada')]:
                gg=[r for r in observed(g) if r.get('position')==p]
                sub.append((h+' / '+label,sum(r['success'] is True for r in gg),len(gg)))
        rates('E10_sucesso_posicao',sub)
        for metric,name,unit,only_success in [
            ('response_s','tempo_coleta','Tempo de coleta com sucesso (s)',True),
            ('task_duration_s','duracao','Duração da tentativa (s)',False),
            ('inference_calls_started','chamadas','Chamadas de inferência iniciadas',False),
            ('inference_observed_s','inferencia_acumulada','Tempo de inferência na tarefa (s)',False),
            ('actions_executed','acoes','Ações executadas',False)]:
            bx('E10_'+name,{h:[r[metric] for r in g if r.get(metric) is not None and (not only_success or r.get('success'))] for h,g in hgroups.items()},unit)
        completion('E10_conclusao',hgroups,'response_s')
    inference=defaultdict(list)
    for r in trials:
        if r['experiment']=='E05' and r.get('inference_median_s') is not None:inference[r['fruit']].append(1000*r['inference_median_s'])
    bx('E05_inferencia',inference,'Mediana por episódio (ms)')
    g=[r for r in trials if r['experiment']=='E03' and r.get('eligible') and r['condition'] in ('normal','loss')]
    if g:
        tn=sum(r['condition']=='normal' and not r.get('detected') for r in g);fp=sum(r['condition']=='normal' and r.get('detected') for r in g)
        fn=sum(r['condition']=='loss' and not r.get('detected') for r in g);tp=sum(r['condition']=='loss' and r.get('detected') for r in g)
        plt.figure(figsize=(5,4));plt.imshow([[tn,fp],[fn,tp]],cmap='Blues');plt.xticks([0,1],['Sem alerta','Alerta']);plt.yticks([0,1],['Normal','Falha'])
        for i,v in enumerate((tn,fp,fn,tp)):plt.text(i%2,i//2,v,ha='center',va='center')
        save('E03_matriz')
    g=[r for r in trials if r['experiment']=='E08' and r.get('eligible') and r['condition']=='automatic']
    if g:
        stages=['detected','dispatch','arrival','pick_verified','image','success'];remain=g[:];n=[]
        for k in stages:remain=[r for r in remain if r.get(k)];n.append(len(remain))
        plt.figure(figsize=(8,4));plt.bar(stages,n,color='#357d7c');plt.xticks(rotation=25,ha='right');plt.ylabel(f'Episódios (de {len(g)})');save('E08_funil')
    for ex in ('E05','E08'):
        g=[r for r in trials if r['experiment']==ex and r.get('success') and r.get('remaining_s') is not None]
        if g:
            # Show per-trial actual integrals, never sum independently computed medians.
            plt.figure(figsize=(9,4));bottom=[0]*len(g)
            for k in ('inference_only_s','motion_only_s','overlap_s','remaining_s'):
                y=[r[k] for r in g];plt.bar(range(len(g)),y,bottom=bottom,label=k);bottom=[a+b for a,b in zip(bottom,y)]
            plt.xlabel('Episódio concluído');plt.ylabel('Tempo no executor (s)');plt.legend(fontsize=8);save(ex+'_decomposicao')
    if pair:
        vals=[r for r in pair if r['metric']=='delta_success_pp']
        if vals:
            plt.figure(figsize=(8,4));y=[r['value'] for r in vals]
            plt.errorbar(range(len(vals)),y,yerr=[[max(0,r['value']-r['ci_low']) for r in vals],[max(0,r['ci_high']-r['value']) for r in vals]],fmt='o',capsize=4)
            plt.axhline(0,color='gray',ls='--');plt.xticks(range(len(vals)),[r['comparison'] for r in vals],rotation=25,ha='right');plt.ylabel('Diferença de sucesso (p.p.)');save('comparacoes_pareadas')
    for metric,unit in [('position_error_m','Erro de posição (m)'),('yaw_error_deg','Erro de orientação (graus)')]:
        if groups:
            plt.figure(figsize=(8,4))
            for (condition,tid),values in groups.items():
                plt.plot([r['time_s'] for r in values],[r[metric] for r in values],alpha=.5,label=condition if not any(l.get_label()==condition for l in plt.gca().lines) else '_nolegend_')
            plt.xlabel('Tempo (s)');plt.ylabel(unit);plt.legend();save('E02_serie_'+metric)
    for ex in ('E03','E08','E09'):
        valid=sorted([r for r in trials if r['experiment']==ex and r.get('eligible') and r['condition'] in ('loss','automatic','disconnect')],key=lambda r:r['trial_id'])
        if not valid:continue
        tid=valid[0]['trial_id'];kinds=['fault_applied','alert_open','command_published','command_received','arrival','task_verified','image_available','fault_removed','alert_resolved','link_interrupted','link_restore_requested','mission_finished']
        ev=[e for e in all_events if e['trial_id']==tid and e['event'] in kinds]
        if not ev:continue
        # Omit routine setup commands from before the intervention.
        f=event(ev,'fault_applied') or event(ev,'link_interrupted') or ev[0];t0=f['monotonic_ns']
        ev=[e for e in ev if e['monotonic_ns']>=t0 and (e['event'] not in ('alert_open','alert_resolved') or e.get('rule_id')=='packet_loss:dht001')]
        if not ev:continue
        plt.figure(figsize=(10,5))
        for e in ev:plt.scatter((e['monotonic_ns']-t0)/1e9,kinds.index(e['event']),s=20,color='#357d7c')
        plt.yticks(range(len(kinds)),kinds,fontsize=8);plt.xlabel('Tempo desde o evento inicial (s)');plt.grid(axis='x',alpha=.2);save(ex+'_cronologia')
    for ex,kind in [('E04','trajectory'),('E09','velocity')]:
        candidates=sorted([r for r in trials if r['experiment']==ex and r.get('eligible')],key=lambda r:r['trial_id'])
        if not candidates:continue
        # Predetermined first ID in each success class, including failures.
        for success in (True,False):
            row=next((r for r in candidates if r.get('success')==success),None)
            if not row:continue
            p=[e for e in all_events if e['trial_id']==row['trial_id'] and e['event']=='sim_pose']
            if not p:continue
            plt.figure(figsize=(7,4))
            if kind=='trajectory':
                plt.plot([r['pose'][0] for r in p],[r['pose'][1] for r in p]);plt.xlabel('x (m)');plt.ylabel('y (m)');plt.axis('equal')
            else:
                t0=p[0]['monotonic_ns'];plt.plot([(r['monotonic_ns']-t0)/1e9 for r in p],[r['joint_speed_max'] for r in p],label='juntas')
                plt.plot([(r['monotonic_ns']-t0)/1e9 for r in p],[abs(r['base_velocity'][0]) for r in p],label='base (m/s)')
                plt.xlabel('Tempo (s)');plt.ylabel('Velocidade (unidades indicadas)');plt.legend()
            save(ex+'_'+kind+'_'+str(success).lower())

def main():
    ap=argparse.ArgumentParser();ap.add_argument('name');args=ap.parse_args()
    if '/' in args.name or '..' in args.name:ap.error('invalid campaign')
    import os
    import fcntl
    folder=Path(os.getenv('SCIENCE_RESULTS','/science'))/args.name
    if not (folder/'plan.json').is_file():ap.error('campaign plan not found')
    with (folder/'.analysis.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        analyze(folder,completed_only=True)
if __name__=='__main__':main()
