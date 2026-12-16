"""E10 measurement-only helpers. Import only on the scientific runner."""
from collections import Counter
HORIZONS=(1,3,8)


def planned(s):
    if s['experiment']!='E10':return {}
    return {k:s.get(k) for k in ('n_action_steps','position','pair_id','rep','offset_xy','block_order','within_block_order')}


def verify_and_measure(s, ev, row, cid, sent, verified, finish):
    """An episode is only eligible if actual configuration and trace agree."""
    from .analyze import event,events,elapsed,quantile
    h=s['n_action_steps']
    row.update(planned(s))
    def invalid(reason):
        row.update(eligible=False,status='incomplete_protocol',reason=reason,success=None)
        return row
    if not (cid and sent and finish):
        return invalid('missing primary command or terminal mission event')
    pre=event(ev,'horizon_preflight')
    sel=event(ev,'horizon_selected',cid)
    val=event(ev,'horizon_validated',cid)
    if h not in HORIZONS or not all(e and e.get('n_action_steps')==h for e in (pre,sel,val)):
        return invalid('requested horizon not verified by warmup and actual policy')
    row['effective_n_action_steps']=val['n_action_steps']
    geom=event(ev,'initial_geometry')
    if not geom or geom.get('object_id')!='gr_banana_4_1':
        return invalid('banana initial geometry not verified')
    row['initial_object_position']=geom.get('object_position')
    row['initial_base_pose']=geom.get('base_pose')
    batches=events(ev,'horizon_batch',cid)
    if any(e.get('n_action_steps')!=h or e.get('decoded_actions')!=h for e in batches):
        return invalid('decoded action batch differs from requested horizon')
    end=finish['monotonic_ns']
    action=[e for e in events(ev,'horizon_action_executed',cid) if e['monotonic_ns']<=end]
    counts=Counter(e['call_id'] for e in action)
    batch_ids={e['call_id'] for e in batches}
    if not set(counts)<=batch_ids or any(n>h for n in counts.values()) or [e['action_index'] for e in action]!=list(range(1,len(action)+1)):
        return invalid('action execution trace inconsistent with policy batches')
    samples=events(ev,'pick_sample',cid)
    if any(e.get('object_id')!='gr_banana_4_1' for e in samples):
        return invalid('unexpected object in grasp trace')
    # Successful physical actions each produce a sample; no fabricated success
    # if the trace was incomplete or a step raised before sampling.
    if len(samples)!=len(action):
        return invalid('missing physical samples after executed actions')
    begins={e['call_id']:e for e in events(ev,'inference_begin',cid) if e['monotonic_ns']<=end}
    ends={e['call_id']:e for e in events(ev,'inference_end',cid) if e['monotonic_ns']<=end}
    durations=[elapsed(b,ends[i]) for i,b in begins.items() if i in ends]
    durations=[d for d in durations if d is not None]
    # Actual inference time observed within the task, including the portion
    # of a call still in flight when a time-out ended the episode.
    observed=sum(max(0,(min(end,ends[i]['monotonic_ns'])-b['monotonic_ns'])/1e9) if i in ends else
                 max(0,(end-b['monotonic_ns'])/1e9) for i,b in begins.items())
    duration=elapsed(sent,finish)
    response=elapsed(sent,verified)
    physical=any(e.get('success') is True for e in samples)
    row.update(pick_verified=physical,success=bool(physical and verified and finish.get('outcome')=='success' and response is not None and response<=60),
               task_duration_s=duration,actions_executed=len(action),inference_calls_started=len(begins),
               inference_calls=len(durations),inference_censored_calls=len(begins)-len(durations),
               inference_total_s=sum(durations),inference_observed_s=observed,
               inference_median_s=quantile(durations,.5),decoded_batches=len(batches))
    if not row['success']:row['response_s']=None
    return row


def rollup(trials):
    """Explicit denominators and group completion; safe for a partial campaign."""
    from .analyze import wilson,quantile
    result=[]
    for h in HORIZONS:
        g=[r for r in trials if r['experiment']=='E10' and r.get('n_action_steps')==h]
        if not g:continue
        v=[r for r in g if r.get('eligible') and r.get('success') is not None]
        k=sum(r['success'] is True for r in v);n=len(v);lo,hi=wilson(k,n)
        pending=sum(r.get('collection_status')=='pending' or r.get('status')=='not_run' and r.get('collection_status') is None for r in g)
        incomplete=sum(r.get('collection_status')=='incomplete' or r.get('status')=='incomplete_collection' for r in g)
        rec=dict(n_action_steps=h,planned=len(g),eligible=n,successes=k,failures=n-k,
                 pending=pending,incomplete=incomplete,invalid=len(g)-n-pending-incomplete,
                 rate=k/n if n else None,ci_low=lo,ci_high=hi)
        for m in ('response_s','task_duration_s','inference_calls_started','inference_calls','inference_observed_s','inference_total_s','actions_executed'):
            vals=[r[m] for r in v if r.get(m) is not None and (m!='response_s' or r['success'])]
            rec[m+'_median']=quantile(vals,.5);rec[m+'_n']=len(vals)
        result.append(rec)
    return result
