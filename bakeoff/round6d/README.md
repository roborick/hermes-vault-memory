# Round 6d scripts

These scripts produced [report/ROUND6D.md](../../report/ROUND6D.md). They expect the round-3 to round-6 harness in
`bakeoff/`, a private corpus and an AWS account, so read them rather than run them as they are.

**Environment variables:**

- `R7`: the round directory.
- `R3`: round 3, for its Hindsight virtualenv.
- `AWS_DIR`: holds the instance id, the security-group id and the SSH config.
- `VPC_ID`: the VPC to launch in.
- `R6`: round 6, for its LongMemEval vault results.

Local paths and account identifiers were replaced with these variables for publication. Nothing else was changed.

| Script | Runs on | What it does |
|---|---|---|
| `launch.sh`, `userdata.sh` | Mac | Launch the tagged, encrypted `g6e.xlarge`. Instance-initiated shutdown is set to terminate, and user data arms `shutdown -h +1440` as a dead-man switch |
| `setup.sh` | instance | Fetch llama.cpp b13069 and the two GGUFs, pinned by sha256; install `hindsight-api` 1.3.1 with uv |
| `run.sh` | instance | Start and stop one llama.cpp server and one `hindsight-api` per arm (`g3` = Gemma 3 12B, `g4` = Gemma 4 E2B, `l3`/`l4` = LongMemEval banks). `NP` and `CTX` set the slots and the per-slot context |
| `tunnel_keeper.sh` | Mac | Keeps the single SSH ingress rule on the Mac's current IP and keeps the SSH tunnel to the APIs up |
| `run_hsl_aws.sh` | Mac | `ingest` (round-3 replay through the plugin in `local_external` mode), `drain`, and `ask` (auto, `+tool` and `reflect`) |
| `retry_native.sh` | Mac | Re-runs `hindsight_reflect` once for questions whose first answer was a context-overflow error |
| `snap.sh`, `lme_snap.py` | Mac | Periodic bank stats: documents, nodes, observations and pending consolidation |
| `lme.py` | Mac | LongMemEval-S: stratified fixed subset, per-question banks, ask (recall → Haiku reader with the official prompt, and `reflect`), and the official `get_anscheck_prompt` judge prompts with a Haiku judge |
| `build_r7.py` | Mac | Builds `round6d_scorecard.json` and `round6d_grades_by_question.json` from the saved result files |
