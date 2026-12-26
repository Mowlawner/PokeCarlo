cd C:/Users/elias/PycharmProjects/PokeCarlo-tech2/teamfinder
export TEAMFINDER_LOCAL=C:/Users/elias/PycharmProjects/PokeCarlo-tech-local.toml PYTHONPATH=.
PY=C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/.venv/Scripts/python
R=C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/data/runs
F=C:/Users/elias/PycharmProjects/PokeCarlo-tech/teamfinder/my_teams.txt
T=("Search Mono Grass/3 Top 1 (g6-11) (39.7%)" "Search Mono Grass/1 Top 1 (g8-69) (39.0%)" "Search Mono Grass/3 Top 2 (g8-88) (37.3%)" "Search Mono Grass/2 Top 4 (g8-40) (36.3%)" "Search Mono Grass/3 Top 4 (g5-9) (36.0%)")
for i in 1 2 3; do
$PY -u -m teamfinder shard run "${T[@]}" --file $F --format doubles-md --games 400 --crn 1 --pairs search-d1-allystay:greedy search-d1-allystay:search-d1 --pool both --out $R/grass-robust-shards --label grassrobust --budget-minutes 80 --shard $i/3 > $R/grass-robust-$i.txt 2>&1 &
done
wait
touch $R/grass-robust.done
