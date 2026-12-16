"""Check the required gated checkpoint before spending time building containers."""
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

token = Path(sys.argv[1]).read_text().strip()
if not token:
    raise SystemExit("Token Hugging Face ausente.")
for repo in ("nvidia/Cosmos-Reason2-2B", "nvidia/GR00T-N1.7-SimplerEnv-Fractal"):
    req = urllib.request.Request(f"https://huggingface.co/{repo}/resolve/main/config.json",
                                 headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            if response.status != 200:
                raise RuntimeError(f"HTTP {response.status}")
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"Sem acesso a {repo}: HTTP {exc.code}. Confira a aceitação da licença e o token; nenhum token foi exibido.")
    except Exception as exc:
        raise SystemExit(f"Não foi possível verificar {repo}: {type(exc).__name__}. Verifique a rede.")
print("Acesso aos modelos confirmado.")
