cd C:/Users/elias/PycharmProjects/PokeCarlo-tech3/teamfinder
export TEAMFINDER_LOCAL=C:/Users/elias/PycharmProjects/PokeCarlo-tech-local.toml PYTHONPATH=.
PY=C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/.venv/Scripts/python
R=C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/data/runs
for i in 1 2; do
$PY -u -m teamfinder search --config configs/singles_md.toml --name singles-md --opponent-pool singles --heldout-opponents 19 --baselines --ablate 0 --exploit-check 0 --diversity-penalty 0.04 --island $i/2 --population 48 --offspring 96 --immigrants 12 --generations 6 --opponents-per-round 24 --games 1 --run-dir $R/singles-island$i > $R/singles-island$i.txt 2>&1 &
done
wait
touch $R/singles.done
