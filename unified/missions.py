"""Single-owner robot execution; network callbacks only admit or signal commands."""
import copy, json, logging, queue, threading, time, uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from pathlib import Path
from .common import Bus, timestamp
from .fruit_world import WORLD as FRUIT_WORLD, valid_target, fruit_instruction, in_bin
from .science import spec, trace as exp_trace, identifiers, pick_judge, assess

class Interrupted(Exception): pass

class Gate:
    """Compatible with the baseline stop Event, with pause and lease checks."""
    def __init__(self,manager,command,source):
        self.manager=manager; self.command=command; self.source=source; self.cancel=threading.Event(); self.paused=threading.Event(); self.deadline=time.monotonic()+manager.cfg['missions']['mission_timeout_s']; self.reason=None
    def is_set(self):
        while True:
            if time.monotonic()>=self.deadline: self.reason='mission_timeout'; self.cancel.set()
            if self.manager.cfg['missions']['stop_on_disconnect'] and (not self.manager.bus.connected.is_set() or (self.source!='rules' and not self.manager.lease_valid(self.source))):
                self.reason='connection_or_lease_lost'; self.cancel.set()
            if self.manager.stop.is_set(): self.cancel.set()
            if self.cancel.is_set(): return True
            if not self.paused.is_set(): return False
            self.manager.publish_snapshot(); self.cancel.wait(.05)
    def wait(self,seconds):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            if self.is_set(): return True
            self.cancel.wait(min(.05,max(0,end-time.monotonic())))
        return self.is_set()
    def check(self):
        if self.is_set(): raise Interrupted(self.reason or 'aborted')

