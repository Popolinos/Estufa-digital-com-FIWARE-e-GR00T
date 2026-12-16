"""Add optional fruit scenario without replacing the existing configuration."""
import os, shutil, tempfile
from pathlib import Path
import yaml

def update(path):
    path=Path(path); cfg=yaml.safe_load(path.read_text()); worlds=cfg['deployment']['worlds']
    if 'greenhouse-fruit' not in worlds: worlds.append('greenhouse-fruit')
    nav=cfg['robot']['navigation'].setdefault('work_forward_offset_m',{})
    nav.setdefault('greenhouse-fruit',nav.get('greenhouse',.22))
    pitch=cfg['groot'].setdefault('cameras',{}).setdefault('head_pitch_down_deg',{})
    pitch.setdefault('greenhouse-fruit',pitch.get('greenhouse',0.))
    cfg['robot']['scene'].setdefault('fruit_density',650)
    scales=cfg['robot']['scene'].setdefault('fruit_scale',{})
    scales.setdefault('apple',1.2)
    scales.setdefault('banana',1.2)
    scales.setdefault('eggplant',1.2)
    backup=path.with_name(path.name+'.before-fruit')
    if not backup.exists(): shutil.copy2(path,backup)
    with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,delete=False) as f:
        tmp=Path(f.name); yaml.safe_dump(cfg,f,sort_keys=False,allow_unicode=True)
    try: os.chmod(tmp,path.stat().st_mode & 0o777); os.replace(tmp,path)
    finally: tmp.unlink(missing_ok=True)
    return cfg

if __name__=='__main__':
    update('config.yaml'); print('Fruit scenario enabled. Existing server, calibration and credentials preserved.')
