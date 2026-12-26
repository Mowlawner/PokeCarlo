#!/usr/bin/env bash
# 2026-12-25 Reg M-D singles no-prior search: 4 islands x 50 generations, run one after another (2 workers, nice 19).
# Resumable: rerun the same command; finished islands restore from their checkpoint (0 new games) and an interrupted island
# continues at its last checkpointed generation. Protocol: benchmarks/preregistered/singles_md_noprior_protocol.md.
# Needs the Showdown server (started automatically if not running). Run from teamfinder/:  bash scripts/experiments/noprior_islands.sh
set -u
cd "$(dirname "$0")/../.."
for I in 1 2 3 4; do
  nice -n 19 .venv/bin/python -u -m teamfinder search --config configs/singles_md_noprior.toml --opponent-pool md-usage \
    --policy search-d1-allystay --lab-bring-share 0.5 --lab-bring-beta 0 --workers 2 \
    --population 32 --offspring 32 --immigrants 8 --opponents-per-round 32 --games 1 --eta 2 --generations 50 \
    --final-top 3 --heldout-games 1 --baselines --ablate 0 --exploit-check 0 --robust-opponents 0 --log-games 0 \
    --island "$I/4" --run-dir "data/runs/noprior/island$I" 2>&1 | grep -v -i "warning" | tee -a "data/runs/noprior/island$I.log"
done
