"""Translate central configuration to the unchanged baseline simulator."""
import sys, shutil
from pathlib import Path
import yaml
root = Path('/app')
cfg = yaml.safe_load((root / 'unified_config.yaml').read_text())
for name in ('groot', 'robot'):
    (root / 'configs' / f'{name}.yaml').write_text(yaml.safe_dump(cfg[name], sort_keys=False))
for name in ('greenhouse_map', 'greenhouse_friendly_map'):
    shutil.copyfile(root / 'unified_maps' / f'{name}.yaml', root / 'configs' / f'{name}.yaml')
if sys.version_info[:2] != (3, 10):
    raise RuntimeError('Expected Python 3.10 for SimplerEnv')
