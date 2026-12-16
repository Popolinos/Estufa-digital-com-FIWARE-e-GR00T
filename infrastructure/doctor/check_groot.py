"""TCP reachability only; does not validate the GR00T inference contract."""
import socket
from pathlib import Path
import yaml
server = yaml.safe_load(Path('/app/config.yaml').read_text())['groot']['server']
with socket.create_connection((server['host'], int(server['port'])), timeout=5):
    print('GR00T TCP endpoint reachable; policy handshake is not tested')
