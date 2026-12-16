"""Keep the official GoogleFractalEnv wrapper and original agent/controllers.
For the greenhouse replace only the arena and task objects after official reset.
"""
import math,time
import numpy as np
from scipy.spatial.transform import Rotation
from robot.navigation import waypoints,differential_steps
from robot.camera import OrbitCamera
from robot.carry import Carry
from worlds.geometry import build_scene
LANG='annotation.human.action.task_description'
class Environment:
    def __init__(self,world,cfg,mp):
        import sapien.core as sapien
        from gr00t.eval.sim.SimplerEnv.simpler_env import GoogleFractalEnv
        self.physics_time_s=0.; self.sapien=sapien; self.world=world; self.cfg=cfg; self.mp=mp; self.target=None; self.overview=None; self.base_velocity=[0.,0.]; self.orbit=OrbitCamera()
        self.env=GoogleFractalEnv(cfg['reference_task'],(256,320)); self.raw=self.env.env.unwrapped
        try:
            self.obs,_=self.env.reset(seed=cfg['seed']); self.robot=self.raw.agent.robot; self.reference_qpos=self.robot.get_qpos().copy(); self.targets={}
            if world!='reference': self._greenhouse()
            self.reference_qpos=self.robot.get_qpos().copy() # actual startup pose of this world
            tcp=next(l for l in self.robot.get_links() if l.name=='link_gripper_tcp')
            self.carry=Carry(self.raw._scene,tcp,cfg.get('manual',{}).get('carry_assist',True) and world!='reference')
        except BaseException:
            self.env.env.close(); raise
    def _greenhouse(self):
        raw=self.raw; scene=raw._scene
        # Keep original renderer, lights, agent, camera mounts, IK, action semantics.
        raw.rgb_overlay_img=None
        scene.remove_actor(raw.arena); raw.arena=None
        old=raw.obj; scene.remove_actor(old)
        self.actors,self.targets=build_scene(scene,raw._renderer,self.sapien,self.cfg['scene'],self.mp,friendly=self.world=='greenhouse-friendly',fruit=self.world=='greenhouse-fruit')
        self.select_target(1,1); self._set_pose(self.mp['home']); raw.agent.controller.reset()
        for _ in range(int(raw.sim_freq*.5)): scene.step()
        self.rest_heights={key:float(actor.pose.p[2]) for key,actor in self.targets.items()}; self.raw.obj_height_after_settle=self.rest_heights[(1,1)]; self.target=None; self.obs=self.observe()
        if self.cfg.get("performance",{}).get("headless_overview",False): return
        from mani_skill2_real2sim.utils.sapien_utils import look_at
        c=self.cfg['scene']; self.overview=scene.add_camera('greenhouse_overview',c['overview_width'],c['overview_height'],math.radians(65),.05,40.)
        self.overview.set_pose(look_at([8,-11,12],[0,0,.9]))
    def select_target(self,table,row):
        a=self.targets[int(table),int(row)]; self.target=(int(table),int(row)); self.raw.obj=a
        self.raw.obj_height_after_settle=getattr(self,"rest_heights",{}).get(self.target,float(a.pose.p[2])); self.raw.consecutive_grasp=0; self.raw.lifted_obj=False; self.raw._initialize_episode_stats()
    def pose(self):
        p=self.robot.pose; yaw=Rotation.from_quat(np.roll(p.q,-1)).as_euler('xyz')[2]
        if self.world!='reference': yaw-=self.cfg['navigation']['yaw_offset_rad']
        return [float(p.p[0]),float(p.p[1]),float((yaw+math.pi)%(2*math.pi)-math.pi)]
    def _set_pose(self,p):
        x,y,yaw=map(float,p); n=self.cfg['navigation']; yaw+=n['yaw_offset_rad']; self.robot.set_pose(self.sapien.Pose([x,y,n['root_z']],[math.cos(yaw/2),0,0,math.sin(yaw/2)]))
    def observe(self):
        from mani_skill2_real2sim.utils.wrappers.observation import RGBDObservationWrapper
        obs=self.raw.get_obs(); wrapper=self.env.env
        while wrapper is not self.raw:
            if isinstance(wrapper,RGBDObservationWrapper):
                obs=wrapper.observation(obs); break
            wrapper=wrapper.env
        return self.env._process_observation(obs)
    def candidates(self):
        return list(self.targets.values()) if self.world!='reference' else [self.raw.obj]
    def check_grasp(self,actor):
        return bool(self.raw.agent.check_grasp(actor,max_angle=80))
    def lock_carry(self):
        return self.carry.lock(self.candidates(),self.check_grasp,self.sapien.Pose())
    def carried_name(self):
        a=self.carry.actor
        return a.name if a is not None else None
    def refresh_carry(self):
        self.carry.capture(self.candidates(),self.check_grasp)
    def arm_controller(self):
        return self.raw.agent.controller.controllers['arm']
    def hold_arm(self):
        from robot.manual import arm_indices
        joints=self.robot.get_active_joints(); q=self.robot.get_qpos(); idx=arm_indices([j.name for j in joints])
        for i in idx:
            joints[i].set_drive_target(float(q[i])); joints[i].set_drive_velocity_target(0.)
        # Reset only arm's Cartesian trajectory, not gripper or camera targets.
        self.arm_controller().reset()
    def begin_task(self,mode='auto',instruction=''):
        if self.world!='reference':
            self.refresh_carry()
            # Preserve identity of transported object even after changing destination.
            pick=mode=='pick' or (mode=='auto' and instruction.lower().split(' ',1)[0] in ('pick','grab','grasp','lift'))
            if self.carry.actor is not None and not pick:
                self.raw.obj=self.carry.actor
                key=next((k for k,a in self.targets.items() if a is self.raw.obj),None)
                if key is not None: self.raw.obj_height_after_settle=self.rest_heights[key]
            elif self.target is not None:
                self.select_target(*self.target)
        # Reset only evaluation bookkeeping, never world or physical controller.
        if self.world=='reference': return
        self.raw.consecutive_grasp=0; self.raw.lifted_obj=False; self.raw._initialize_episode_stats()
        wrapper=self.env.env
        while wrapper is not self.raw:
            if '_elapsed_steps' in vars(wrapper): wrapper._elapsed_steps=0
            wrapper=wrapper.env
        if '_elapsed_steps' in vars(self.raw): self.raw._elapsed_steps=0
        # Do not let a completed command's sticky action override a new one.
        self.clear_sticky()
    def grasp_status(self):
        grasp=(self.carry.drive is not None and self.carry.actor is self.raw.obj) or self.check_grasp(self.raw.obj)
        height=float(self.raw.obj.pose.p[2]-self.raw.obj_height_after_settle)
        return grasp,height>=float(self.cfg['scene']['lift_threshold_m']),height
    def configure_head_camera(self, pitch_deg):
        """Rotate the existing RGB sensor locally; never move head/arm joints.
        SAPIEN camera axes: +X forward, +Y left, +Z up; +Y rotation looks down.
        Preserve the reference camera and avoid cumulative rotations.
        """
        self.head_pitch_deg=0.0
        if self.world=='reference' or not pitch_deg: return
        import logging
        wrapper=self.raw._cameras.get('overhead_camera')
        if wrapper is None:
            raise RuntimeError('Original overhead_camera not found; set head_pitch_down_deg to 0')
        cam=wrapper.camera
        base=wrapper.camera_cfg.pose
        a=math.radians(float(pitch_deg))/2
        cam.set_local_pose(base*self.sapien.Pose([0.,0.,0.],[math.cos(a),0.,math.sin(a),0.]))
        self.head_pitch_deg=float(pitch_deg)
        self.obs=self.observe()
        logging.info('Original RGB camera: downward pitch %.1f deg (optical pose only)',pitch_deg)
    def work_diagnostics(self):
        """Measure actual root/object distance; projection is diagnostic, not proof of visibility."""
        p=np.asarray(self.pose()); obj=np.asarray(self.raw.obj.pose.p)
        report={'base_pose':p.tolist(),'object_world_m':obj.tolist(),
                'base_object_horizontal_m':float(np.linalg.norm(obj[:2]-p[:2])),
                'head_pitch_down_deg':float(getattr(self,'head_pitch_deg',0.0))}
        try:
            cam=self.raw._cameras['overhead_camera'].camera
            point=cam.get_extrinsic_matrix()@np.r_[obj,1.]
            if point[2]>0:
                uv=cam.get_intrinsic_matrix()@point[:3]; uv=uv[:2]/uv[2]
                uv=uv*np.array([320./cam.width,256./cam.height])
                report['object_center_pixel_320x256']=uv.tolist()
                report['center_in_frame']=bool(0<=uv[0]<320 and 0<=uv[1]<256)
            else: report['center_in_frame']=False
        except Exception as exc:
            report['projection_unavailable']=str(exc)
        return report
    def wrist_frame(self,settings):
        """Experimental TCP-mounted RGB camera, separate from official head image."""
        if getattr(self,'wrist_camera',None) is None:
            from mani_skill2_real2sim.utils.sapien_utils import look_at
            tcp=next(l for l in self.robot.get_links() if l.name=='link_gripper_tcp')
            pose=look_at(settings.get('eye_tcp_m',[-.12,0,.07]),settings.get('look_at_tcp_m',[.06,0,0]))
            self.wrist_camera=self.raw._scene.add_mounted_camera('diagnostic_wrist',tcp,pose,int(settings.get('width',320)),int(settings.get('height',256)),math.radians(float(settings.get('fovy_deg',65))),.01,5.)
        self.raw._scene.update_render(); self.wrist_camera.take_picture()
        return (np.clip(self.wrist_camera.get_float_texture('Color')[...,:3],0,1)*255).astype(np.uint8)
    def pick_geometry(self):
        tcp=next(l for l in self.robot.get_links() if l.name=='link_gripper_tcp')
        p=np.asarray(tcp.pose.p); obj=np.asarray(self.raw.obj.pose.p)
        return {'tcp_world_m':p.tolist(),'object_world_m':obj.tolist(),'tcp_object_distance_m':float(np.linalg.norm(p-obj)), 'base_pose':self.pose()}
    def frame(self): return np.asarray(self.obs['video.image'],dtype=np.uint8)
    def overview_frame(self):
        if self.overview is None: return self.frame()
        from mani_skill2_real2sim.utils.sapien_utils import look_at
        eye,center=self.orbit.pose(self.pose()[:2]); self.overview.set_pose(look_at(eye,center))
        self.raw._scene.update_render(); self.overview.take_picture(); return (np.clip(self.overview.get_float_texture('Color')[...,:3],0,1)*255).astype(np.uint8)
    def navigate(self,target,stop,publish,approach=None):
        if self.world=='reference': raise ValueError('Navegação apenas na estufa')
        n=self.cfg['navigation']; scene=self.raw._scene
        if n.get('drive_model','differential')!='differential': raise ValueError('Somente base diferencial suportada')
        links={l.name for l in self.robot.get_links()}; prior=self.pose()
        self.target=None  # do not allow VLA to use the old row after a stop/failure
        # Fixed-root original agent: command a differential-drive root trajectory.
        # No wheel torques, slip or dynamic traction are simulated.
        last_visual=0.
        try:
            self.lock_carry()
            self.hold_arm()
            for i,dest in enumerate(waypoints(prior,target,n.get('aisle_y',0.),approach)):
                for p,v,omega in differential_steps(self.pose(),dest,n['speed_m_s'],n['yaw_speed_rad_s'],n['tick_s'],allow_reverse=i==0 and n.get('reverse_retreat',True)):
                    if stop.is_set(): return False
                    tick_start=time.monotonic(); previous=self.pose(); self.base_velocity=[v,omega]; self._set_pose(p)
                    for _ in range(max(1,round(self.raw.sim_freq*n['tick_s']))):
                        if self.raw.agent.controller.balance_passive_force:
                            self.robot.set_qf(self.robot.compute_passive_force(external=False))
                        else: self.robot.set_qf(np.zeros(self.robot.dof))
                        scene.step(); self.physics_time_s+=1./self.raw.sim_freq
                    if n['stop_on_contact']:
                        for contact in scene.get_contacts():
                            a,b=contact.actor0.name,contact.actor1.name
                            if a in links: other=b
                            elif b in links: other=a
                            else: continue
                            if other.startswith('greenhouse_static_') or other.startswith('gh_crate'):
                                if any(np.linalg.norm(pt.impulse)>1e-4 for pt in contact.points):
                                    self._set_pose(previous); raise RuntimeError('Contato durante navegação: '+other+'; ajuste pose/rota em YAML')
                    if not self.cfg.get("performance",{}).get("headless_overview",False) and time.monotonic()-last_visual>self.cfg.get('performance',{}).get('navigation_frame_interval_s',.5):
                        self.obs=self.observe(); publish(True); last_visual=time.monotonic()
                    else: publish(False)
                    if stop.wait(max(0.,n['tick_s']-(time.monotonic()-tick_start))): return False
            return not stop.is_set()
        finally:
            self.base_velocity=[0.,0.]
            self.hold_arm(); self.obs=self.observe(); publish(True)
    def clear_sticky(self):
        self.env.sticky_action_is_on=False; self.env.sticky_gripper_action=0.; self.env.gripper_action_repeat=0
        self.env.previous_gripper_action=None
    def initial_arm(self,stop,publish,transport=False):
        # Original reset pose, measured after official reset; leave base and fingers alone.
        from robot.manual import arm_indices, smooth_joint_targets, transport_goal
        joints=self.robot.get_active_joints(); names=[j.name for j in joints]
        idx=arm_indices(names); start=self.robot.get_qpos().copy(); goal=self.reference_qpos.copy()
        cfg=self.cfg.get('manual',{}); scene=self.raw._scene; hz=float(self.raw.sim_freq)
        held=self.lock_carry()
        if transport:
            if held is None: raise RuntimeError('Pose transporte: nenhum objeto agarrado; pegue um objeto primeiro')
            goal=transport_goal(self.robot,self.arm_controller(),self.sapien,cfg)
        tick=1./hz; last=0.
        try:
            for q in smooth_joint_targets(start,goal,idx,tick,float(cfg.get('transport_speed_rad_s',.35) if transport or held is not None else cfg.get('arm_return_speed_rad_s',.7))):
                if stop.is_set(): return False
                for i in idx:
                    joints[i].set_drive_target(float(q[i])); joints[i].set_drive_velocity_target(0.)
                if self.raw.agent.controller.balance_passive_force:
                    self.robot.set_qf(self.robot.compute_passive_force(external=False))
                scene.step(); self.physics_time_s+=1./hz
                if time.monotonic()-last>self.cfg.get("performance",{}).get("arm_snapshot_interval_s",.4):
                    if not self.cfg.get("performance",{}).get("headless_overview",False): self.obs=self.observe()
                    publish(True); last=time.monotonic()
            for _ in range(round(hz*.35)):
                if stop.is_set(): return False
                if self.raw.agent.controller.balance_passive_force:
                    self.robot.set_qf(self.robot.compute_passive_force(external=False))
                scene.step(); self.physics_time_s+=1./hz
            error=float(np.max(np.abs(self.robot.get_qpos()[idx]-goal[idx])))
            if error>float(cfg.get('arm_return_tolerance_rad',.10)):
                raise RuntimeError(f'Pose do braço não atingida: erro {error:.3f} rad; verifique colisões')
            return True
        finally:
            # Hold current pose, and resynchronize original Cartesian controller.
            q=self.robot.get_qpos()
            for i in idx:
                joints[i].set_drive_target(float(q[i])); joints[i].set_drive_velocity_target(0.)
            self.hold_arm(); self.obs=self.observe(); publish(True)
    def step(self,action):
        obs,reward,done,truncated,info=self.env.step(action); self.obs=obs
        hz=getattr(self.raw,"control_freq",getattr(self.raw,"_control_freq",None))
        steps=getattr(self.raw,"_sim_steps_per_control",None)
        self.physics_time_s+=float(steps)/self.raw.sim_freq if steps is not None else 1./float(hz or self.cfg.get("control_hz_fallback",3))
        return bool(info.get('success',False)),bool(done),bool(truncated),info
    def close(self):
        self.carry.clear(); self.env.env.close()
