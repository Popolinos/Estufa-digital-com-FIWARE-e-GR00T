"""C0 fixed nominal Cartesian waypoints. No reading of perturbed fruit pose for control."""
import numpy as np
from .science import trace, pick_judge, assess, spec

def run(manager,g):
    from robot.manual import arm_indices,smooth_joint_targets
    e=manager.env; actor,judge=pick_judge(e); point=e.mp['tables'][e.target[0]]['rows'][e.target[1]]
    params=spec()['baseline']; fruit=point['fruit']; cal=params.get(fruit,{})
    # Calibration is fixed before measurement. Target coordinates are from the map, never actor.pose.
    nominal=np.asarray(point['object_position'],float)
    offset=np.asarray(cal.get('tcp_offset_world_m',[0.,0.,0.]),float)
    clearance=float(cal.get('approach_height_m',.12)); lift=float(cal.get('lift_height_m',.12))
    q=e.arm_controller().ee_pose_at_base.q
    if 'tcp_quaternion_wxyz_base' in cal:q=np.asarray(cal['tcp_quaternion_wxyz_base'],float)
    arm=e.arm_controller(); joints=e.robot.get_active_joints(); idx=arm_indices([j.name for j in joints])
    hz=float(e.raw.sim_freq); mask=np.zeros(e.robot.dof,dtype=bool); mask[idx]=True
    def move(world_position):
        local=e.robot.pose.inv()*e.sapien.Pose(world_position)
        start=e.robot.get_qpos().copy()
        goal,ok,_=arm.pmodel.compute_inverse_kinematics(arm.ee_link_idx,e.sapien.Pose(local.p,q),
                   initial_qpos=start,active_qmask=mask,max_iterations=200)
        if not ok or not np.isfinite(goal).all():raise RuntimeError('C0 nominal IK unsolved')
        trace('motion_begin',command_id=g.command['command_id'],kind='C0_waypoint')
        try:
            for p in smooth_joint_targets(start,goal,idx,1/hz,float(params.get('speed_rad_s',.7))):
                g.check()
                for i in idx:joints[i].set_drive_target(float(p[i]));joints[i].set_drive_velocity_target(0.)
                if e.raw.agent.controller.balance_passive_force:e.robot.set_qf(e.robot.compute_passive_force(external=False))
                e.raw._scene.step();e.physics_time_s+=1/hz
                manager.publish_snapshot()
            e.hold_arm();e.obs=e.observe()
        finally:trace('motion_end',command_id=g.command['command_id'],kind='C0_waypoint')
    p=nominal+offset
    manager.phase_set('manipulating')
    move(p+[0,0,clearance]);move(p)
    manager.gripper(g,True)
    move(p+[0,0,lift])
    # Hold at final pose for 1.1 seconds simulator time, using real grasp predicate.
    for i in range(int(hz*1.2)+1):
        g.check()
        if e.raw.agent.controller.balance_passive_force:e.robot.set_qf(e.robot.compute_passive_force(external=False))
        e.raw._scene.step();e.physics_time_s+=1/hz
        if i%max(1,int(hz/20))==0:
            if assess(e,actor,judge,g.command['command_id']):return 'success'
        manager.publish_snapshot()
    g.result_reason='independent_grasp_or_lift_failed'
    return 'failure'
