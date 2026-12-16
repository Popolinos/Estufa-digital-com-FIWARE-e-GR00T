"""Run NVIDIA's original rollout for a baseline, separate from the web app."""
import argparse,os,subprocess,sys,yaml
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--episodes',type=int,default=1);p.add_argument('--chunk',type=int,default=1);a=p.parse_args()
c=yaml.safe_load(Path('/app/configs/groot.yaml').read_text());s=c['server'];cmd=[sys.executable,'gr00t/eval/rollout_policy.py','--env-name','simpler_env_google/google_robot_pick_coke_can','--policy-client-host',s['host'],'--policy-client-port',str(s['port']),'--n-envs','1','--n-episodes',str(a.episodes),'--n-action-steps',str(a.chunk),'--max-episode-steps','300','--video-dir','/app/results/official']
if os.getenv(s['token_env']): raise SystemExit('O rollout CLI oficial não aceita token nesta interface; use a interface web ou servidor de teste protegido.')
raise SystemExit(subprocess.call(cmd,cwd='/opt/Isaac-GR00T'))
