"""Launch the original baseline with the central configuration."""
import os, sys
import stage2_config
os.execv(sys.executable, [sys.executable, "-m", "robot.server", "--world", sys.argv[1]])
