"""Managed GR00T service. Uses the official N1.7 policy and SimplerEnv wrapper."""
import json
import os
from pathlib import Path

from huggingface_hub import snapshot_download
from gr00t.data.embodiment_tags import EmbodimentTag
from gr00t.policy.gr00t_policy import Gr00tPolicy, Gr00tSimPolicyWrapper
from gr00t.policy.server_client import PolicyServer

MODEL = "nvidia/GR00T-N1.7-SimplerEnv-Fractal"
STATE = Path("/groot-state/model.json")
revision = os.environ.get("GROOT_MODEL_REVISION", "main")
token = os.environ.get("GROOT_API_TOKEN")
if not token:
    raise SystemExit("Missing local GR00T API token; run iniciar.sh first.")
# Freeze the weight snapshot on first successful download. An explicitly selected
# new revision supersedes the old lock. Never silently reuse another model.
if STATE.exists():
    old = json.loads(STATE.read_text())
    if old.get("requested_revision") == revision and old.get("repo_id") == MODEL:
        revision = old["snapshot"]
path = Path(snapshot_download(repo_id=MODEL, revision=revision))
info = {"repo_id": MODEL, "requested_revision": os.environ.get("GROOT_MODEL_REVISION", "main"),
        "snapshot": path.name, "embodiment": "SIMPLER_ENV_GOOGLE",
        "server_checkout": os.environ.get("GROOT_REF", ""),
        "backbone_revision": "resolved by upstream loader; see HF cache"}
tmp = STATE.with_suffix(".tmp")
tmp.write_text(json.dumps(info, indent=2) + "\n")
tmp.replace(STATE)
policy = Gr00tPolicy(model_path=str(path), embodiment_tag=EmbodimentTag.resolve("SIMPLER_ENV_GOOGLE"), device="cuda:0", strict=True)
policy = Gr00tSimPolicyWrapper(policy)
print("GR00T loaded; starting authenticated policy endpoint", flush=True)
with PolicyServer(policy=policy, host="0.0.0.0", port=5555, api_token=token) as server:
    server.run()
