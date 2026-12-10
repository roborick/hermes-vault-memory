#!/bin/zsh
# snapshot.sh <bk3|bk4> <arm-home e.g. g4|l4|g3> <pg port> : pg_dump -Fc of that Hindsight Postgres to
# $R7/snapshots/<arm>-<UTC stamp>.dump (private, outside the repo), then verify it lists cleanly and record sha256.
set -e
H=$1; A=$2; P=$3; S=$R7/snapshots; umask 077; mkdir -p $S
F=$S/hindsight-$A-$(date -u +%Y%m%dT%H%MZ).dump
B=/opt/bk/home-$A/.pg0/installation/18.7.0/bin
ssh -F $R7/aws/ssh_config $H "PGPASSWORD=${PGPW:?} $B/pg_dump -h 127.0.0.1 -p $P -U hindsight -d hindsight -Fc -Z 6" > $F
ssh -F $R7/aws/ssh_config $H "PGPASSWORD=${PGPW:?} $B/psql -h 127.0.0.1 -p $P -U hindsight -d hindsight -Atc \"select bank_id, count(*) from memory_units group by 1 order by 1\"" > $F.rowcounts.txt 2>&1 || true
N=$(ssh -F $R7/aws/ssh_config $H "$B/pg_restore -l" < $F | grep -c "TABLE DATA" || true)
SHA=$(shasum -a 256 $F | cut -d' ' -f1)
echo "{\"file\": \"$F\", \"bytes\": $(stat -f %z $F), \"sha256\": \"$SHA\", \"table_data_entries\": $N, \"ts\": $(date +%s)}" | tee -a $S/manifest.jsonl
