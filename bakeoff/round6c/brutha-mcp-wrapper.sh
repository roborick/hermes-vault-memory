#!/bin/sh
# round 6c wrapper: Brutha Solo v1.0.2 under the round-5 sandbox profile (loopback only, writes only under $R6C), sandbox HOME
export HOME=$R6C/fakehome/${BRUTHA_ARM:-brutha}; mkdir -p "$HOME"
cd $HOME
exec sandbox-exec -D SANDBOX_ROOT=$R6C -f $R6C/scripts/sandbox.sb $R6C/bin/brutha/brutha-mcp "$@"