class Manager:
    def __init__(self,cfg,wire,contract,plant,bus_factory=Bus):
        self.cfg=cfg; self.wire=wire; self.contract=contract; self.plant=plant; self.prefix=cfg['mqtt']['prefix']; self.lock=threading.RLock(); self.queue=queue.Queue(cfg['missions']['queue_capacity']); self.acks={}; self.leases={}; self.current=None; self.env=None; self.world=None; self.ready=False; self.mode=cfg['missions']['mode']; self.stop=threading.Event(); self.snapshot=None; self.last_snapshot=0; self.last_policy=0; self.stats={}; self.bus=bus_factory(cfg,'robot',wire,[(self.prefix+'/commands/+',1),(self.prefix+'/lease/+',0)],self.receive,self.disconnected,initial_online=False); self.inference=ThreadPoolExecutor(max_workers=1,thread_name_prefix='groot'); self.policy_cleanup=None; self.pub_thread=threading.Thread(target=self.publish_loop,daemon=True)
    def disconnected(self):
        exp_trace('mqtt_disconnected',command_id=self.current.command['command_id'] if self.current else None)
        if self.current: self.current.reason='mqtt_disconnected'; self.current.cancel.set()
    def lease_valid(self,source): return self.leases.get(source,0)>time.monotonic()
    def ack(self,c,status,reason=None,mid=None):
        exp_trace('ack_emitted',command_id=c['command_id'],status=status,reason=reason,run_id=self.wire.run_id)
        msg=self.wire.make(command_id=c['command_id'],mission_id=mid,status=status,reason=(str(reason)[:512] if reason else None))
        with self.lock:
            self.acks[c['command_id']]=msg
            while len(self.acks)>self.cfg['missions']['dedup_capacity']: self.acks.pop(next(iter(self.acks)))
        self.bus.send(self.prefix+'/acks/'+c['command_id'],msg,1)
    def mission(self,state,phase,outcome=None,reason=None):
        g=self.current; c=g.command if g else None
        target=(c['params'].get('target') if c else None)
        msg=self.wire.make(mission_id=c['command_id'] if c else None,command_id=c['command_id'] if c else None,state=state,phase=phase,target=target,outcome=outcome,reason=str(reason)[:512] if reason else None,mode=self.mode,evidence_file=getattr(g,"evidence_file",None))
        exp_trace('mission_state',command_id=msg['command_id'],state=state,phase=phase,outcome=outcome,reason=reason,evidence_file=msg.get('evidence_file'),run_id=self.wire.run_id)
        self.last_mission=msg; self.bus.send(self.prefix+'/mission/state',msg,1,True)
    def receive(self,topic,data,retained=False):
        if retained: return
        source=topic.rsplit('/',1)[-1]
        if '/lease/' in topic:
            self.contract.check('lease',data)
            if data['run_id']==self.wire.run_id and data['operator_id']==source:
                remaining=min(self.cfg['missions']['operator_lease_s'],timestamp(data['expires_at'])-time.time())
                if remaining>0: self.leases[source]=time.monotonic()+remaining
            return
        self.contract.check('command',data); op=data['op']; p=data['params']; cid=data['command_id']
        if op=='ack_alert': return # rules service owns this command
        with self.lock:
            if data['run_id']!=self.wire.run_id: return # old retained/replayed run must not be executed
            ex=spec()
            if ex and source!='rules' and cid not in getattr(self,'experiment_ids',set()): return
            exp_trace('command_received',command_id=cid,op=op,source=source,params=p,run_id=self.wire.run_id,duplicate=cid in self.acks)
            if cid in self.acks: self.bus.send(self.prefix+'/acks/'+cid,self.acks[cid],1); return
            ttl=timestamp(data['expires_at'])-time.time()
            if ttl<=0 or ttl>self.cfg['missions']['admission_ttl_s']+.5: self.ack(data,'rejected','invalid_expiry'); return
            if source=='rules' and op not in ('inspect','pick','actuate'): self.ack(data,'rejected','rules_operation_not_allowed'); return
            if source!='rules' and not self.lease_valid(source): self.ack(data,'rejected','operator_lease_required'); return
            if op in ('pause','resume','abort'):
                g=self.current
                if not g or p['mission_id']!=g.command['command_id']: self.ack(data,'rejected','mission_not_active'); return
                if op=='pause': g.paused.set(); self.mission('paused','holding'); status='paused'
                elif op=='resume': g.paused.clear(); self.mission('running',getattr(self,'phase','queued')); status='resumed'
                else: g.reason='operator_abort'; g.cancel.set(); status='succeeded'
                self.ack(data,status,mid=g.command['command_id']); return
            if op in ('fault','actuate','configure'):
                if op=='configure' and 'mission_mode' in p:
                    if self.current: self.ack(data,'rejected','mission_busy'); return
                    self.mode=p['mission_mode']; self.mission("idle","idle")
                self.ack(data,'accepted')
                try: self.plant.submit(op,p,lambda ok,reason:self.ack(data,'succeeded' if ok else 'failed',reason))
                except queue.Full: self.ack(data,'failed','plant_queue_full')
                return
            if source=='rules' and self.mode!='autonomous': self.ack(data,'rejected','manual_mode'); return
            if not self.ready or self.current or (op in ('vla','pick') and self.policy_cleanup is not None and not self.policy_cleanup.done()): self.ack(data,'rejected','robot_not_ready_or_busy'); return
            if self.world=='reference' and op in ('goto','home','inspect','pick'): self.ack(data,'rejected','greenhouse_required'); return
            if op in ('goto','pick','inspect') and not valid_target(self.world,op,p['target']): self.ack(data,'rejected','invalid_world_target'); return
            self.current=Gate(self,data,source); self.ack(data,'accepted',mid=cid); self.mission('running','queued'); self.queue.put_nowait(self.current)
    def phase_set(self,phase): self.phase=phase; self.mission('running',phase); self.publish_snapshot(force=True)
    def publish_snapshot(self,*args,force=False):
        # This method is called only by the simulator owner thread.
        if self.env is None:return
        now=time.monotonic(); period=1/self.cfg['visualization']['scene_state_hz']
        if not force and now-self.last_snapshot<period:return
        self.last_snapshot=now; e=self.env
        target=dict(table=e.target[0],row=e.target[1]) if e.target else None
        def transform(a): return {'id':a.name,'position':[round(float(x),6) for x in a.pose.p],'quaternion_wxyz':[round(float(x),7) for x in a.pose.q]}
        actors=[*e.robot.get_links(),*e.candidates()]
        if self.world!='reference': actors += [a for a in e.actors if a.name.startswith('gh_crate')]
        transforms=[transform(a) for a in actors]
        physics=float(getattr(e,'physics_time_s',0))
        robot=dict(world=self.world,pose=e.pose(),base_velocity=e.base_velocity.copy(),joint_names=[j.name for j in e.robot.get_active_joints()],joints=e.robot.get_qpos().tolist(),target=target,carried_object=e.carried_name(),carry_locked=e.carry.drive is not None,physics_time_s=physics,state=getattr(self,'phase','idle') if self.current else 'idle')
        scene=dict(world=self.world,transforms=transforms,physics_time_s=physics)
        self.snapshot=(robot,scene,time.monotonic_ns())
        ex=spec()
        if ex:
            self.snapshot_origin_ns=self.snapshot[2]
            exp_trace('sim_pose',run_id=self.wire.run_id,pose=robot['pose'],physics_time_s=physics,
                      base_velocity=robot['base_velocity'],joint_speed_max=float(max(abs(e.robot.get_qvel()),default=0)),
                      command_id=self.current.command['command_id'] if self.current else None)
            if ex['experiment']=='E09' and ex['condition']=='disconnect' and self.current and getattr(self,'phase',None)=='navigating':
                if not hasattr(self,'disconnect_started'):self.disconnect_started=now
                if now-self.disconnect_started>=2 and not getattr(self,'disconnect_injected',False):
                    self.disconnect_injected=True
                    exp_trace('link_interrupted',command_id=self.current.command['command_id'])
                    self.bus.client.disconnect()
                    def restore():
                        if not self.stop.wait(10):
                            try:
                                self.bus.client.loop_stop()
                                self.bus.client.reconnect();self.bus.client.loop_start()
                                exp_trace('link_restore_requested')
                            except Exception as exc:exp_trace('link_restore_failed',reason=str(exc))
                    threading.Thread(target=restore,daemon=True).start()
        if getattr(self,'preview',None) and getattr(self,'preview_obs',None) is not e.obs:
            if self.preview.offer(e.frame()): self.preview_obs=e.obs
    def publish_loop(self):
        rperiod=1/self.cfg['visualization']['robot_state_hz']; speriod=1/self.cfg['visualization']['scene_state_hz']; last_r=last_s=last_h=0; last_m=None
        while not self.stop.wait(min(rperiod,speriod)/2):
            now=time.monotonic(); snap=self.snapshot
            if self.bus.connected.is_set():
                # Retained mission snapshot survives broker reconnection; never replay a command.
                if now-last_h>=self.cfg['mqtt']['heartbeat_s']:
                    last_h=now; self.bus.send(self.prefix+'/availability/robot',self.wire.make(module='robot',online=self.ready,detail=None if self.ready else 'initializing'),1,True)
                    if hasattr(self,'last_mission'): self.bus.send(self.prefix+'/mission/state',self.last_mission,1,True)
                if snap:
                    if now-last_r>=rperiod:
                        msg=self.wire.make(**snap[0]); exp_trace('robot_published',run_id=self.wire.run_id,seq=msg['seq'],pose=msg['pose'],origin_ns=snap[2]); self.bus.send(self.prefix+'/robot/state',msg); last_r=now
                    if now-last_s>=speriod: self.bus.send(self.prefix+'/scene/state',self.wire.make(**snap[1])); last_s=now
    def goto(self,p,g):
        e=self.env; self.phase_set('navigating'); t,r=p['table'],p['row']; point=e.mp['tables'][t]['rows'][r]
        from .calibration import work_pose
        work=work_pose(point,self.world,self.cfg['robot']['navigation'])
        logging.info('Navigation target: table=%s row=%s work=%s original=%s',t,r,work,point['work'])
        exp_trace('motion_begin',command_id=g.command['command_id'],kind='navigation')
        try:
            if not e.navigate(work,g,self.publish_snapshot,approach=point['approach']): g.check(); raise RuntimeError('Navigation failed')
        finally:exp_trace('motion_end',command_id=g.command['command_id'],kind='navigation')
        if spec() and spec()['experiment'] in ('E04','E08'):
            import math
            import numpy as np
            def within():
                x,y,yaw=e.pose();a,b,z=work
                return math.hypot(x-a,y-b)<=.25 and abs((yaw-z+math.pi)%(2*math.pi)-math.pi)<=math.radians(15)
            exp_trace('motion_begin',command_id=g.command['command_id'],kind='arrival_hold')
            try:
                e.hold_arm()
                for _ in range(max(1,round(e.raw.sim_freq))):
                    g.check()
                    if not within():raise RuntimeError('Arrival tolerance not maintained')
                    if e.raw.agent.controller.balance_passive_force:e.robot.set_qf(e.robot.compute_passive_force(external=False))
                    else:e.robot.set_qf(np.zeros(e.robot.dof))
                    e.raw._scene.step();e.physics_time_s+=1/e.raw.sim_freq
                    self.publish_snapshot()
                if not within():raise RuntimeError('Arrival tolerance not maintained')
            finally:exp_trace('motion_end',command_id=g.command['command_id'],kind='arrival_hold')
        exp_trace('arrival',command_id=g.command['command_id'],pose=e.pose(),goal=work)
        if t==7:
            e.target=(t,r)
        else:
            e.select_target(t,r)
        self.publish_snapshot(force=True)
        if t!=7 and hasattr(e,'work_diagnostics'):
            logging.info('Work pose reached: %s',json.dumps(e.work_diagnostics()))
    def arm(self,g,transport=False):
        self.phase_set('transporting' if transport else 'holding')
        exp_trace('motion_begin',command_id=g.command['command_id'],kind='arm')
        try:
            if not self.env.initial_arm(g,self.publish_snapshot,transport=transport): g.check(); raise RuntimeError('Arm pose failed')
        finally:exp_trace('motion_end',command_id=g.command['command_id'],kind='arm')
    def policy_state(self,g,**kwargs):
        self.stats.update(kwargs); now=time.monotonic()
        if kwargs.get("end_reason") or now-self.last_policy>=1/self.cfg["visualization"]["policy_state_hz"]:
            self.last_policy=now; self.bus.send(self.prefix+'/policy/state',self.wire.make(mission_id=g.command['command_id'],**self.stats))
    def vla(self,g,instruction,mode):
        from robot.policy import Policy
        from robot.task import TaskCheck
        e=self.env; c=copy.deepcopy(self.cfg['groot']); settings=c['inference']
        sorting=self.world==FRUIT_WORLD and e.target is not None and e.target[0]==7
        if sorting:
            held=e.lock_carry()
            if held is None: raise RuntimeError('No fruit held at sorting station')
            pt=e.mp['tables'][7]['rows'][e.target[1]]
            if not held.name.startswith('gr_'+pt['fruit']+'_'): raise RuntimeError('Wrong bin for held fruit')
            if mode=='pick': raise RuntimeError('Pick not allowed at sorting station')
            mode='release'  # release alone is not success: check bin containment below
        e.begin_task(mode,instruction); e.obs=e.observe()
        if self.world!='reference' and e.target is None: raise RuntimeError('Select a row before VLA execution')
        if self.world!='reference':
            grasp,lifted,_=e.grasp_status(); task=TaskCheck(instruction,mode,grasp,lifted,settings['confirmation_steps'])
        else: task=None
        is_pick=task is not None and task.mode=='pick'
        independent=pick_judge(e) if spec() and is_pick else None
        if is_pick: settings['n_action_steps']=int(settings.get('pick_n_action_steps',1))
        horizon_trial=bool(spec() and spec()['experiment']=='E10')
        if horizon_trial:
            if not is_pick or settings['n_action_steps']!=spec()['n_action_steps']:raise RuntimeError('E10 pick horizon mismatch')
            exp_trace('horizon_selected',command_id=g.command['command_id'],n_action_steps=settings['n_action_steps'])
        budget=int(settings['max_actions']); extra=int(settings.get('pick_extra_actions',120)) if is_pick else 0
        if not 1<=budget<=2000 or not 0<=extra<=2000 or budget+extra>2000: raise ValueError('Invalid VLA action budget')
        attempt=1
        self.phase_set('manipulating'); self.stats=dict(calls=0,actions=0,inference_ms=None,execution_ms=None,success=None,end_reason=None,last_action=None,grasped=None,lift_m=None,attempt=attempt,action_budget=budget)
        logging.info('VLA start: mission=%s target=%s mode=%s chunk=%s budget=%s extra=%s',g.command['command_id'],e.target,mode,settings['n_action_steps'],budget,extra)
        trace=None
        if getattr(self,'trace_dir',None):
            trace=Path(self.trace_dir)/f'vla_{g.command["command_id"]}.jsonl'
        def record(**fields):
            if trace:
                try:
                    with trace.open('a',encoding='utf-8') as f: f.write(json.dumps(fields,allow_nan=False)+'\n')
                except (OSError,ValueError): logging.exception('VLA trace write failed')
        if self.world!='reference' and hasattr(e,'work_diagnostics'):
            diagnostics=e.work_diagnostics()
            logging.info('VLA initial observation: %s',json.dumps(diagnostics))
            record(event='start',**diagnostics)
        def finish(reason,result):
            self.policy_state(g,end_reason=reason)
            g.result_reason=reason
            logging.info('VLA end: mission=%s reason=%s stats=%s',g.command['command_id'],reason,self.stats)
            record(event='end',**self.stats)
            return result
        # PolicyClient lives in one dedicated thread, including construction and close.
        # Physics remains at the observed pose until its corresponding actions arrive.
        def wait(future):
            while True:
                g.check(); self.publish_snapshot()
                if future.done(): return future.result()
                try: return future.result(timeout=.05)
                except FutureTimeout:
                    if future.done(): return future.result()
                    continue
        policy=None; init=self.inference.submit(Policy,c)
        try:
            policy=wait(init)
            if horizon_trial:
                if policy.chunk!=spec()['n_action_steps']:raise RuntimeError('E10 effective policy horizon mismatch')
                exp_trace('horizon_validated',command_id=g.command['command_id'],n_action_steps=policy.chunk)
            while self.stats['actions']<budget:
                g.check(); obs=copy.deepcopy(e.obs)
                camera=c.get('cameras',{}); camera_mode=camera.get('mode','single')
                if camera_mode in ('diagnostic','dual'):
                    wrist=e.wrist_frame(camera)
                    if camera_mode=='dual': obs['video.'+camera.get('wrist_key','wrist_image')]=wrist
                    if getattr(self,'wrist_preview',None): self.wrist_preview.offer(wrist)
                call_id=self.stats['calls']+1
                def measured_infer():
                    exp_trace('inference_begin',command_id=g.command['command_id'],call_id=call_id)
                    try:return policy.infer(obs,instruction)
                    finally:exp_trace('inference_end',command_id=g.command['command_id'],call_id=call_id)
                future=self.inference.submit(measured_infer)
                actions,lat=wait(future)
                if horizon_trial:
                    exp_trace('horizon_batch',command_id=g.command['command_id'],call_id=call_id,n_action_steps=policy.chunk,decoded_actions=len(actions))
                    if len(actions)!=policy.chunk:raise RuntimeError('E10 decoded action horizon mismatch')
                self.policy_state(g,calls=self.stats['calls']+1,inference_ms=lat*1000)
                for a in actions:
                    g.check()
                    if self.stats['actions']>=budget: break
                    e.carry.unlock(); start=time.monotonic(); exp_trace('motion_begin',command_id=g.command['command_id'],kind='vla_action')
                    try:ok,done,truncated,_=e.step(a)
                    finally:exp_trace('motion_end',command_id=g.command['command_id'],kind='vla_action')
                    if horizon_trial:exp_trace('horizon_action_executed',command_id=g.command['command_id'],call_id=call_id,action_index=self.stats['actions']+1)
                    grasp=height=None
                    if task:
                        grasp,lifted,height=e.grasp_status()
                        if sorting:
                            # Require the correct carried fruit to be released inside its bin.
                            inside=in_bin(held.pose.p,pt)
                            success=task.update(grasp or not inside,lifted)
                        else: success=task.update(grasp,lifted)
                    else: success=bool(ok)
                    if independent: success=assess(e,*independent,g.command['command_id'])
                    self.policy_state(g,actions=self.stats['actions']+1,execution_ms=(time.monotonic()-start)*1000,success=success,grasped=bool(grasp) if grasp is not None else None,lift_m=float(height) if height is not None else None,last_action={k:float(v[0]) for k,v in a.items()}); self.publish_snapshot()
                    record(event='action',**self.stats,**(e.pick_geometry() if hasattr(e,'pick_geometry') and is_pick else {}))
                    if success: return finish('success','success')
                    if truncated or self.stats['actions']>=budget:
                        if extra>0 and attempt==1:
                            # Continue once from the actual physical state. Never reset the scene,
                            # open the fingers, or synthesize a successful grasp.
                            attempt=2; budget=self.stats['actions']+extra
                            self.policy_state(g,attempt=attempt,action_budget=budget)
                            logging.info('Pick continuation from current state: mission=%s action=%d',g.command['command_id'],self.stats['actions'])
                            if truncated:
                                e.begin_task(mode,instruction); e.obs=e.observe()
                            break
                        return finish('environment_limit' if truncated else 'action_limit','unverified' if task and task.mode=='manual' else 'failure')
                    if done and not task: return finish('environment_done','failure')
            return finish('action_limit','unverified' if task and task.mode=='manual' else 'failure')
        finally:
            # Queued close runs after any in-flight request; a late response can never apply actions.
            def cleanup():
                try: init.result().close()
                except Exception: logging.exception('Policy close failed')
            self.policy_cleanup=self.inference.submit(cleanup)
            if self.world!='reference': e.lock_carry()
    def gripper(self,g,close):
        e=self.env
        import numpy as np
        from robot.policy import KEYS
        from robot.manual import gripper_command
        if not close: e.carry.clear()
        e.clear_sticky(); a={'action.'+k:np.array([0.],np.float32) for k in KEYS}; a['action.gripper'][0]=gripper_command(close,self.cfg['robot']['manual'])
        exp_trace('motion_begin',command_id=g.command['command_id'],kind='gripper')
        try:
            for _ in range(self.cfg['robot']['manual']['gripper_steps']): g.check(); e.step(a); self.publish_snapshot()
        finally:exp_trace('motion_end',command_id=g.command['command_id'],kind='gripper')
        e.clear_sticky()
        if close and self.world!='reference': e.lock_carry()
    def execute(self,g):
        op=g.command['op']; p=g.command['params']; e=self.env; g.check()
        if op=='pick' and e.lock_carry() is not None: raise RuntimeError('Gripper already carries an object; release before another pick')
        if op in ('goto','pick','inspect'): self.goto(p['target'],g)
        if op=='pick':
            self.arm(g)
            if self.cfg['missions'].get('open_empty_gripper_before_pick',True):
                if e.lock_carry() is not None: raise RuntimeError('Gripper carries an object; release before pick')
                self.gripper(g,False)
            instruction=p['instruction']
            if self.world==FRUIT_WORLD:
                instruction=fruit_instruction(e.mp,p['target'])
            result=self.vla(g,instruction,'pick')
            if result!='success': return result
            if self.cfg['missions']['transport_pose_after_pick']: self.arm(g,True)
            if not e.grasp_status()[0] or not e.grasp_status()[1]: raise RuntimeError('Object not retained and lifted after pick')
        elif op=='inspect':
            self.phase_set('inspecting'); e.obs=e.observe(); import cv2
            path=Path('/app/results')/f'inspection_{g.command["command_id"]}.jpg'
            if not cv2.imwrite(str(path),cv2.cvtColor(e.frame(),cv2.COLOR_RGB2BGR)): raise RuntimeError('Inspection image write failed')
            g.evidence_file=path.name
            exp_trace('image_captured',command_id=g.command['command_id'],filename=path.name,bytes=path.stat().st_size)
            return 'success'
        elif op=='vla':
            if spec() and spec()['experiment'] in ('E05','E06','E07','E10'):
                self.gripper(g,False)
                if spec()['experiment']=='E06':
                    from .science_baseline import run
                    return run(self,g)
            return self.vla(g,p['instruction'],p['success_mode'])
        elif op=='home':
            self.phase_set('navigating');
            if not e.navigate(e.mp['home'],g,self.publish_snapshot): g.check(); raise RuntimeError('Navigation failed')
            e.target=None
        elif op in ('arm_initial','arm_transport'): self.arm(g,op=='arm_transport')
        elif op=='gripper': self.gripper(g,p['close'])
        return 'success'
    def start(self): self.bus.start(); self.pub_thread.start()
    def run(self,env,world):
        self.env=env; self.world=world; ex=spec()
        if ex:self.experiment_ids={identifiers(ex,i) for i in range(256)}
        exp_trace('sim_ready',run_id=self.wire.run_id,world=world); self.ready=True; self.bus.initial_online=True; Path("/tmp/estufa-ready").touch(); self.mission('idle','idle'); self.publish_snapshot(force=True)
        while not self.stop.is_set():
            try: g=self.queue.get(timeout=.1)
            except queue.Empty: self.publish_snapshot(); continue
            c=g.command; self.ack(c,'started',mid=c['command_id']); outcome='failure'; reason=None
            try:
                outcome=self.execute(g); g.check()
                if spec() and outcome=='success':
                    exp_trace('task_verified',command_id=c['command_id'],op=c['op'],physics_time_s=env.physics_time_s)
                    if spec()['experiment']=='E08' and c['op']=='pick':
                        try:
                            import cv2
                            env.obs=env.observe(); path=Path('/app/results')/f'inspection_{c["command_id"]}.jpg'
                            if not cv2.imwrite(str(path),cv2.cvtColor(env.frame(),cv2.COLOR_RGB2BGR)):raise RuntimeError('write failed')
                            g.evidence_file=path.name
                            exp_trace('image_captured',command_id=c['command_id'],filename=path.name,bytes=path.stat().st_size)
                        except Exception as exc:exp_trace('image_failed',command_id=c['command_id'],reason=str(exc))
                if outcome!='success': reason=getattr(g,'result_reason',None)
            except Interrupted as exc: reason=str(exc); outcome='timeout' if reason=='mission_timeout' else 'aborted'
            except Exception as exc: logging.exception('Mission failed'); reason=str(exc); outcome='failure'
            finally:
                if self.world!='reference':
                    try: env.lock_carry()
                    except Exception: logging.exception('Carry hold failed'); outcome='failure'; reason='carry_hold_failed'
                exp_trace('mission_finished',command_id=c['command_id'],op=c['op'],outcome=outcome,reason=reason,pose=env.pose(),physics_time_s=env.physics_time_s)
                status={'success':'succeeded','failure':'failed','unverified':'failed','timeout':'timed_out','aborted':'aborted'}[outcome]
                with self.lock:
                    self.mission('aborted' if outcome=='aborted' else 'done','finished',outcome,reason or ('not_verified' if outcome=='unverified' else None)); self.ack(c,status,reason or ('not_verified' if outcome=='unverified' else None),c['command_id']); self.current=None
                self.publish_snapshot(force=True)
                if ex and ex['experiment']=='E09' and ex['condition']=='disconnect':
                    # Advance the actual plant at rest in the owner thread to check sustained stop.
                    try:
                        env.hold_arm(); env.base_velocity=[0.,0.]
                        hz=float(env.raw.sim_freq)
                        for j in range(int(hz*2.0)):
                            if self.stop.is_set(): break
                            if env.raw.agent.controller.balance_passive_force:env.robot.set_qf(env.robot.compute_passive_force(external=False))
                            env.raw._scene.step(); env.physics_time_s+=1/hz
                            if j%max(1,int(hz/20))==0:self.publish_snapshot(force=True)
                    except Exception as exc:exp_trace('rest_verification_unavailable',reason=str(exc))
    def close(self):
        self.stop.set(); self.disconnected(); self.inference.shutdown(wait=False,cancel_futures=False); self.pub_thread.join(timeout=2); self.bus.close()
