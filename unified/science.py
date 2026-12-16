"""Opt-in scientific instrumentation. No files, timing hooks or config changes in normal mode."""
from __future__ import annotations
import hashlib, json, os, random, threading, time
from pathlib import Path

_LOCK = threading.Lock()
_SPEC = None
_CLOCK = None

def spec():
    global _SPEC
    filename = os.getenv('ESTUFA_EXPERIMENT_SPEC')
    if not filename:
        return None
    if _SPEC is None:
        path = Path(filename)
        data = json.loads(path.read_text())
        rel = Path(data['trial_rel'])
        if rel.is_absolute() or '..' in rel.parts or len(rel.parts)!=3:
            raise ValueError('Invalid trial directory')
        data['_directory'] = str(path.parent / rel)
        _SPEC = data
    return _SPEC

def trace(event, **fields):
    s = spec()
    if s is None:
        return
    row = dict(trial_id=s['trial_id'], experiment=s['experiment'], event=event,
               monotonic_ns=time.monotonic_ns(), utc_ns=time.time_ns(), **fields)
    name = os.getenv('ESTUFA_EXPERIMENT_ROLE', 'sim')
    row['service']=name
    global _CLOCK
    if _CLOCK is None:
        try:
            raw=Path('/proc/sys/kernel/random/boot_id').read_bytes()+Path('/proc/self/timens_offsets').read_bytes()
            _CLOCK=hashlib.sha256(raw).hexdigest()
        except OSError:_CLOCK='unverified'
    row['clock_fingerprint']=_CLOCK
    path = Path(s['_directory']) / ('events_' + name + '.jsonl')
    with _LOCK, path.open('a', encoding='utf-8') as f:
        f.write(json.dumps(row, ensure_ascii=False, allow_nan=False, default=str)+'\n')

def configure(cfg):
    s = spec()
    if s is None: return cfg
    cfg['environment']['seed']=s['seed']
    cfg['robot']['seed']=s['seed']
    cfg['deployment']['default_world']=s['world']
    cfg['missions']['mode']='autonomous' if s['experiment']=='E08' else 'manual'
    cfg['missions']['mission_timeout_s']=s['timeout_s']
    cfg['missions']['transport_pose_after_pick']=False
    cfg['robot']['manual']['carry_assist']=False
    cfg['robot']['scene']['lift_threshold_m']=.05
    cfg['rules']['automatic_control']=False
    if s.get('target'): cfg['rules']['global_inspection_target']=s['target']
    cfg['rules']['packet_loss_enabled']=s.get('condition')!='disabled'
    if s['experiment']=='E10':
        h=s.get('n_action_steps')
        if type(h) is not int or h not in (1,3,8):raise ValueError('E10 requires n_action_steps in {1,3,8}')
        if s.get('fruit')!='banana' or s.get('target')!={'table':4,'row':1}:raise ValueError('E10 requires the banana worktable')
        # The pick path overrides n_action_steps using pick_n_action_steps.
        # Set both in this episode's in-memory config (never edit config.yaml).
        cfg['groot']['inference']['n_action_steps']=h
        cfg['groot']['inference']['pick_n_action_steps']=h
    cfg['groot']['cameras']['head_pitch_down_deg'][s['world']]=float(
        cfg['groot']['cameras']['head_pitch_down_deg'].get(s['world'],0))+s.get('pitch_delta_deg',0)
    return cfg

def identifiers(s, index):
    import uuid
    return str(uuid.uuid5(uuid.UUID(s['trial_id']), str(index)))

def seed_process(seed):
    import numpy as np
    random.seed(seed); np.random.seed(seed)
    # Server-side GR00T RNG is external and cannot be seeded by this client.
    trace('seed_configured',seed=seed,external_policy_seed_controlled=False)

def preparation(env, cfg, world):
    """Set initial pose and perturbation BEFORE timing. No oracle pose sent to VLA."""
    s=spec()
    if not s: return
    from .calibration import work_pose
    if s.get('light_factor',1)!=1:
        scene=env.raw._scene
        try:
            lights=scene.get_all_lights()
            if not lights: raise RuntimeError('No accessible lights')
            factor=float(s['light_factor'])
            for light in lights:
                color=list(light.get_color() if hasattr(light,'get_color') else light.color)
                target=[v*factor for v in color]
                if hasattr(light,'set_color'):light.set_color(target)
                else:light.color=target
            # Scale ambient light too; otherwise do not claim a global change.
            ambient=list(scene.get_ambient_light() if hasattr(scene,'get_ambient_light') else scene.ambient_light)
            if hasattr(scene,'set_ambient_light'):scene.set_ambient_light([v*factor for v in ambient])
            else:scene.ambient_light=[v*factor for v in ambient]
            trace('lighting_applied',factor=factor,lights=len(lights),ambient_scaled=True,exposure_controlled=False)
        except Exception as exc:
            trace('unsupported_condition',reason='lighting_api: '+str(exc))
            raise RuntimeError('Experimental light perturbation unavailable') from exc
    if s['experiment'] in ('E05','E06','E07','E10'):
        t,r=s['target']['table'],s['target']['row']
        pt=env.mp['tables'][t]['rows'][r]; a=env.targets[t,r]
        env.select_target(t,r)
        p=list(map(float,a.pose.p)); dx,dy=s.get('offset_xy',[0,0]);p[0]+=dx;p[1]+=dy
        a.set_pose(env.sapien.Pose(p,a.pose.q))
        env._set_pose(work_pose(pt,world,cfg['robot']['navigation']))
        env.raw.agent.controller.reset(); env.hold_arm()
        # Settling is excluded and establishes the measured reference height.
        for _ in range(max(1,int(env.raw.sim_freq*.5))):
            env.raw._scene.step()
        env.rest_heights[t,r]=float(a.pose.p[2]); env.select_target(t,r)
        trace('initial_geometry',object_id=a.name,object_position=list(map(float,a.pose.p)),
              base_pose=env.pose(),nominal_object_position=pt['object_position'],offset_xy=[dx,dy])
    env.obs=env.observe()

class PickJudge:
    """Independent target-identity, lift and sustained physical-grasp predicate."""
    def __init__(self, initial_z, lift=.05, duration=1.0):
        self.initial_z=float(initial_z); self.lift=float(lift); self.duration=float(duration)
        self.since=None; self.success=False
    def update(self, z, grasp, sim_time):
        if grasp and float(z)-self.initial_z >= self.lift:
            if self.since is None:self.since=float(sim_time)
            self.success=self.success or float(sim_time)-self.since>=self.duration-1e-8
        else:
            self.since=None
            self.success=False
        return self.success

def pick_judge(env):
    target=env.targets[env.target]
    return target,PickJudge(env.rest_heights[env.target])

def assess(env, actor, judge, command_id):
    grasp=bool(env.check_grasp(actor))
    ok=judge.update(float(actor.pose.p[2]),grasp,env.physics_time_s)
    trace('pick_sample',command_id=command_id,object_id=actor.name,position=list(map(float,actor.pose.p)),
          physics_time_s=env.physics_time_s,grasp=grasp,lift_m=float(actor.pose.p[2])-judge.initial_z,
          success=ok)
    return ok

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
