#!/bin/sh
# seed_brutha_model.sh <arm>: round 5's pinned Xenova/bge-small-en-v1.5 (commit ea104dac, model.onnx sha256 828e1496... =
# HF LFS etag, re-fetched by the harness for 6c because round 5's copy was removed at its cleanup) into the arm's hf-hub
# cache, so Brutha's embedder finds it offline. Brutha itself never reaches the network.
R=$R6C; D=$R/dl/hf/bge-small-en-v1.5; SHA=$(cut -d' ' -f2 $D/COMMIT)
C=$R/fakehome/$1/.brutha/models/embed-v1/models--Xenova--bge-small-en-v1.5
mkdir -p $C/refs $C/snapshots/$SHA/onnx
printf %s "$SHA" > $C/refs/main
for f in onnx/model.onnx tokenizer.json config.json special_tokens_map.json tokenizer_config.json; do cp -c $D/$f $C/snapshots/$SHA/$f 2>/dev/null || cp $D/$f $C/snapshots/$SHA/$f; done
echo "seeded $1"
