import numpy as np
from robot.task import TaskCheck
from robot.camera import OrbitCamera

def test_previous_success_cannot_finish_new_command():
    t=TaskCheck('Pick up the orange cylinder','auto',True,True,6)
    assert not any(t.update(True,True) for _ in range(40))
    assert not any(t.update(True,False) for _ in range(10))
    t.update(False,False); t.update(False,False)
    assert [t.update(True,True) for _ in range(6)]==[False]*5+[True]

def test_new_pick_needs_continuous_lift():
    t=TaskCheck('Pick up the orange cylinder','auto',False,False,6)
    assert not any(t.update(True,False) for _ in range(20))
    assert not any(t.update(True,True) for _ in range(5))
    assert not t.update(False,False)
    assert [t.update(True,True) for _ in range(6)]==[False]*5+[True]

def test_place_is_not_pick_success():
    t=TaskCheck('Place the cylinder on the table','auto',True,True,6)
    assert t.mode=='manual'
    assert all(t.update(True,True) is None for _ in range(40))

def test_release_needs_grasp_then_release():
    t=TaskCheck('Release the object','auto',True,True,6)
    assert not any(t.update(True,True) for _ in range(20))
    assert [t.update(False,False) for _ in range(6)]==[False]*5+[True]
    t=TaskCheck('Release the object','auto',False,False,6)
    assert not any(t.update(False,False) for _ in range(20))

def test_orbit_camera():
    c=OrbitCamera(); eye,center=c.pose([0,0]); assert np.allclose(eye,[8,-11,12])
    c.apply({'kind':'orbit','dx':40,'dy':30}); assert not np.allclose(c.pose([0,0])[0],eye)
    d=c.distance;c.apply({'kind':'zoom','dy':-200});assert c.distance<d
    c.apply({'kind':'follow','enabled':True});assert np.allclose(c.pose([2,3])[1],[2,3,.9])
    c.apply({'kind':'pan','dx':20,'dy':10});assert not c.follow
    c.apply({'kind':'reset'});assert np.allclose(c.pose([0,0])[0],eye)
