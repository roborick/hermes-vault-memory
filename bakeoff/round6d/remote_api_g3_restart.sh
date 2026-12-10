#!/bin/bash
# Runs ON bk3 (piped via ssh bash -s). Restart the g3 hindsight-api 1.3.1 from the ORIGINAL uvx env (Dse1frt9bwiqlGev,
# created 2026-12-09 11:23Z at setup) with home-g3/api.env (which now includes
# HINDSIGHT_API_CONSOLIDATION_MAX_COMPLETION_TOKENS=8192). Postgres (pg0) is left running.
set -e
B=/opt/bk; H=$B/home-g3; ENVDIR=$B/uvcache/archive-v0/Dse1frt9bwiqlGev
PIDS=$(ps -eo pid=,args= | awk '$0 ~ /hindsight-api/ && $0 ~ /--port 9301/ && $0 !~ /awk/ {print $1}')
echo "stopping: $PIDS"
[ -n "$PIDS" ] && kill $PIDS
for i in $(seq 1 60); do
  L=$(ps -eo pid=,args= | awk '$0 ~ /hindsight-api/ && $0 ~ /--port 9301/ && $0 !~ /awk/ {print $1}')
  [ -z "$L" ] && break; sleep 2
done
[ -n "$L" ] && { echo "still alive: $L"; exit 1; }
( set -a; . $H/api.env; set +a; cd $H; HOME=$H UV_CACHE_DIR=$B/uvcache nohup $ENVDIR/bin/hindsight-api --host 127.0.0.1 --port 9301 \
    > $B/logs/api_g3.log 2>&1 & echo $! > $B/api_g3.pid )
for i in $(seq 1 100); do curl -sf 127.0.0.1:9301/health >/dev/null && break; sleep 3; done
curl -s 127.0.0.1:9301/health; echo
P=$(cat $B/api_g3.pid); echo "pid $P exe-env: $(tr '\0' ' ' < /proc/$P/cmdline | cut -c1-120)"
tr '\0' '\n' < /proc/$P/environ | grep -E "CONSOLIDATION_MAX|LLM_MODEL|LLM_TIMEOUT"
ss -ltnp | grep 9301
