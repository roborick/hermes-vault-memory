#!/bin/sh
# Start/stop a local Hindsight API (embedded pg0 + local embeddings/reranker) for the bake-off.
# Needs: pip install hindsight-api (in the venv given by HINDSIGHT_VENV). HOME is overridden so pg0 data and
# the model cache stay under $BAKEOFF_DIR/data/hindsight.
#   BAKEOFF_DIR=... HINDSIGHT_VENV=.venv-hindsight BAKEOFF_LLM_BASE_URL=... sh bakeoff/stacks/hindsight_daemon.sh start|stop
set -e
: "${BAKEOFF_DIR:=bakeoff-run}"
: "${HINDSIGHT_VENV:=.venv-hindsight}"
DATA=$BAKEOFF_DIR/data/hindsight
PIDF=$DATA/api.pid
BASE=$(printf '%s' "${BAKEOFF_LLM_BASE_URL:-http://127.0.0.1:8898/{tag}/v1}" | sed 's/{tag}/hindsight/')
case "$1" in
start)
  mkdir -p "$DATA/home"
  export HOME="$DATA/home"
  export HF_HOME="$DATA/home/.cache/huggingface"
  export HINDSIGHT_API_DATABASE_URL=pg0
  export HINDSIGHT_API_LLM_PROVIDER=openai
  export HINDSIGHT_API_LLM_BASE_URL="$BASE"
  export HINDSIGHT_API_LLM_API_KEY="${BAKEOFF_LLM_API_KEY:-local}"
  export HINDSIGHT_API_LLM_MODEL="${BAKEOFF_MODEL:-claude-haiku-4-5}"
  export HINDSIGHT_API_LLM_MAX_CONCURRENT=4
  export HINDSIGHT_API_LLM_TIMEOUT=600
  export HINDSIGHT_API_HOST=127.0.0.1
  export HINDSIGHT_API_PORT=8890
  export HINDSIGHT_API_WORKER_HTTP_PORT=8891
  nohup "$HINDSIGHT_VENV/bin/hindsight-api" >> "$DATA/api.log" 2>&1 &
  echo $! > "$PIDF"; echo "started pid $(cat "$PIDF")";;
stop)
  # graceful shutdown can take >30 s while an in-flight consolidation batch finishes; the API stops pg0 itself
  [ -f "$PIDF" ] && kill "$(cat "$PIDF")" || true
  i=0; while [ $i -lt 60 ] && kill -0 "$(cat "$PIDF")" 2>/dev/null; do sleep 2; i=$((i+1)); done
  PG0=$(ls "$HINDSIGHT_VENV"/lib/python3*/site-packages/pg0/bin/pg0 2>/dev/null | head -1)
  [ -n "$PG0" ] && HOME="$DATA/home" "$PG0" stop --name hindsight 2>&1 || true
  echo "stopped";;
*) echo "usage: $0 start|stop"; exit 2;;
esac
