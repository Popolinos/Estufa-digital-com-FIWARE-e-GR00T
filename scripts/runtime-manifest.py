import hashlib,json,platform,subprocess
from datetime import datetime,timezone
from pathlib import Path
def run(*args):
    try:return subprocess.check_output(args,text=True,stderr=subprocess.DEVNULL).strip()
    except Exception:return None
def read(path):
    try:return json.loads(Path(path).read_text())
    except (OSError,ValueError):return None
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
record={"timestamp_utc":datetime.now(timezone.utc).isoformat(),
        "repo_commit":run("git","rev-parse","HEAD"),
        "groot_source_commit":run("git","-C",".local/Isaac-GR00T","rev-parse","HEAD"),
        "groot_model":read(".local/groot-state/model.json"),
        "sim_client_revision":run("docker","compose","--profile","integrated","exec","-T","simulation","cat","/opt/groot-revision.txt"),
        "gpu":run("nvidia-smi","--query-gpu=name,driver_version,memory.total","--format=csv"),
        "docker":run("docker","version","--format","{{.Server.Version}}"),
        "compose":run("docker","compose","version","--short"),
        "images":run("docker","compose","--profile","integrated","--profile","groot","images"),
        "platform":platform.platform(),
        "config_sha256":digest("config.yaml")}
Path("results").mkdir(exist_ok=True)
Path("results/runtime-manifest.json").write_text(json.dumps(record,indent=2)+"\n")
print("Manifesto: results/runtime-manifest.json")
