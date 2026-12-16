"""Integrated simulator entrypoint; baseline stays available for independent tests."""
import logging, os, signal, sys
from pathlib import Path
import yaml
from .common import load,Wire,Contract,ROOT
from .plant import PlantWorker
from .missions import Manager

def main():
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    ready_file=Path("/tmp/estufa-ready"); ready_file.unlink(missing_ok=True)
    cfg=load(); from .science import spec, seed_process, preparation, trace
    world=spec()['world'] if spec() else (os.getenv('SIM_WORLD') or cfg['deployment']['default_world']); assert world in cfg['deployment']['worlds']
    # The original controller and scene are imported from the Stack 2 image.
    from worlds.environment import Environment
    mp=yaml.safe_load((ROOT/'maps'/({'greenhouse-friendly':'greenhouse_friendly_map.yaml','greenhouse-fruit':'greenhouse_fruit_map.yaml'}.get(world,'greenhouse_map.yaml'))).read_text())
    cfg["robot"]["performance"]["headless_overview"]=True
    cfg["robot"]["performance"]["arm_snapshot_interval_s"]=1/cfg["visualization"]["scene_state_hz"]
    wire=Wire(); plant=PlantWorker(cfg,wire); manager=Manager(cfg,wire,Contract(),plant); manager.trace_dir=Path('/app/results'); env=None
    def shutdown(*args): manager.stop.set(); manager.disconnected()
    signal.signal(signal.SIGTERM,shutdown); signal.signal(signal.SIGINT,shutdown)
    try:
        if spec(): seed_process(spec()['seed'])
        plant.start(); manager.start(); env=Environment(world,cfg['robot'],mp); logging.info('Integrated world ready: %s run_id=%s',world,wire.run_id); 
        from .calibration import head_pitch, DEFAULT_OFFSETS
        env.configure_head_camera(head_pitch(world,cfg['groot'].get('cameras',{})))
        preparation(env,cfg,world)
        logging.info('Work calibration: world=%s offset_m=%s pitch_deg=%s',world,cfg['robot']['navigation'].get('work_forward_offset_m',DEFAULT_OFFSETS).get(world,DEFAULT_OFFSETS.get(world,0)),env.head_pitch_deg)
        from .scene_export import export_scene
        from .preview import Preview
        try:
            export_scene(env,wire.run_id,'/app/results',cfg['gateway']['max_scene_bytes'])
        except Exception:
            logging.exception('Godot scene export failed; simulation remains available')
        manager.preview=Preview(wire.run_id,cfg['visualization'])
        if cfg['groot'].get('cameras',{}).get('mode','single') in ('diagnostic','dual'):
            manager.wrist_preview=Preview(wire.run_id,cfg['visualization'],prefix='wrist')
        if spec() and spec()['experiment'] in ('E05','E07','E08','E10'):
            from robot.policy import Policy
            import copy
            c=copy.deepcopy(cfg['groot']); c['inference']['n_action_steps']=int(c['inference'].get('pick_n_action_steps',1))
            policy=Policy(c)
            try:
                if spec()['experiment']=='E10':
                    actual=policy.chunk
                    if actual!=spec()['n_action_steps']:raise RuntimeError('E10 warmup horizon mismatch')
                    trace('horizon_preflight',n_action_steps=actual)
                obs=copy.deepcopy(env.obs)
                if c.get('cameras',{}).get('mode')=='dual':
                    obs['video.'+c['cameras'].get('wrist_key','wrist_image')]=env.wrist_frame(c['cameras'])
                for i in range(5):
                    start=__import__('time').monotonic_ns(); policy.infer(obs,'Pick up the banana from the table' if spec()['experiment']=='E10' else 'Pick up the apple from the table')
                    trace('warmup',index=i,duration_ns=__import__('time').monotonic_ns()-start)
            finally:policy.close()
        manager.run(env,world)
    except Exception as exc:
        trace('setup_or_runtime_error',reason=str(exc)); raise
    finally:
        ready_file.unlink(missing_ok=True); manager.close(); plant.close()
        if getattr(manager,"preview",None): manager.preview.close()
        if getattr(manager,'wrist_preview',None): manager.wrist_preview.close()
        if env: env.close()
if __name__=='__main__': main()
