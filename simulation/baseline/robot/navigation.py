"""Differential-drive kinematics: turn in place, drive along heading, align.
The official SimplerEnv robot is fixed-root; these poses command its root,
not physical wheel torques. All headings use the logical base frame.
"""
import math
import numpy as np

EPS = 1e-10

def wrap(angle):
    return (angle + math.pi) % (2 * math.pi) - math.pi

def waypoints(current, target, aisle_y=0., approach=None):
    """Retreat to the aisle, travel along it, turn, approach the work pose."""
    x, y, yaw = map(float, current)
    tx, ty, ta = map(float, target)
    ax, ay, aa = (tx, aisle_y, ta) if approach is None else map(float, approach)
    if abs(ay - aisle_y) > EPS:
        raise ValueError('A pose approach deve estar no corredor central')
    # Keep the retreat heading (normally reverse straight away from the table).
    return [(x, aisle_y, yaw), (ax, aisle_y, aa), (tx, ty, ta)]

def differential_steps(start, end, speed, yaw_speed, dt, allow_reverse=False):
    """Yield (pose, v, omega) at each tick; |v| and |omega| are bounded.
    Straight segments have omega=0; rotations have v=0. No lateral motion.
    Last tick of each phase uses a reduced command to reach the exact goal.
    """
    p = np.asarray(start, dtype=float).copy()
    goal = np.asarray(end, dtype=float)
    if p.shape != (3,) or goal.shape != (3,) or not np.isfinite([p, goal]).all():
        raise ValueError('Pose inválida: esperado x, y, yaw finitos')
    if not all(math.isfinite(k) and k > 0 for k in (speed, yaw_speed, dt)):
        raise ValueError('Velocidades e tick devem ser positivos e finitos')
    p[2] = wrap(p[2])

    def turn(heading):
        delta = wrap(heading - p[2])
        while abs(delta) > EPS:
            step = math.copysign(min(abs(delta), yaw_speed * dt), delta)
            p[2] = wrap(p[2] + step)
            yield p.copy(), 0., step / dt
            delta = wrap(heading - p[2])

    dx, dy = goal[:2] - p[:2]
    distance = math.hypot(dx, dy)
    if distance > EPS:
        heading = math.atan2(dy, dx)
        direction = 1.
        if allow_reverse and abs(wrap(heading - p[2])) > math.pi / 2:
            heading = wrap(heading + math.pi)
            direction = -1.
        yield from turn(heading)
        remaining = distance
        while remaining > EPS:
            length = min(remaining, speed * dt)
            ds = direction * length
            p[0] += ds * math.cos(p[2])
            p[1] += ds * math.sin(p[2])
            remaining -= length
            yield p.copy(), ds / dt, 0.
    yield from turn(float(goal[2]))

# Backward-compatible pose iterator, now constrained to differential motion.
def interpolate(start, end, speed, yaw_speed, dt):
    for pose, _, _ in differential_steps(start, end, speed, yaw_speed, dt):
        yield pose
