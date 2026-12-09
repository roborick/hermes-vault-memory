#!/bin/zsh
# run_hsl_aws.sh <g3|g4> ingest|drain|status|ask
# Round 6d: Hindsight with local open-weight models on the repo owner's own AWS account (us-east-1).
# hindsight-api 1.3.1 + llama.cpp b13069 (CUDA) + the round-4 GGUFs run on the instance; this Mac runs the same
# Hermes plugin (round-3 pin) in local_external mode against an SSH tunnel (19301 -> g3, 19302 -> g4).
# Replay, gate, drain and ask are the round-3/4 commands unchanged. Reader/judge: Haiku via the r7 proxy on this Mac.
set -e
source ${R7:?}/env.sh
T=$1; SYS=hindsight-aws-$T; H=$R7/homes/hsl-aws-$T
case $T in g3) PORT=19301 ;; g4) PORT=19302 ;; *) echo "tag?"; exit 2 ;; esac
PY=$R3/venvs/hindsight/bin/python
export HOME=$R7/fakehome/hsl-aws-$T; mkdir -p $HOME
cd $REPO
A=(--system $SYS --provider hindsight --home $H)
GATE="$PY -I $R3/scripts/hs_status.py gate hermes $PORT"
case $2 in
ingest) [[ -e $R7/results/${SYS}_t0 ]] || date +%s > $R7/results/${SYS}_t0
        $PY -m bakeoff.replay ingest $A --gate "$GATE" --gate-max 3600 ${3:+--limit $3}
        date +%s > $R7/results/${SYS}_t1 ;;
status) $PY -I $R3/scripts/hs_status.py show hermes $PORT ;;
drain)  $PY -I $R3/scripts/hs_status.py poll hermes $PORT 60 $R7/results/${SYS}_drain.jsonl; date +%s > $R7/results/${SYS}_t2 ;;
ask)    $PY -m bakeoff.replay ask $A --tool 'hindsight_recall:query' --native 'hindsight_reflect:query'; date +%s > $R7/results/${SYS}_t3 ;;
esac
