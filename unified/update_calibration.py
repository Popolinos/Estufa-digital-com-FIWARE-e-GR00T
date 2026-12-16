"""Explicit migration of only calibration keys in the user's existing config."""
import argparse, math, shutil, tempfile, os
from pathlib import Path
import yaml

def update(path, main=.22, friendly=.12, pitch=0., friendly_pitch=0.):
    for v in (main,friendly):
        if not math.isfinite(v) or not -.20<=v<=.25: raise ValueError('Offset outside [-0.20,0.25] m')
    for v in (pitch,friendly_pitch):
        if not math.isfinite(v) or not 0<=v<=15: raise ValueError('Pitch outside [0,15] deg')
    path=Path(path); cfg=yaml.safe_load(path.read_text()); cfg['robot']['navigation'].setdefault('work_forward_offset_m',{}).update({'greenhouse':main,'greenhouse-friendly':friendly})
    cfg['groot'].setdefault('cameras',{}).setdefault('head_pitch_down_deg',{}).update({'greenhouse':pitch,'greenhouse-friendly':friendly_pitch})
    backup=path.with_name(path.name+'.before-calibration')
    if not backup.exists(): shutil.copy2(path,backup)
    with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,prefix='.calibration-',delete=False) as f:
        temp=Path(f.name); yaml.safe_dump(cfg,f,sort_keys=False,allow_unicode=True)
    try: os.chmod(temp,path.stat().st_mode & 0o777); os.replace(temp,path)
    finally: temp.unlink(missing_ok=True)
    return cfg

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--main',type=float,default=.22); p.add_argument('--friendly',type=float,default=.12); p.add_argument('--pitch',type=float,default=0.); p.add_argument('--friendly-pitch',type=float,default=0.)
    a=p.parse_args(); update('config.yaml',a.main,a.friendly,a.pitch,a.friendly_pitch)
    print(f'Calibration saved: main={a.main:.2f} m, friendly={a.friendly:.2f} m, pitch={a.pitch:.1f}/{a.friendly_pitch:.1f} deg. Reload simulation to apply.')
