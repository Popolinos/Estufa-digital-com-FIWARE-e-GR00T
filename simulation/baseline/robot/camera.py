"""Orbit/pan/zoom model, applied exclusively by the simulator worker."""
import math
import numpy as np
class OrbitCamera:
    def __init__(self): self.reset()
    def reset(self):
        self.center=np.array([0.,0.,.9]); delta=np.array([8.,-11.,12.])-self.center
        self.distance=float(np.linalg.norm(delta)); self.azimuth=math.atan2(delta[1],delta[0]); self.elevation=math.asin(delta[2]/self.distance); self.follow=False
    def apply(self,event):
        kind=event['kind']
        if kind=='reset': self.reset(); return
        if kind=='follow': self.follow=bool(event['enabled']); return
        x,y=float(event.get('dx',0)),float(event.get('dy',0))
        if not math.isfinite(x) or not math.isfinite(y): raise ValueError('Câmera: delta inválido')
        x,y=np.clip([x,y],-500,500)
        if kind=='orbit':
            self.azimuth=(self.azimuth-x*.008+math.pi)%(2*math.pi)-math.pi
            self.elevation=float(np.clip(self.elevation+y*.008,-.15,1.52))
        elif kind=='zoom': self.distance=float(np.clip(self.distance*math.exp(y*.002),.5,30.))
        elif kind=='pan':
            self.follow=False
            right=np.array([-math.sin(self.azimuth),math.cos(self.azimuth),0.]); forward=np.array([-math.cos(self.azimuth),-math.sin(self.azimuth),0.])
            self.center=np.clip(self.center+(right*x+forward*y)*self.distance*.002,[-10,-10,.2],[10,10,5])
        else: raise ValueError('Comando de câmera inválido')
    def pose(self,robot_xy):
        center=self.center.copy()
        if self.follow: center=np.array([float(robot_xy[0]),float(robot_xy[1]),.9])
        delta=self.distance*np.array([math.cos(self.elevation)*math.cos(self.azimuth),math.cos(self.elevation)*math.sin(self.azimuth),math.sin(self.elevation)])
        eye=center+delta; eye[2]=max(.12,eye[2]); return eye,center
