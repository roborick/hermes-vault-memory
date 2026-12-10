#!/bin/zsh
# ask_arm.sh <g3|g4> : full-consolidation rerun of round 6d's question phase for one arm, in round 6d's order.
#  1. drain: poll until no live op and pending_consolidation == 0 (hs_status poll), -> _t2
#  2. failed consolidations: recover once (POST consolidation/recover + consolidate), drain again; record before/after
#  3. bank stats at ask -> _status_at_ask.json
#  4. ask (auto, +tool, reflect) with defaults; ask with recall_types=observation,world,experience (auto, +tool)
#  5. reflect answers that overflowed 32k slots: restart this arm's llama.cpp at the round-6d retry context
#     (g4: 8 x 64k; g3: 1 x 128k), retry_native.sh, restore 8 x 32k; build nativefinal
#  6. llama metrics + final status
set -e
source ${R7:?}/env.sh
T=$1; SYS=hindsight-aws-$T; RES=$R7/results; SSH=(ssh -F $R7/aws/ssh_config bk${T#g})
case $T in g3) PORT=19301; LP=18094 ;; g4) PORT=19302; LP=18095 ;; esac
log() { echo "$(date -u +%FT%TZ) $*" }
stats() { curl -s -m 30 127.0.0.1:$PORT/v1/default/banks/hermes/stats }

if [[ ! -e $RES/${SYS}_t2 ]]; then
  log drain; zsh $R7/scripts/run_hsl_aws.sh $T drain > /dev/null
  stats > $RES/${SYS}_status_drained.json
  F=$(python3 -I -c "import json;print(json.load(open('$RES/${SYS}_status_drained.json'))['failed_consolidation'])")
  log "drained; failed_consolidation=$F"
  if [[ $F -gt 0 && ! -e $RES/${SYS}_recover.json ]]; then
    curl -s -m 60 -X POST 127.0.0.1:$PORT/v1/default/banks/hermes/consolidation/recover > $RES/${SYS}_recover.json
    curl -s -m 60 -X POST -H 'content-type: application/json' -d '{}' 127.0.0.1:$PORT/v1/default/banks/hermes/consolidate > $RES/${SYS}_recover_consolidate.json
    log "recover: $(cat $RES/${SYS}_recover.json) consolidate: $(cat $RES/${SYS}_recover_consolidate.json)"
    sleep 60
    $R3/venvs/hindsight/bin/python -I $R3/scripts/hs_status.py poll hermes $PORT 60 $RES/${SYS}_drain_recover.jsonl > /dev/null
    stats > $RES/${SYS}_status_after_recover.json
    log "after recover: failed_consolidation=$(python3 -I -c "import json;print(json.load(open('$RES/${SYS}_status_after_recover.json'))['failed_consolidation'])")"
  fi
  date +%s > $RES/${SYS}_t2
fi
if [[ ! -e $RES/${SYS}_ask_llama_restored ]]; then
  # drain may have been tuned (results/tuning_log.jsonl); asks run at round 6d's 8 x 32k
  $SSH "bash /opt/bk/run.sh $T metrics" > $RES/${SYS}_llama_metrics_drain_end.txt || true
  $SSH "bash /opt/bk/run.sh $T stop-llama; sleep 8; NP=8 CTX=32768 bash /opt/bk/run.sh $T llama; ps -o args -C llama-server" > $RES/${SYS}_ask_llama_restored
  log "llama for asks: $(tail -1 $RES/${SYS}_ask_llama_restored | cut -c1-200)"
fi
stats > $RES/${SYS}_status_at_ask.json
log "status at ask: $(python3 -I -c "import json;d=json.load(open('$RES/${SYS}_status_at_ask.json'));print({k:d[k] for k in ('total_nodes','total_observations','pending_consolidation','failed_consolidation')})")"

if [[ ! -s $RES/${SYS}-native_answers.jsonl || $(wc -l < $RES/${SYS}-native_answers.jsonl) -lt 42 ]]; then
  log "ask defaults (auto, +tool, reflect)"; zsh $R7/scripts/run_hsl_aws.sh $T ask
fi
if [[ ! -s $RES/${SYS}-alltypes+tool_answers.jsonl || $(wc -l < $RES/${SYS}-alltypes+tool_answers.jsonl) -lt 42 ]]; then
  log "ask all types (auto, +tool)"
  ( export HOME=$R7/fakehome/hsl-aws-$T; cd $REPO
    $R3/venvs/hindsight/bin/python -m bakeoff.replay ask --system $SYS-alltypes --provider hindsight --home $R7/homes/hsl-aws-$T-alltypes --tool 'hindsight_recall:query' )
fi

if [[ $T == g4 ]]; then  # l4 (LongMemEval) shares this llama.cpp server: never restart it mid-LME-ask
  until grep -q '^EXIT=' $R7/logs/lme_ask_l4.log 2>/dev/null; do sleep 60; done
fi
N=$(grep -c "exceeds the available context" $RES/${SYS}-native_answers.jsonl || true)
log "reflect overflow at 32k: $N"
case $T in g4) NP=8; CTX=65536; K=64k ;; g3) NP=1; CTX=131072; K=128k ;; esac
if [[ $N -gt 0 ]]; then
  $SSH "curl -s 127.0.0.1:$LP/metrics" > $RES/${SYS}_llama_metrics_before_retry.txt || true
  $SSH "bash /opt/bk/run.sh $T stop-llama; sleep 8; NP=$NP CTX=$CTX bash /opt/bk/run.sh $T llama"
  zsh $R7/scripts/retry_native.sh $T
  [[ $T == g4 ]] && python3 -I $R7/scripts/lme_retry64k.py
  $SSH "curl -s 127.0.0.1:$LP/metrics" > $RES/${SYS}_llama_metrics.txt || true
  $SSH "bash /opt/bk/run.sh $T stop-llama; sleep 8; NP=8 CTX=32768 bash /opt/bk/run.sh $T llama"
else
  : > $RES/${SYS}-retry-qids.txt
  $SSH "curl -s 127.0.0.1:$LP/metrics" > $RES/${SYS}_llama_metrics.txt || true
fi
python3 -I $R7/scripts/nativefinal.py $R7 $T $K
stats > $RES/${SYS}_final_status.json
date +%s > $RES/${SYS}_t3
log "done $T"
