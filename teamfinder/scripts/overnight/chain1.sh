# waits for the first robust pass, resumes it twice more, then runs the off-meta Grass island and the prior experiment
R=C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/data/runs
cd $R
while [ ! -f grass-robust.done ]; do sleep 60; done
for pass in 2 3; do
  rm -f grass-robust.done
  bash grass_robust.sh
  # the script touches grass-robust.done at the end
done
cd C:/Users/elias/PycharmProjects/PokeCarlo-tech/teamfinder
export TEAMFINDER_LOCAL=C:/Users/elias/PycharmProjects/PokeCarlo-tech-local.toml PYTHONPATH=.
PY=C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/.venv/Scripts/python
COMMON="--population 48 --offspring 96 --immigrants 12 --generations 8 --opponents-per-round 24 --games 1 --diversity-penalty 0.04"
$PY -u -m teamfinder search --config configs/mono_grass_offmeta.toml --name mono-grass-offmeta $COMMON --run-dir $R/mono-grass-offmeta > $R/mono-grass-offmeta.txt 2>&1 &
$PY -u -m teamfinder search --config configs/no_species_prior.toml --name no-prior $COMMON --run-dir $R/no-prior > $R/no-prior.txt 2>&1 &
$PY -u -m teamfinder search --config configs/usage_prior.toml --name usage-prior $COMMON --run-dir $R/usage-prior > $R/usage-prior.txt 2>&1 &
wait
touch $R/chain1.done
