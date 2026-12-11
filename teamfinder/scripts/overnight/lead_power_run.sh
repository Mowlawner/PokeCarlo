R=C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/data/runs
while [ ! -f $R/sand.done ]; do sleep 120; done
cd C:/Users/elias/PycharmProjects/PokeCarlo-tech3/teamfinder
export TEAMFINDER_LOCAL=C:/Users/elias/PycharmProjects/PokeCarlo-tech-local.toml PYTHONPATH=.
for i in 1 2 3; do C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/.venv/Scripts/python -u $R/lead_power.py >> $R/lead-power.txt 2>&1 || break; grep -q "^done" $R/lead-power.txt && break; done
touch $R/lead-power.done
