cd C:/Users/elias/PycharmProjects/PokeCarlo-tech3/teamfinder
export TEAMFINDER_LOCAL=C:/Users/elias/PycharmProjects/PokeCarlo-tech-local.toml PYTHONPATH=.
PY=C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/.venv/Scripts/python
R=C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/data/runs
F=C:/Users/elias/PycharmProjects/PokeCarlo-tech/teamfinder/my_teams.txt
for i in 1 2 3; do
$PY -u -m teamfinder shard run "Top 7 Glimmora" "Anti25 Top 2 fixed" "Search Mono Grass/3 Top 1 (g6-11) (39.7%)" "Search Mono Grass/1 Top 1 (g8-69) (39.0%)" "Search MD Screen/Top 1 (g8-82)" --file $F --format doubles-md --games 200 --crn 1 --pairs search-d1-allystay:search-d1-labopp search-d1-mt:search-d1-labopp --by cell --shard $i/3 --out $R/mt-shards --budget-minutes 80 > $R/mt-$i.txt 2>&1 &
done
wait; touch $R/mt.done
