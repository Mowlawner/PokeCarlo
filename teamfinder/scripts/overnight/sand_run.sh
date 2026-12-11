R=C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/data/runs
while [ ! -f $R/disguise-robust.done ]; do sleep 120; done
export TEAMFINDER_LOCAL=C:/Users/elias/PycharmProjects/PokeCarlo-tech-local.toml
PY=C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/.venv/Scripts/python
for w in tech3 tech; do
 d=C:/Users/elias/PycharmProjects/PokeCarlo-$( [ $w = tech3 ] && echo tech3 || echo tech )/teamfinder
 cd $d; PYTHONPATH=. $PY -u $R/sand_pools.py $w > $R/sand-pools-$w.txt 2>&1
 mv $d/sand-pools-$w.json $R/ 2>/dev/null
done
touch $R/sand.done
