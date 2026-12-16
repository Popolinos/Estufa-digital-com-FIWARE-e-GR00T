#!/usr/bin/env bash
# PEL220: one-command local installation + launch. Run as the desktop user.
set -Eeuo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
ROOT=$PWD
ORIGINAL_ARGS=("$@")
world=greenhouse-fruit
mode=full
gui=1
policy=managed
yes=0
log() { printf '\n==> %s\n' "$*"; }
die() { printf '\nERRO: %s\n' "$*" >&2; exit 1; }
trap 'echo "Falha na etapa do instalador (linha $LINENO). Consulte a mensagem acima e o README; execute novamente após corrigir." >&2' ERR
help() {
cat <<'EOF'
Uso: bash iniciar.sh [opções]
  (sem opções)          Instala o necessário, inicia toda a estufa de frutas e abre Godot
  --mundo NOME          greenhouse | greenhouse-friendly | greenhouse-fruit | reference
  --headless            Não abre a janela; backend completo
  --infra               Apenas MQTT/FIWARE/histórico, sem GPU, sem GR00T
  --groot-only          Prepara modelo e imagem do simulador, inicia só GR00T (para pesquisas)
  --groot-externo       Não sobe o modelo local; configure host/porta/token antes
  --sem-vla             Abre a simulação sem modelo; não é um ensaio de manipulação
  --parar               Para os serviços deste projeto, inclusive GR00T; preserva volumes
  --sim                 Autoriza os prompts de instalação/grupo Docker/reinício do daemon
  --help                Mostra esta ajuda (sem instalar nada)
EOF
}
confirm() {
  [[ "$yes" == 1 ]] && return 0
  [[ -t 0 ]] || die "$1 Execute interativamente ou use --sim após ler o README."
  read -r -p "$1 [s/N] " ans
  [[ "$ans" =~ ^[sSyY]$ ]] || die "Operação cancelada; nenhum serviço alheio foi removido."
}
while (($#)); do
  case "$1" in
    --mundo) [[ $# -ge 2 ]] || die "Falta o nome do mundo."; world="$2"; shift;;
    --headless) gui=0;;
    --infra) mode=infra; gui=0;;
    --groot-only) mode=groot; gui=0;;
    --groot-externo) policy=external;;
    --sem-vla) policy=none;;
    --parar) mode=stop; gui=0;;
    --sim) yes=1;;
    --help|-h) help; exit 0;;
    *) die "Opção desconhecida: $1 (use --help)";;
  esac
  shift
done
case "$world" in greenhouse|greenhouse-friendly|greenhouse-fruit|reference) ;; *) die "Mundo inválido: $world";; esac
if [[ "$mode" == groot && "$policy" != managed ]]; then die "--groot-only exige o GR00T gerenciado."; fi
if [[ "$mode" == stop ]]; then
  [[ -f .env ]] || { echo "Não há instalação deste projeto."; exit 0; }
  bash tasks.sh stop
  docker compose --profile groot stop groot
  echo "Serviços parados; dados preservados. Feche a janela Godot se ainda estiver aberta."
  exit 0
fi
[[ $EUID -ne 0 ]] || die "Execute como usuário normal, sem sudo; o script só usa sudo para o sistema."
[[ "$(uname -m)" == x86_64 ]] || die "Esta entrega automatiza Linux x86_64."
[[ -r /etc/os-release ]] || die "Distribuição Linux não identificada."
. /etc/os-release
[[ "${ID:-}" == ubuntu && "${VERSION_ID:-}" =~ ^(22\.04|24\.04)$ ]] || die "Instalador automático preparado para Ubuntu 22.04/24.04. Veja docs/instalacao.md."
command -v sudo >/dev/null || die "sudo é necessário para instalar dependências do sistema."
umask 077
mkdir -p .local
# Serialize startup to avoid competing installers, but release before starting GUI.
exec 8>.local/install.lock
flock -n 8 || die "Outro instalador deste projeto está em andamento."
apt_install() { sudo apt-get update && sudo apt-get install -y --no-install-recommends "$@"; }
get_env() { sed -n "s/^$1=//p" .env | tail -1; }
set_env() {
  python3 - "$1" "$2" <<'PY'
from pathlib import Path
import os,sys,tempfile
p=Path(".env"); k,v=sys.argv[1:]
assert k.isidentifier() and "\n" not in v and "\r" not in v
lines=p.read_text().splitlines()
lines=[x for x in lines if not x.startswith(k+"=")]
fd,tmp=tempfile.mkstemp(dir=".",prefix=".env.tmp.")
with os.fdopen(fd,"w") as f:f.write("\n".join(lines+[k+"="+v])+"\n")
os.chmod(tmp,0o600);os.replace(tmp,p)
PY
}
# Base host tooling, only when absent.
pkgs=()
for pair in curl:curl gpg:gnupg git:git unzip:unzip python3:python3; do
  command -v "${pair%%:*}" >/dev/null || pkgs+=("${pair#*:}")
