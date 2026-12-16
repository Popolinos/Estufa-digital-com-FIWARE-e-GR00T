#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
case "${1:-}" in
  --local)
    cd artigo
    export MPLBACKEND=Agg PYTHONDONTWRITEBYTECODE=1
    python3 diagramas.py
    python3 graficos.py
    python3 tabelas.py
    ;;
  --help|-h)
    echo "Uso: bash reproduzir.sh [--local]. Sem opção usa Docker; --local usa Python com artigo/requirements.txt instalado."
    ;;
  "")
    command -v docker >/dev/null || { echo "Instale Docker ou use --local (ver artigo/requirements.txt)." >&2; exit 1; }
    docker build -t estufa-pel220/artigo:1 -f artigo/Dockerfile artigo
    docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD/artigo:/artigo" estufa-pel220/artigo:1 sh -c 'python diagramas.py && python graficos.py && python tabelas.py'
    ;;
  *) echo "Opção inválida: $1" >&2; exit 2;;
esac
