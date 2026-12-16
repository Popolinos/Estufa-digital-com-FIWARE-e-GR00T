#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
compose=(docker compose --project-directory .)
app_profiles=(--profile reference --profile greenhouse --profile greenhouse-friendly --profile tools --profile integrated)
all=("${app_profiles[@]}" --profile groot)
need_env() {
  [[ -f .env ]] && grep -Eq '^OPERATOR_TOKEN=.+' .env && ! grep -q '__GENERATE__' .env || { echo 'Run ./tasks.sh setup first' >&2; exit 1; }
}
world() {
  case "$1" in reference|greenhouse|greenhouse-friendly|greenhouse-fruit) ;; *) echo 'Invalid world' >&2; exit 2;; esac
}
provision_ok() {
  "${compose[@]}" wait preparador
  local container status
  container=$("${compose[@]}" ps -a -q preparador)
  [[ -n "$container" ]] || { echo 'Provisioner container missing' >&2; return 1; }
  status=$(docker inspect --format '{{.State.Status}} {{.State.ExitCode}}' "$container")
  [[ "$status" == 'exited 0' ]] || { echo "Provisioning failed: $status" >&2; return 1; }
}
resolve_godot() {
  local candidate=${GODOT_BIN:-}
  if [[ -z "$candidate" && -f .env ]]; then
    candidate=$(sed -n 's/^GODOT_BIN=//p' .env | tail -1)
  fi
  candidate=${candidate%$'\r'}
  # Accept paths copied from file managers, including paths with spaces.
  if [[ "$candidate" == \"*\" || "$candidate" == \'*\' ]]; then
    candidate=${candidate:1:${#candidate}-2}
  fi
  if [[ "$candidate" == '~/'* ]]; then candidate="$HOME/${candidate:2}"; fi
  if [[ -z "$candidate" ]]; then
    candidate=$(command -v godot4 || command -v godot || true)
  elif [[ "$candidate" != */* ]]; then
    candidate=$(command -v "$candidate" || true)
  fi
  if [[ -z "$candidate" || ! -x "$candidate" || -d "$candidate" ]]; then
    echo 'Godot executable not found. Set GODOT_BIN in .env to the absolute path of the Godot 4 executable (not its directory).' >&2
    echo "Current value: ${candidate:-<empty>}" >&2
    return 1
  fi
  printf '%s\n' "$candidate"
}
case "${1:-help}" in
  setup)
    if [[ ! -e .env ]]; then
      umask 077
      tmp=$(mktemp .env.XXXXXX)
      trap 'rm -f "$tmp"' EXIT
      while IFS= read -r line || [[ -n "$line" ]]; do
        if [[ "$line" == *=__GENERATE__ ]]; then
          secret=$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')
          printf '%s=%s\n' "${line%%=*}" "$secret"
        else printf '%s\n' "$line"; fi
      done < .env.example > "$tmp"
      mv "$tmp" .env
    fi
    # Upgrade an existing stage 3 .env without rotating database/MQTT credentials.
    if ! grep -Eq '^OPERATOR_TOKEN=.+$' .env; then
      umask 077
      printf '\nOPERATOR_TOKEN=%s\n' "$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')" >> .env
    fi
    chmod 600 .env
    need_env
    mkdir -p results
    docker compose version
    net=$(sed -n 's/^GROOT_NETWORK=//p' .env | tail -1); net=${net:-estufa-pel220-vla}
    [[ "$net" =~ ^[a-zA-Z0-9_.-]+$ ]] || { echo 'GROOT_NETWORK inválida' >&2; exit 2; }
    if ! docker network inspect "$net" >/dev/null 2>&1; then docker network create --driver bridge --label org.pel220.project=estufa-digital "$net" >/dev/null; fi
    echo 'Setup complete. Use bash iniciar.sh for the managed model and complete startup.'
    ;;
  infra)
    need_env
    "${compose[@]}" up -d --build mosquitto orion iot-agent cygnus historico preparador
    provision_ok
    "${compose[@]}" ps -a
    echo 'FIWARE infrastructure started.'
    ;;
  up)
    need_env
    w=${2:-}; if [[ -n "$w" ]]; then world "$w"; export SIM_WORLD="$w"; fi
    "${compose[@]}" "${all[@]}" stop reference greenhouse greenhouse-friendly
    rm -f results/.active-world
    bash tasks.sh infra
    tag=$(sed -n 's/^SIM_IMAGE=//p' .env | tail -1); tag=${tag:-estufa-digital/maniskill:stage2}
    if ! docker image inspect "$tag" >/dev/null 2>&1; then bash tasks.sh build-sim; fi
    "${compose[@]}" --profile integrated build simulation rules gateway
    "${compose[@]}" --profile integrated up -d --no-build simulation rules gateway context
    printf '%s\n' "${w:-default}" > results/.integrated-world
    "${compose[@]}" --profile integrated ps -a
    ;;
  cmd)
    need_env; shift
    "${compose[@]}" --profile tools run --build --rm --no-deps tests python -m unified.cli "$@"
    ;;
  fault)
    need_env
    [[ $# -ge 4 ]] || { echo 'Usage: fault DEVICE KIND on|off [PROBABILITY] [DURATION_S]' >&2; exit 2; }
    [[ "$4" == on || "$4" == off ]] || exit 2
    enabled=false; [[ "$4" == on ]] && enabled=true
    # The CLI validates the complete JSON schema before publishing.
    [[ "$2" =~ ^[a-z]+[0-9]+$ && "$3" =~ ^[a-z_]+$ ]] || exit 2
    args="{\"device_id\":\"$2\",\"kind\":\"$3\",\"enabled\":$enabled"
    if [[ $# -ge 5 ]]; then [[ "$5" =~ ^[0-9]+([.][0-9]+)?$ ]] || exit 2; args="$args,\"probability\":$5"; fi
    if [[ $# -ge 6 ]]; then [[ "$6" =~ ^[0-9]+([.][0-9]+)?$ ]] || exit 2; args="$args,\"duration_s\":$6"; fi
    bash tasks.sh cmd fault "$args}"
    ;;
  inspect)
    need_env
    [[ $# == 4 && "$2" =~ ^[a-fA-F0-9-]+$ && "$3" =~ ^[1-6]$ && "$4" =~ ^[1-4]$ ]] || { echo 'Usage: inspect ALERT_UUID TABLE ROW' >&2; exit 2; }
    bash tasks.sh cmd inspect "{\"alert_id\":\"$2\",\"target\":{\"table\":$3,\"row\":$4}}"
    ;;
  build-sim)
    need_env
    "${compose[@]}" --profile reference build reference
    ;;
  reuse-sim)
    need_env
    # The original image must be the verified Stack 2 image, not an arbitrary version.
    tag=$(sed -n 's/^SIM_IMAGE=//p' .env | tail -1); tag=${tag:-estufa-digital/maniskill:stage2}
    docker image tag "${2:-estufa-maniskill:v1.4}" "$tag"
    echo 'Image tagged. The launcher and configuration are bind-mounted.'
    ;;
  baseline)
    need_env
    w=${2:-greenhouse}; world "$w"
    [[ "$w" != greenhouse-fruit ]] || { echo "Use tasks.sh up greenhouse-fruit (integrated Godot world)"; exit 2; }
    "${compose[@]}" "${all[@]}" stop simulation rules context gateway reference greenhouse greenhouse-friendly
    rm -f results/.integrated-world
    "${compose[@]}" --profile "$w" up -d --no-build "$w"
    printf "%s\n" "$w" > results/.active-world
    echo "Baseline world: $w (original UI; independent of MQTT)"
    ;;
  doctor)
    need_env
    nvidia-smi
    nvidia-ctk --version
    docker info --format 'Docker server {{.ServerVersion}}'
    "${compose[@]}" --profile tools run --build --rm --no-deps gpu-doctor
    "${compose[@]}" "${all[@]}" config --quiet
    ;;
  check-groot)
    need_env
    "${compose[@]}" --profile tools run --build --rm --no-deps tests python infrastructure/doctor/check_groot.py
    ;;
  fruit-config)
    need_env
    if ! docker image inspect estufa-digital/services:stage3 >/dev/null 2>&1; then
      "${compose[@]}" --profile integrated build rules
    fi
    docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/project" -w /project --entrypoint python estufa-digital/services:stage3 unified/update_fruit_config.py
    ;;
  calibrate)
    need_env; shift
    # CPU service image already includes Python/PyYAML; no host Python or GPU needed.
    if ! docker image inspect estufa-digital/services:stage3 >/dev/null 2>&1; then
      "${compose[@]}" --profile integrated build rules
    fi
    docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/project" -w /project --entrypoint python estufa-digital/services:stage3 unified/update_calibration.py "$@"
    ;;
  check-cameras)
    need_env
    "${compose[@]}" --profile integrated exec -T simulation python -m unified.check_cameras
    ;;
  check-stack|bench)
    need_env
    mode=bench; [[ "$1" != check-stack ]] || mode=check
    shift
    [[ $# -le 1 ]] || { echo 'Usage: check-stack|bench [SECONDS]' >&2; exit 2; }
    "${compose[@]}" --profile tools run -T --build --rm --no-deps tests python infrastructure/doctor/observe.py "$mode" "$@"
    ;;
  check-rules|check-scene)
    need_env
    mode=${1#check-}
    "${compose[@]}" --profile integrated exec -T gateway python -m gateway.diagnose "$mode"
    ;;
  check-iot)
    need_env
    "${compose[@]}" --profile tools run --build --rm --no-deps tests python infrastructure/doctor/check_iot.py
    ;;
  smoke)
    need_env
    w=${2:-greenhouse}; world "$w"
    [[ "$w" != greenhouse-fruit ]] || { echo "Use tasks.sh up greenhouse-fruit (integrated Godot world)"; exit 2; }
    # Avoid a second SAPIEN instance while the baseline server is running.
    "${compose[@]}" "${all[@]}" stop simulation reference greenhouse greenhouse-friendly
    "${compose[@]}" --profile "$w" run --rm --no-deps "$w" sh -c 'python -c "import stage2_config" && python -m scripts.smoke --world "$1"' sh "$w"
    ;;
  provision) need_env; "${compose[@]}" run --rm --no-deps preparador ;;
  research)
    shift
    exec python3 -m experiments.campaign "$@"
    ;;
  research-report)
    shift
    exec python3 -m experiments.live "$@"
    ;;
  research-analyze)
    [[ $# == 2 && "$2" =~ ^[A-Za-z0-9_-]{1,50}$ ]] || { echo 'Usage: research-analyze CAMPAIGN'; exit 2; }
    docker run --rm --network none --user "$(id -u):$(id -g)" -e MPLCONFIGDIR=/tmp/mpl -e PYTHONDONTWRITEBYTECODE=1 -v "$PWD:/project:ro" -v "$PWD/results/experiments:/science" -w /project estufa-digital/science-tools:1 python -m experiments.analyze "$2"
    ;;
  research-test)
    python3 -m unittest discover -s experiments -p 'test_*.py' -v
    ;;
  test) need_env; "${compose[@]}" --profile tools run --build --rm --no-deps tests ;;
  ps) need_env; "${compose[@]}" "${all[@]}" ps -a ;;
  logs) need_env; shift; "${compose[@]}" "${all[@]}" logs -f --tail=100 "$@" ;;
  stop) need_env; "${compose[@]}" "${app_profiles[@]}" stop ;;
  resume)
    need_env
    "${compose[@]}" up -d --no-build mosquitto orion iot-agent cygnus historico preparador
    provision_ok
    if [[ -f results/.integrated-world ]]; then
      w=$(cat results/.integrated-world); [[ "$w" == default ]] || export SIM_WORLD="$w"
      "${compose[@]}" --profile integrated up -d --no-build simulation rules gateway context
    elif [[ -f results/.active-world ]]; then
      w=$(cat results/.active-world); world "$w"
      "${compose[@]}" --profile "$w" up -d --no-build "$w"
    fi
    ;;
  reload)
    need_env; shift
    [[ $# -gt 0 && -f results/.integrated-world ]] || { echo 'Usage: reload SERVICE (integrated world required)' >&2; exit 2; }
    w=$(cat results/.integrated-world); [[ "$w" == default ]] || { world "$w"; export SIM_WORLD="$w"; }
    for service in "$@"; do
      case "$service" in simulation|rules|context|gateway) ;; *) echo 'Reload only simulation, rules, context or gateway' >&2; exit 2;; esac
    done
    # Recreate mounts even when the editor atomically replaces config.yaml.
    "${compose[@]}" --profile integrated up -d --no-deps --no-build --force-recreate "$@"
    ;;
  restart)
    need_env
    if [[ $# -lt 2 ]]; then echo 'Specify a service (e.g. simulation)' >&2; exit 2; fi
    shift
    for service in "$@"; do
      case "$service" in reference|greenhouse|greenhouse-friendly)
        [[ -f results/.active-world && "$(cat results/.active-world)" == "$service" ]] || { echo 'Use baseline WORLD to select a world'; exit 2; } ;;
      esac
    done
    "${compose[@]}" "${all[@]}" restart "$@"
    ;;
  down) need_env; "${compose[@]}" "${all[@]}" down --remove-orphans; rm -f results/.active-world results/.integrated-world ;;
  delete)
    need_env
    [[ "${2:-}" == '--yes' ]] || { echo 'Deletes project containers and persistent data. Use delete --yes to confirm.'; exit 2; }
    "${compose[@]}" "${all[@]}" down --remove-orphans --volumes --rmi local
    rm -f results/.active-world results/.integrated-world
    echo 'Project data deleted. External GR00T, host Godot and tagged upstream images are not removed.'
    ;;
  godot)
    need_env; shift
    bin=$(resolve_godot)
    "$bin" --version
    export ESTUFA_UI_TOKEN=$(sed -n 's/^OPERATOR_TOKEN=//p' .env | tail -1)
    export ESTUFA_GATEWAY_PORT=$(sed -n 's/^GATEWAY_PORT=//p' .env | tail -1)
    exec "$bin" --path "$PWD/godot" "$@"
    ;;
  ui-check)
    bin=$(resolve_godot)
    "$bin" --version
    timeout 120 "$bin" --headless --path "$PWD/godot" --editor --import --quit
    timeout 60 "$bin" --headless --path "$PWD/godot" --script res://scripts/smoke.gd
    ;;
  help|*)
    cat <<'EOF'
setup | infra | up [world] | fruit-config | doctor | check-groot | calibrate [--main M --friendly M --pitch DEG] | check-cameras | check-iot | check-rules | check-scene | check-stack [seconds] | bench [seconds] | test | provision
build-sim | reuse-sim [image] | baseline [world] | smoke [world]
ps | logs [service] | stop | resume | restart SERVICE | reload SERVICE | down | delete --yes
cmd OP [JSON] | fault DEVICE KIND on|off [PROBABILITY] [DURATION_S] | inspect ALERT_UUID TABLE ROW
godot | ui-check
research NAME [--full|--short] [--only E01,E02,...] [--pilot] [--execute] [--fail-fast] | research-report NAME | research-analyze NAME | research-test
EOF
    ;;
esac