done
if [[ "$mode" != infra ]] && ! git lfs version >/dev/null 2>&1; then pkgs+=(git-lfs); fi
if ! dpkg-query -W -f='${Status}' ca-certificates 2>/dev/null | grep -q 'install ok installed'; then pkgs+=(ca-certificates); fi
if (("${#pkgs[@]}")); then log "Instalando ferramentas: ${pkgs[*]}"; apt_install "${pkgs[@]}"; fi
docker_repo() {
  sudo install -d -m 0755 /etc/apt/keyrings
  curl --fail --show-error --silent --location --retry 3 https://download.docker.com/linux/ubuntu/gpg -o .local/docker.asc
  sudo install -m 0644 .local/docker.asc /etc/apt/keyrings/estufa-docker.asc
  printf 'deb [arch=%s signed-by=/etc/apt/keyrings/estufa-docker.asc] https://download.docker.com/linux/ubuntu %s stable\n' "$(dpkg --print-architecture)" "$VERSION_CODENAME" | sudo tee /etc/apt/sources.list.d/estufa-docker.list >/dev/null
}
if ! command -v docker >/dev/null; then
  log "Instalando Docker Engine e Compose"
  docker_repo
  apt_install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
elif ! docker compose version >/dev/null 2>&1; then
  log "Instalando apenas o plugin Compose"
  if apt-cache show docker-compose-plugin >/dev/null 2>&1; then apt_install docker-compose-plugin
  elif apt-cache show docker-compose-v2 >/dev/null 2>&1; then apt_install docker-compose-v2
  else docker_repo; apt_install docker-compose-plugin; fi
fi
if ! docker info >/dev/null 2>&1; then
  if ! sudo docker info >/dev/null 2>&1; then
    log "Iniciando o daemon Docker"
    sudo systemctl start docker
  fi
  if ! docker info >/dev/null 2>&1; then
    sudo docker info >/dev/null || die "Daemon Docker indisponível."
    confirm "Permitir Docker ao usuário $USER (grupo docker equivale a acesso administrativo)?"
    sudo usermod -aG docker "$(id -un)"
    # sg activates membership in this shell's child; no logout/reboot needed.
    flock -u 8; exec 8>&-
    printf -v rerun '%q ' bash "$ROOT/iniciar.sh" "${ORIGINAL_ARGS[@]}"
    exec sg docker -c "$rerun"
  fi
fi
docker compose version
bash tasks.sh setup
set_env ESTUFA_UID "$(id -u)"
set_env ESTUFA_GID "$(id -g)"
if [[ "$mode" == infra ]]; then
  log "Iniciando infraestrutura sem GPU"
  bash tasks.sh infra
  echo "Orion: http://127.0.0.1:$(get_env ORION_PORT)/version"
  echo "Histórico: http://127.0.0.1:$(get_env HISTORY_PORT)/v1/saude"
  exit 0
fi

# Host NVIDIA driver can't safely be installed/rebooted from an app launcher.
command -v nvidia-smi >/dev/null && nvidia-smi >/dev/null || die "Driver NVIDIA no host indisponível. Instale/reinicie pelo Ubuntu e execute novamente; não sobescrevemos drivers do sistema."
log "Verificando GPU NVIDIA no Docker"
probe=nvidia/cuda:12.8.0-base-ubuntu24.04
if ! docker run --rm --gpus all "$probe" nvidia-smi >.local/gpu-check.log 2>&1; then
  if ! docker info --format '{{json .Runtimes}}' | grep -q '"nvidia"'; then
    if ! command -v nvidia-ctk >/dev/null; then
      log "Instalando NVIDIA Container Toolkit"
      sudo install -d -m 0755 /usr/share/keyrings
      curl -fsSL --retry 3 https://nvidia.github.io/libnvidia-container/gpgkey -o .local/nvidia-key
      gpg --batch --yes --dearmor -o .local/nvidia-container-toolkit.gpg .local/nvidia-key
      sudo install -m 0644 .local/nvidia-container-toolkit.gpg /usr/share/keyrings/estufa-nvidia-container-toolkit.gpg
      curl -fsSL --retry 3 https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/estufa-nvidia-container-toolkit.gpg] https://#g' | sudo tee /etc/apt/sources.list.d/estufa-nvidia-container-toolkit.list >/dev/null
      apt_install nvidia-container-toolkit
    fi
    if [[ -n "$(docker ps -q)" ]]; then confirm "Configurar a GPU exige reiniciar o Docker, podendo interromper outros containers. Continuar?"; fi
    sudo nvidia-ctk runtime configure --runtime=docker
    sudo systemctl restart docker
    docker run --rm --gpus all "$probe" nvidia-smi >.local/gpu-check.log 2>&1 || { cat .local/gpu-check.log >&2; die "GPU ainda não acessível."; }
  else
    cat .local/gpu-check.log >&2
    die "Docker já tem runtime NVIDIA, mas o teste falhou; confira driver, rede e GPU."
  fi
