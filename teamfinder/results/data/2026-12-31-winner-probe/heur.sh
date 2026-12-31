cd /c/Users/elias/PycharmProjects/PokeCarlo
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 RAYON_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
vendor/pikapro/venv/Scripts/python.exe -X utf8 -u teamfinder/scripts/pikapro/train_doubles_b.py --init vendor/pikapro/work/net2/stage_a.pt --out vendor/pikapro/work/heur_test --minutes 14 --kl-beta0 0 --kl-beta-min 0 --kl-beta-end 0 --no-stop-check --plateau-after-fade2-checks 0 --no-bot --pool-every 50 --check-every-minutes 100 --val-games 8 --hourly-games 8 --lr-hours 8 --share-live 0.2 --share-frozen 0.05 --share-past 0.15 --share-heur 0.6 > vendor/pikapro/work/probe_b/heur.log 2>&1
echo done > vendor/pikapro/work/probe_b/heur_done.txt
