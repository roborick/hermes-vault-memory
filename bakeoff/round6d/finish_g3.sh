#!/bin/zsh
# finish_g3.sh : waits for ask_arm.sh g3 to finish (EXIT=0 in logs/ask_g3.log), then judges the 5 g3 arms with the
# same Haiku judge, re-runs analyze (scorecard.json), pulls llama metrics + remote logs, and pg_dumps the g3 bank.
# Instance teardown is NOT done here (done by the worker after checking everything).
source ${R7:?}/env.sh
L=$R7/logs/ask_g3.log
until grep -q '^EXIT=' $L 2>/dev/null; do sleep 120; done
grep -q '^EXIT=0' $L || { echo "ask_g3 failed: $(tail -3 $L)"; exit 1; }
cd $REPO
OV=$R3/venvs/ov/bin/python
$OV -m bakeoff.judge hindsight-aws-g3 hindsight-aws-g3+tool hindsight-aws-g3-alltypes hindsight-aws-g3-alltypes+tool hindsight-aws-g3-nativefinal
$OV -m bakeoff.analyze
ssh -F $R7/aws/ssh_config bk3 'bash /opt/bk/run.sh g3 metrics' > $R7/results/hindsight-aws-g3_llama_metrics_final.txt
mkdir -p $R7/aws/remote-logs/bk3
ssh -F $R7/aws/ssh_config bk3 'cd /opt/bk && tar czf - logs home-g3/api.env' | tar xzf - -C $R7/aws/remote-logs/bk3
zsh $R7/scripts/snapshot.sh bk3 g3 5432
echo "finish_g3 done $(date -u +%FT%TZ)"