fi
cat .local/gpu-check.log
avail=$(df -Pk . | awk 'END{print $4}')
if [[ "$avail" =~ ^[0-9]+$ ]] && (( avail < 30*1024*1024 )); then
  echo "ATENÇÃO: menos de 30 GiB livres nesta partição; modelos e imagens podem precisar de muito mais espaço."
fi

# Resolve the upstream ref once; server and client use the same revision.
ref=$(get_env GROOT_REF); ref=${ref:-main}
[[ "$ref" =~ ^[a-zA-Z0-9._/-]+$ && "$ref" != -* ]] || die "GROOT_REF inválida."
src=.local/Isaac-GR00T
if [[ -d "$src/.git" ]] && git -C "$src" rev-parse --verify HEAD >/dev/null 2>&1; then
  current=$(git -C "$src" rev-parse HEAD)
else current=""; fi
if [[ "$ref" == main && -n "$current" ]]; then ref=$current; fi
if [[ "$current" != "$ref" ]]; then
  log "Baixando código NVIDIA Isaac-GR00T ($ref)"
  mkdir -p "$src"
  if [[ ! -d "$src/.git" ]]; then
    git -C "$src" init -q
    git -C "$src" remote add origin https://github.com/NVIDIA/Isaac-GR00T.git
    git -C "$src" lfs install --local
  fi
  [[ "$(git -C "$src" remote get-url origin)" == https://github.com/NVIDIA/Isaac-GR00T.git ]] || die "Checkout local não aponta para o repositório NVIDIA oficial."
  GIT_LFS_SKIP_SMUDGE=1 git -C "$src" fetch --depth 1 origin "$ref"
  GIT_LFS_SKIP_SMUDGE=1 git -C "$src" checkout --detach FETCH_HEAD
fi
[[ -f "$src/docker/Dockerfile" && -f "$src/gr00t/eval/run_gr00t_server.py" ]] || die "Revisão upstream sem Dockerfile/API esperada; informe o SHA compatível em .env."
sha=$(git -C "$src" rev-parse HEAD)
if [[ ! -f ".local/groot-submodules-$sha" ]]; then
  GIT_LFS_SKIP_SMUDGE=1 git -C "$src" submodule update --init --recursive
  touch ".local/groot-submodules-$sha"
fi
set_env GROOT_REF "$sha"
export GROOT_REF="$sha"
set_env SIM_IMAGE "estufa-pel220/maniskill:${sha:0:12}"
export SIM_IMAGE="estufa-pel220/maniskill:${sha:0:12}"
printf '%s\n' "$sha" > .local/groot-source-commit.txt

if [[ "$policy" == managed ]]; then
  log "Preparando cache e autenticação Hugging Face"
  mkdir -p .local/hf-auth .local/groot-state .local/hf-cache
  cache=$(get_env HF_CACHE_DIR); cache=${cache:-./.local/hf-cache}
  old_cache=${HF_HOME:-${XDG_CACHE_HOME:-$HOME/.cache}/huggingface}
  if [[ "$cache" == ./.local/hf-cache && -d "$old_cache/hub" && ! -d "$cache/hub" ]]; then cache=$old_cache; fi
  mkdir -p "$cache"; set_env HF_CACHE_DIR "$(realpath "$cache")"
  auth=.local/hf-auth/token
  # Never pass the HF credential to the build, print it, or store it in Git.
  if [[ -n "${HF_TOKEN:-}" ]]; then printf '%s' "$HF_TOKEN" > "$auth"
  elif [[ ! -s "$auth" && -s "${HF_TOKEN_PATH:-$old_cache/token}" ]]; then cp "${HF_TOKEN_PATH:-$old_cache/token}" "$auth"; fi
  if [[ ! -s "$auth" ]]; then
    echo "A NVIDIA pode exigir acesso aprovado a https://huggingface.co/nvidia/Cosmos-Reason2-2B"
    echo "Crie um token Hugging Face de leitura e cole-o abaixo. Ele fica apenas neste computador."
    [[ -t 0 ]] || die "Forneça HF_TOKEN no ambiente ou faça login local primeiro."
    read -rs -p "Token HF (não aparece na tela): " token; echo
    [[ -n "$token" ]] || die "Token vazio."
    printf '%s' "$token" > "$auth"; unset token
  fi
  chmod 600 "$auth"
  # First download / changed token: verify the gated model before building.
  if [[ ! -f .local/groot-state/model.json ]]; then python3 scripts/hf-preflight.py "$auth"; fi
  # A managed server needs a project token even when migrating an old .env.
  [[ -n "$(get_env GROOT_API_TOKEN)" ]] || set_env GROOT_API_TOKEN "$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')"
  # Server image is built using NVIDIA's own Dockerfile. No weights or secrets in build context.
  image="estufa-pel220/gr00t:$sha"
  if ! docker image inspect "$image" >/dev/null 2>&1; then
    log "Construindo ambiente GR00T com o Dockerfile oficial (primeira vez pode demorar)"
    docker compose --profile groot build groot
  fi
  wait_s=$(get_env GROOT_SERVER_WAIT_S); wait_s=${wait_s:-7200}
  [[ "$wait_s" =~ ^[0-9]+$ ]] || die "GROOT_SERVER_WAIT_S inválido."
  log "Iniciando GR00T e baixando pesos faltantes"
  if ! docker compose --profile groot up -d --no-build --wait --wait-timeout "$wait_s" groot; then
    docker compose --profile groot logs --tail=60 groot >&2
    die "GR00T não ficou pronto. Confira acesso HF, espaço, VRAM e logs."
  fi
elif [[ "$policy" == external ]]; then
  log "Usando GR00T externo já configurado em config.yaml e .env"
  docker compose --profile groot stop groot
else
  log "GR00T desabilitado nesta sessão (sem coleta por VLA)"
  docker compose --profile groot stop groot
fi

tag=$(get_env SIM_IMAGE)
if ! docker image inspect "$tag" >/dev/null 2>&1; then
  log "Construindo ManiSkill / SimplerEnv e cliente GR00T"
  bash tasks.sh build-sim
fi

if [[ "$mode" == groot ]]; then
  python3 scripts/runtime-manifest.py
  log "GR00T e imagem do simulador preparados; nenhuma estufa em execução."
  echo "Agora use bash tasks.sh research NOME ... (ver docs/experimentos.md)."
  exit 0
fi

# Prefer a previously installed or configured Godot compatible with the project.
resolve_ui() {
  local b="${GODOT_BIN:-$(get_env GODOT_BIN)}"
  b=${b%$'\r'}; if [[ "$b" == \"*\" ]]; then b=${b:1:${#b}-2}; fi
  if [[ "$b" == '~/'* ]]; then b="$HOME/${b:2}"; fi
  if [[ -z "$b" ]]; then b=$(command -v godot4 || command -v godot || true); fi
  if [[ -n "$b" && "$b" != */* ]]; then b=$(command -v "$b" || true); fi
  if [[ -n "$b" && -x "$b" ]] && "$b" --version 2>/dev/null | grep -Eq '^4\.([789]|[1-9][0-9])\.'; then printf '%s\n' "$b"; return; fi
  local path=.local/godot/Godot_v4.7-stable_linux.x86_64
  if [[ ! -x "$path" ]]; then
    mkdir -p .local/godot
    log "Baixando Godot 4.7 estável" >&2
    curl -fL --retry 3 'https://github.com/godotengine/godot-builds/releases/download/4.7-stable/Godot_v4.7-stable_linux.x86_64.zip' -o .local/godot/godot.zip
    unzip -o -j .local/godot/godot.zip 'Godot_v4.7-stable_linux.x86_64' -d .local/godot >&2
    chmod +x "$path"
    sha256sum .local/godot/godot.zip > .local/godot/download.sha256
    rm -f .local/godot/godot.zip
  fi
  "$path" --version >/dev/null
  printf '%s\n' "$ROOT/$path"
}
if [[ "$gui" == 1 ]]; then
  [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]] || die "Sem sessão gráfica. Use --headless ou --infra."
  GODOT_BIN=$(resolve_ui); export GODOT_BIN; set_env GODOT_BIN "$GODOT_BIN"
fi

# Launch the application. All services in containers except local desktop Godot.
log "Iniciando a estufa: $world"
export SIM_WORLD="$world"
bash tasks.sh up "$world"
log "Aguardando simulador e gateway"
docker compose --profile integrated up -d --no-build --wait --wait-timeout 900 simulation rules context gateway
if [[ "$policy" != none ]]; then
  log "Validando contrato real do cliente GR00T"
  docker compose --profile integrated exec -T simulation python /app/check-policy.py
fi
bash tasks.sh check-scene
python3 scripts/runtime-manifest.py
log "Estufa pronta. Backend permanece ativo após fechar o Godot."
if [[ "$gui" == 1 ]]; then
  flock -u 8; exec 8>&-
  exec bash tasks.sh godot
fi
echo "Para abrir a interface depois: bash iniciar.sh (ou bash tasks.sh godot se o Godot já estiver configurado)."
