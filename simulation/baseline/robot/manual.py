"""Manual-only commands, independent of the GR00T action contract."""
import math
import numpy as np
ARM_NAMES=('joint_torso','joint_shoulder','joint_bicep','joint_elbow','joint_forearm','joint_wrist','joint_gripper')
def arm_indices(names):
    missing=set(ARM_NAMES)-set(names)
    if missing: raise ValueError('Juntas originais ausentes: '+', '.join(sorted(missing)))
    return [names.index(k) for k in ARM_NAMES]
def smooth_joint_targets(start,goal,indices,dt,speed):
    start,goal=np.asarray(start,float),np.asarray(goal,float)
    if not (dt>0 and speed>0): raise ValueError('dt e velocidade positivos')
    delta=goal[indices]-start[indices]; steps=max(1,math.ceil(1.5*float(np.max(np.abs(delta)))/(dt*speed)))
    for i in range(1,steps+1):
        t=i/steps; q=start.copy(); q[indices]+=delta*(3*t*t-2*t*t*t); yield q

def gripper_command(close,cfg):
    return float(cfg.get('gripper_close_action',0.) if close else cfg.get('gripper_open_action',1.))


def transport_goal(robot, arm, sapien, cfg):
    """Lift TCP vertically, preserve orientation, solve only seven arm joints."""
    start=robot.get_qpos().copy(); idx=arm_indices([j.name for j in robot.get_active_joints()])
    pose=arm.ee_pose_at_base; p=np.array(pose.p, dtype=float); goal_z=max(p[2],float(cfg['transport_tcp_z_base_m']))
    if goal_z-p[2]<.005: return start
    p[2]=goal_z; mask=np.zeros(robot.dof,dtype=bool); mask[idx]=True
    result,ok,error=arm.pmodel.compute_inverse_kinematics(arm.ee_link_idx,sapien.Pose(p,pose.q),initial_qpos=start,active_qmask=mask,max_iterations=200)
    if not ok or not np.isfinite(result).all(): raise RuntimeError('Pose transporte inalcançável; ajuste transport_tcp_z_base_m em robot.yaml')
    goal=start.copy(); goal[idx]=result[idx]; return goal
