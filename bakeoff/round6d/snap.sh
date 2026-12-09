#!/bin/zsh
# one status line per arm -> logs/snap.jsonl
R7=${R7:?}
for pb in 19301:hermes:g3 19302:hermes:g4; do p=${pb%%:*}; r=${pb#*:}; b=${r%%:*}; a=${r##*:}
curl -s -m 20 127.0.0.1:$p/v1/default/banks/$b/stats | python3 -c "
import json,sys,time;d=json.load(sys.stdin);print(json.dumps({'ts':int(time.time()),'arm':'$a','docs':d['total_documents'],'nodes':d['total_nodes'],'ops':d['operations_by_status'],'pend_cons':d['pending_consolidation'],'fail_cons':d['failed_consolidation'],'obs':d['total_observations']}))" >> $R7/logs/snap.jsonl
done
for a in g3 g4; do echo "$a items $(grep -c '"type"' $R7/results/hindsight-aws-${a}_replay_log.jsonl)"; done
tail -3 $R7/logs/snap.jsonl
