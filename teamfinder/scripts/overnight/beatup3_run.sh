cd C:/Users/elias/PycharmProjects/PokeCarlo-tech3/teamfinder
export TEAMFINDER_LOCAL=C:/Users/elias/PycharmProjects/PokeCarlo-tech-local.toml PYTHONPATH=.
PY=C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/.venv/Scripts/python
R=C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/data/runs
for i in 1 2; do
$PY -u -m teamfinder search --config configs/mono_grass_beatup.toml --name mono-grass-beatup3 --island $i/2 --population 48 --offspring 96 --immigrants 12 --generations 8 --opponents-per-round 24 --games 1 --diversity-penalty 0.04 --run-dir $R/mono-grass-beatup3-island$i > $R/mono-grass-beatup3-island$i.txt 2>&1 &
done
wait
touch $R/beatup3.done
