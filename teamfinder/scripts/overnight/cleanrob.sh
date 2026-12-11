R=C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/data/runs
while [ ! -f $R/disguise-robust.done ]; do sleep 60; done
cd C:/Users/elias/PycharmProjects/PokeCarlo-tech3/teamfinder
export TEAMFINDER_LOCAL=C:/Users/elias/PycharmProjects/PokeCarlo-tech-local.toml PYTHONPATH=.
PY=C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/.venv/Scripts/python
F=C:/Users/elias/PycharmProjects/PokeCarlo-tech/teamfinder/my_teams.txt
T=("Search Clean/Mono Grass/3 Top 1 (g6-11) (39.7%) clean" "Search Clean/Mono Grass/1 Top 1 (g8-69) (39.0%) clean" "Search Clean/Mono Grass/3 Top 2 (g8-88) (37.3%) clean" "Search Clean/Mono Grass/2 Top 4 (g8-40) (36.3%) clean" "Search Clean/Mono Grass/3 Top 4 (g5-9) (36.0%) clean" "Search Clean/No Species Prior/Top 5 (g7-2) (79.3%) clean"
 "Search Mono Grass/Beat Up Top 3 (35.3% held-out)" "Search Mono Grass/Beat Up Top 1 (34.0% held-out)" "Search Mono Grass/Beat Up Top 5 (32.0% held-out)"
 "Search Mono Grass/Off-meta Top 1 (g8-18) (41.0%)" "Search Mono Grass/Off-meta Top 2 (g8-32) (36.0%)" "Search Mono Grass/Off-meta Top 3 (g8-92) (32.0%)" "Search Mono Grass/Off-meta Top 4 (g8-58) (38.0%)" "Search Mono Grass/Off-meta Top 5 (g5-80) (36.7%)")
for pass in 1 2 3; do
for i in 1 2 3; do
$PY -u -m teamfinder shard run "${T[@]}" --file $F --format doubles-md --games 200 --crn 1 --pairs search-d1-allystay:greedy search-d1-allystay:search-d1 --pool both --out $R/cleanrob-shards --label cleanrob --budget-minutes 80 --shard $i/3 > $R/cleanrob-$i.txt 2>&1 &
done
wait
done
touch $R/cleanrob.done
