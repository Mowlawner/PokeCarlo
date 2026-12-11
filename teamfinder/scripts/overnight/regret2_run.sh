cd C:/Users/elias/PycharmProjects/PokeCarlo-tech3/teamfinder
export TEAMFINDER_LOCAL=C:/Users/elias/PycharmProjects/PokeCarlo-tech-local.toml PYTHONPATH=.
PY=C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/.venv/Scripts/python
R=C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/data/runs
for T in "Top 7 Glimmora" "Anti25 Top 2 fixed"; do
 $PY -m teamfinder regret picks "$T" --policy search-d1-bw --out $R/regret2 > $R/regret2-picks.txt 2>&1
done
for i in 1 2 3; do
 ( for T in "Top 7 Glimmora" "Anti25 Top 2 fixed"; do $PY -u -m teamfinder regret run "$T" --stage 3 --shard $i/3 --out $R/regret2 --budget-minutes 80; done ) > $R/regret2-$i.txt 2>&1 &
done
wait; touch $R/regret2.done
