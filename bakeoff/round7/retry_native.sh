#!/bin/zsh
# retry_native.sh <g3|g4> : re-run hindsight_reflect (the plugin's native answer tool) for questions whose
# first native answer was a llama.cpp context-overflow error, via replay's `call` phase (same plugin path).
# Writes results/hindsight-aws-<tag>-native-retry.jsonl; originals are kept untouched.
source ${R7:?}/env.sh
T=$1; SYS=hindsight-aws-$T; H=$R7/homes/hsl-aws-$T; PY=$R3/venvs/hindsight/bin/python
export HOME=$R7/fakehome/hsl-aws-$T
cd $REPO
OUT=$R7/results/${SYS}-native-retry.jsonl
$PY -I - "$R7/results/${SYS}-native_answers.jsonl" "$R7/corpus/questions_frozen.json" > $R7/results/${SYS}-retry-qids.txt <<'EOF'
import json, sys
bad = [json.loads(l)["qid"] for l in open(sys.argv[1]) if "exceeds the available context" in l]
print("\n".join(bad))
EOF
for Q in $(cat $R7/results/${SYS}-retry-qids.txt); do
  grep -q "\"qid\": \"$Q\"" $OUT 2>/dev/null && continue
  ARGS=$($PY -I -c "import json,sys; q=[x for x in json.load(open('$R7/corpus/questions_frozen.json'))['questions'] if x['id']=='$Q'][0]; print(json.dumps({'query': q['question']}))")
  T0=$(date +%s)
  $PY -m bakeoff.replay call --system ${SYS}-retry --provider hindsight --home $H --call "hindsight_reflect:$ARGS" --call-result-chars 20000 > /dev/null 2>&1
  LAST=$(tail -1 $R7/results/${SYS}-retry_drain.jsonl)
  $PY -I -c "import json,sys; d=json.loads(sys.argv[1]); print(json.dumps({'qid':'$Q','secs':$(date +%s)-$T0,'raw':d}))" "$LAST" >> $OUT
  echo "$Q $(( $(date +%s)-T0 ))s"
done
