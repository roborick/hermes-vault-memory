#!/bin/bash
# Runs ON the EC2 instance.  run.sh <arm> llama|api|stop-llama|stop-api|status
#   arm g3 -> Gemma 3 12B it Q4_K_M  (llama :18094, hindsight-api :9301)
#   arm g4 -> Gemma 4 E2B it Q4_K_M  (llama :18095, hindsight-api :9302)
# Same hindsight-api 1.3.1 and the same Hindsight env keys round 4 used for local llama.cpp, except
# LLM_MAX_CONCURRENT (round 4: 2 on a laptop; here 8, matched to 8 llama.cpp slots on the L40S).
# Everything binds to 127.0.0.1; the Mac reaches the API through an SSH tunnel only.
set -euo pipefail
B=/opt/bk; ARM=$1; CMD=$2
LS=$B/dl/llama/x/llama-b13069/llama-server
case $ARM in
  g3) GGUF=$B/dl/g3/gemma-3-12b-it-Q4_K_M.gguf; MODEL=gemma-3-12b-it; LP=18094; AP=9301 ;;
  g4) GGUF=$B/dl/g4/google_gemma-4-E2B-it-Q4_K_M.gguf; MODEL=gemma-4-e2b-it; LP=18095; AP=9302 ;;
  # l3: LongMemEval-S banks, own hindsight-api process, shares the g3 llama.cpp server
  l3) GGUF=$B/dl/g3/gemma-3-12b-it-Q4_K_M.gguf; MODEL=gemma-3-12b-it; LP=18094; AP=9303 ;;
  # l4: LongMemEval-S banks on Gemma 4 E2B, own hindsight-api process, shares the g4 llama.cpp server
  l4) GGUF=$B/dl/g4/google_gemma-4-E2B-it-Q4_K_M.gguf; MODEL=gemma-4-e2b-it; LP=18095; AP=9304 ;;
  *) echo "arm?"; exit 2 ;;
esac
NP=${NP:-8}; CTX=${CTX:-32768}
H=$B/home-$ARM; mkdir -p $H $B/logs
export UV_CACHE_DIR=$B/uvcache HF_HUB_DISABLE_TELEMETRY=1 DO_NOT_TRACK=1 PATH=$HOME/.local/bin:$PATH
case $CMD in
llama)
  LD_LIBRARY_PATH=$(dirname $LS):$B/dl/llama/x/cudart-llama-b13069-bin-ubuntu-cuda-12.8-x64 nohup $LS --host 127.0.0.1 --port $LP -m $GGUF --jinja -ngl 999 \
     -c $((NP*CTX)) -np $NP --alias $MODEL --metrics --cache-ram ${CACHE_RAM:-2048} > $B/logs/llama_$ARM.log 2>&1 &
  echo $! > $B/llama_$ARM.pid
  for i in $(seq 1 90); do curl -sf 127.0.0.1:$LP/health >/dev/null && break; sleep 2; done
  curl -s 127.0.0.1:$LP/health; echo ;;
api)
  cat > $H/api.env <<EOF
HINDSIGHT_API_LLM_PROVIDER=openai
HINDSIGHT_API_LLM_API_KEY=not-needed
HINDSIGHT_API_LLM_MODEL=$MODEL
HINDSIGHT_API_LLM_BASE_URL=http://127.0.0.1:$LP/v1
HINDSIGHT_API_LOG_LEVEL=info
HINDSIGHT_API_HOST=127.0.0.1
HINDSIGHT_API_PORT=$AP
HINDSIGHT_API_LLM_MAX_CONCURRENT=$NP
HINDSIGHT_API_LLM_OPENAI_COMPATIBLE_ENFORCE_SCHEMA=true
HINDSIGHT_API_RETAIN_LLM_OPENAI_COMPATIBLE_JSON_MODE=false
HINDSIGHT_API_RETAIN_MAX_COMPLETION_TOKENS=8192
HINDSIGHT_API_LLM_TIMEOUT=1800
EOF
  # full-consolidation rerun: optional consolidation output cap (documented Hindsight setting, default unbounded)
  [ -n "${CONS_MAX_TOKENS:-}" ] && echo "HINDSIGHT_API_CONSOLIDATION_MAX_COMPLETION_TOKENS=$CONS_MAX_TOKENS" >> $H/api.env
  ( set -a; . $H/api.env; set +a; cd $H; HOME=$H nohup uvx hindsight-api@1.3.1 --host 127.0.0.1 --port $AP \
      > $B/logs/api_$ARM.log 2>&1 & echo $! > $B/api_$ARM.pid )
  for i in $(seq 1 300); do curl -sf 127.0.0.1:$AP/health >/dev/null && break; sleep 3; done
  curl -s 127.0.0.1:$AP/health; echo ;;
stop-llama) kill $(cat $B/llama_$ARM.pid) || true ;;
stop-api) pkill -f "hindsight-api.* --host 127.0.0.1 --port $AP\$" || true; sleep 8; pkill -INT -f "postgres -D $H/.pg0" || true; sleep 5
          pgrep -af "port $AP\$|$H/.pg0" || echo "stopped $ARM" ;;
status) curl -s 127.0.0.1:$AP/v1/default/banks/${3:-hermes}/stats ;;
metrics) curl -s 127.0.0.1:$LP/metrics | grep -E "^llamacpp:(prompt_tokens_total|tokens_predicted_total|prompt_seconds_total|tokens_predicted_seconds_total|requests_processing|n_busy)" ;;
esac
