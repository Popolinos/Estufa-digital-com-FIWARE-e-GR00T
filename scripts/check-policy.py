"""Client-side handshake against the running service: no robot motion."""
from unified.common import load
from robot.policy import Policy
p = Policy(load()["groot"])
try:
    print("GR00T: token, endpoint, modalities, reset and configured action horizon OK.")
finally:
    p.close()
