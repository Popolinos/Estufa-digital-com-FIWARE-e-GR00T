"""Work pose calibration; all offsets are total advances from the original map."""
import math

DEFAULT_OFFSETS = {'greenhouse': 0.22, 'greenhouse-friendly': 0.12, 'greenhouse-fruit': 0.22}

def work_pose(point, world, navigation):
    x,y,yaw=map(float,point['work'])
    if 'bin_inner_half_size' in point: return [x,y,yaw]  # separate calibrated sorting pose
    offsets=navigation.get('work_forward_offset_m',DEFAULT_OFFSETS)
    d=float(offsets.get(world,DEFAULT_OFFSETS.get(world,0.0)))
    if not math.isfinite(d) or not -0.20 <= d <= 0.25:
        raise ValueError('Work offset must be between -0.20 and 0.25 m')
    return [x+d*math.cos(yaw),y+d*math.sin(yaw),yaw]

def head_pitch(world, cameras):
    if world == 'reference': return 0.0
    angle=float(cameras.get('head_pitch_down_deg',{}).get(world,0.0))
    if not math.isfinite(angle) or not 0 <= angle <= 15:
        raise ValueError('Head camera downward pitch must be 0..15 deg')
    return angle
