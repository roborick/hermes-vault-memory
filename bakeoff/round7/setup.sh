#!/bin/bash
# Runs ON the EC2 instance. Fetch pinned llama.cpp b13069 (CUDA 12.8 build), the two round-4 GGUFs, uv, hindsight-api 1.3.1.
set -euo pipefail
B=/opt/bk; sudo mkdir -p $B && sudo chown ubuntu:ubuntu $B; cd $B
chk() { local got; got=$(sha256sum "$1" | cut -d' ' -f1); [[ $got == "$2" ]] && echo "OK  $1" || { echo "BAD $1 $got"; exit 1; }; }
mkdir -p dl/llama dl/g3 dl/g4 logs
cd dl/llama
REL=https://github.com/ggml-org/llama.cpp/releases/download/b13069
curl -sSfL -o llama.tgz $REL/llama-b13069-bin-ubuntu-cuda-12.8-x64.tar.gz
chk llama.tgz 8a98cba391c73238719ec2a54ba9d559dd43bacd562ec64cba76b6bfe8cf994a
curl -sSfL -o cudart.tgz $REL/cudart-llama-b13069-bin-ubuntu-cuda-12.8-x64.tar.gz
chk cudart.tgz 9d905a398776d94cde76f7e482c2ba7e6696dbe8b8c95c9e6e61555ff9481355
mkdir -p x && tar -xzf llama.tgz -C x && tar -xzf cudart.tgz -C x
find x -name llama-server -type f
cd $B/dl/g3
curl -sSfL -o gemma-3-12b-it-Q4_K_M.gguf https://huggingface.co/ggml-org/gemma-3-12b-it-GGUF/resolve/ec0cbabd8dbff316f659876a50202295c3c4a314/gemma-3-12b-it-Q4_K_M.gguf
chk gemma-3-12b-it-Q4_K_M.gguf 7bb69bff3f48a7b642355d64a90e481182a7794707b3133890646b1efa778ff5
cd $B/dl/g4
curl -sSfL -o google_gemma-4-E2B-it-Q4_K_M.gguf https://huggingface.co/bartowski/google_gemma-4-E2B-it-GGUF/resolve/81012ba3538e061d5ee003f11f25335b17f82e2d/google_gemma-4-E2B-it-Q4_K_M.gguf
chk google_gemma-4-E2B-it-Q4_K_M.gguf 923c4c86177d2ee173a7f5b4fa3d0ac65f5962ab15e6d6a5bc250aec4fd7bf7e
cd $B
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
echo SETUP_DONE
