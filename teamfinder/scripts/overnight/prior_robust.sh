cd C:/Users/elias/PycharmProjects/PokeCarlo-tech2/teamfinder
export TEAMFINDER_LOCAL=C:/Users/elias/PycharmProjects/PokeCarlo-tech-local.toml PYTHONPATH=.
PY=C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/.venv/Scripts/python
R=C:/Users/elias/PycharmProjects/PokeCarlo/teamfinder/data/runs
F=C:/Users/elias/PycharmProjects/PokeCarlo-tech/teamfinder/my_teams.txt
T=("Search No Species Prior/Top 1 (g7-17) (91.0%)" "Search No Species Prior/Top 2 (g8-79) (84.7%)" "Search No Species Prior/Top 3 (g8-4) (85.7%)" "Search No Species Prior/Top 4 (g6-8) (78.7%)" "Search No Species Prior/Top 5 (g7-2) (79.3%)" "Search Usage Prior/Top 1 (g4-52) (78.7%)" "Search Usage Prior/Top 2 (g7-41) (77.3%)" "Search Usage Prior/Top 3 (g8-47) (85.3%)")
for i in 1 2 3; do
$PY -u -m teamfinder shard run "${T[@]}" --file $F --format doubles-md --games 400 --crn 1 --pairs search-d1-allystay:greedy search-d1-allystay:search-d1 --pool both --out $R/prior-robust-shards --label priorrobust --budget-minutes 80 --shard $i/3 > $R/prior-robust-$i.txt 2>&1 &
done
wait
touch $R/prior-robust.done
