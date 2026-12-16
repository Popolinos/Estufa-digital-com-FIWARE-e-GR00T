"""Routing and placement checks for the optional fruit scenario."""
WORLD='greenhouse-fruit'

def valid_target(world,op,target):
    t,r=target['table'],target['row']
    return (1<=t<=6 and 1<=r<=4) or (world==WORLD and op=='goto' and t==7 and r in (1,2,3))

BIN_COLORS={'apple':'red','banana':'yellow','eggplant':'purple'}

def fruit_instruction(mp,target,place=False):
    pt=mp['tables'][target['table']]['rows'][target['row']]; kind=pt['fruit']
    return f"Place the {kind} in the {BIN_COLORS[kind]} bin" if place else f'Pick up the {kind} from the table'

def in_bin(position,pt):
    """Center inside the intended receptacle and below its rim; not a grasp test."""
    x,y,z=map(float,position); bx,by,_=pt['object_position']; hx,hy=pt['bin_inner_half_size']
    return abs(x-bx)<hx and abs(y-by)<hy and pt['bin_floor_z']<=z<=pt['bin_rim_z']
