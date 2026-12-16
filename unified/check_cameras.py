"""Read-only modality query. Run while the robot is idle; no reset or inference."""
import os,json
from .common import load
from robot.policy import validate_config

def main():
    from gr00t.policy.server_client import PolicyClient
    c=load()['groot']; s=c['server']; cam=c.get('cameras',{}); mode=cam.get('mode','single')
    client=PolicyClient(host=s['host'],port=int(s['port']),timeout_ms=s['timeout_ms'],api_token=os.getenv(s['token_env']) or None)
    try:
        mods=client.get_modality_config()
        video=mods['video']; keys=video['modality_keys'] if isinstance(video,dict) else video.modality_keys
        print('Server video modalities:',json.dumps(list(keys)))
        requested=('image',cam.get('wrist_key','wrist_image')) if mode=='dual' else ('image',)
        print('Requested camera mode:',mode)
        validate_config(mods,int(c['inference']['n_action_steps']),requested)
        print('Configured input contract matches the server. This does not validate training or camera calibration.')
    finally:client.close()
if __name__=='__main__':main()
