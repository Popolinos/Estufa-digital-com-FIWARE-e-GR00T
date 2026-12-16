"""Python client for the running greenhouse (host or container)."""
import json, time
from urllib.request import Request,urlopen
from urllib.error import HTTPError
class GreenhouseRobot:
    def __init__(self,url='http://localhost:9999'): self.url=url.rstrip('/')
    def request(self,path,data=None):
        req=Request(self.url+'/api/'+path,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json'})
        try:
            with urlopen(req,timeout=10) as r:return json.load(r)
        except HTTPError as e:raise RuntimeError(e.read().decode()) from e
    def reset(self):return self.request('reset',{})
    def status(self):return self.request('state')['robot']
    def map(self):return self.request('map')
    def go_to_table(self,table,row):return self.request('goto',{'table':table,'row':row})
    def go_home(self):return self.request('home',{})
    def execute_vla(self,instruction,success_mode='auto'):return self.request('vla',{'instruction':instruction,'success_mode':success_mode})
    def stop(self):return self.request('stop',{})
    def open_gripper(self):return self.request('gripper',{'close':False})
    def close_gripper(self):return self.request('gripper',{'close':True})
    def arm_initial(self):return self.request('arm_initial',{})
    def arm_transport(self):return self.request('arm_transport',{})
    def get_joint_positions(self):return self.status()['joints']
    def get_pose(self):return self.status()['pose']
    def wait(self,timeout=180):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            s=self.status()
            if s['state'] in ('ERROR','STOPPED'):raise RuntimeError(s['error'] or s['state'])
            if s['state'] in ('READY','FINISHED','IDLE'):return s
            time.sleep(.2)
        raise TimeoutError('Robô não finalizou; consulte status ou stop()')
