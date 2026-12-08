#!/bin/zsh
# run_brutha.sh ingest|prewarm|cap — round 6c: Brutha's best round-5 arm (brutha-docs: the 321 vault notes through
# MCP import_docs; asked with memory_search, reply trimmed to the ranked hits = round 5 "brutha-docs+tool+hits").
# Every brutha-mcp process: sandbox-exec (scripts/sandbox.sb), HOME=$R6C/fakehome/brutha-docs, never `install`.
set -e
source $R6C/env.sh
cd $REPO
ARM=brutha-docs; export BRUTHA_ARM=$ARM HF_ENDPOINT=http://127.0.0.1:8896
[ -d $R6C/fakehome/$ARM/.brutha/models/embed-v1 ] || $R6C/scripts/seed_brutha_model.sh $ARM
mkdir -p $R6C/fakehome/$ARM/.brutha/index   # as in round 5: without it every start re-embeds the whole store
PY=$R6C/venv/bin/python
SRV=$R6C/sbin/brutha-mcp
case $1 in
  ingest)
    date +%s > $R6C/results/${ARM}_t0
    $PY - <<PYEOF
import json, time
from bakeoff.adapters.agentsview import MCP
m = MCP(["$SRV"])
t = time.time()
text, raw = m.call("import_docs", {"dir": "$R4/data/vault"})
rep = {"system": "$ARM", "wall_secs": round(time.time() - t, 1), "is_error": bool(raw.get("isError")), "answer": text[:4000]}
json.dump(rep, open("$R6C/results/${ARM}_ingest.json", "w"), indent=1)
print(json.dumps(rep, indent=1))
m.close()
PYEOF
    date +%s > $R6C/results/${ARM}_t1 ;;
  prewarm)
    $PY $R6C/scripts/brutha_prewarm.py $SRV $R6C/fakehome/$ARM/.brutha/logs ;;
  tools)
    $PY -c "
from bakeoff.adapters.agentsview import MCP; import json
m = MCP(['$SRV']); print(json.dumps([t for t in m.rpc('tools/list', {})['tools'] if t['name'] in ('memory_search','import_docs')], indent=1)); m.close()" ;;
  cap)  # $2 = native|pad, $3 = limit
    $PY $R6C/scripts/r6cap.py bakeoff.adapters.mcp_store ask brutha-docs+tool+hits@$2 --mcp $SRV --tool memory_search --arg query \
      --extra "{\"limit\": $3, \"snippet\": false}" --results-only results --warmup ;;
esac
