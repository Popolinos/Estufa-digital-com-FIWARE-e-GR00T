"""Temporary physical retention for manual moves; never attaches ungrasped objects."""
class Carry:
    def __init__(self, scene, tcp, enabled=True):
        self.scene=scene; self.tcp=tcp; self.enabled=enabled; self.actor=None; self.drive=None
    def capture(self, candidates, check_grasp):
        if self.drive is not None: return self.actor
        self.actor=next((a for a in candidates if a is not None and check_grasp(a)),None)
        return self.actor
    def lock(self, candidates, check_grasp, identity_pose):
        actor=self.capture(candidates,check_grasp)
        if actor is None or self.drive is not None or not self.enabled: return actor
        # Identical world frames at attachment time: no jump or repositioning.
        relative=self.tcp.pose.inv()*actor.pose
        drive=self.scene.create_drive(self.tcp,relative,actor,identity_pose)
        try: drive.lock_motion(True,True,True,True,True,True)
        except BaseException:
            self.scene.remove_drive(drive); raise
        self.drive=drive
        return actor
    def unlock(self):
        if self.drive is not None:
            self.scene.remove_drive(self.drive); self.drive=None
    def clear(self):
        self.unlock(); self.actor=None
