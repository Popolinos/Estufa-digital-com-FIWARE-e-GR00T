import argparse
import yaml
from pathlib import Path
from worlds.environment import Environment
p=argparse.ArgumentParser();p.add_argument('--world',choices=['reference','greenhouse','greenhouse-friendly'],default='reference');a=p.parse_args();root=Path(__file__).resolve().parents[1];load=lambda k:yaml.safe_load((root/'configs'/f'{k}.yaml').read_text());e=Environment(a.world,load('robot'),load('greenhouse_friendly_map' if a.world=='greenhouse-friendly' else 'greenhouse_map'))
try:
    print('Camera:',e.frame().shape,'Juntas:',e.robot.get_qpos().shape,'Pose:',e.pose(),'Alvos:',len(e.targets));assert e.frame().shape==(256,320,3)
    if a.world!='reference':assert len(e.targets)==24;print('Overview:',e.overview_frame().shape)
finally:e.close()
