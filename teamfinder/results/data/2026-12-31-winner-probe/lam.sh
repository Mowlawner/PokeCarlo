cd /c/Users/elias/PycharmProjects/PokeCarlo
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 RAYON_NUM_THREADS=1
PY=vendor/pikapro/venv/Scripts/python.exe
for lam in 0.95 1.0; do
  n=$(echo $lam | tr -d '.'); [ "$lam" = "0.95" ] && n=95; [ "$lam" = "1.0" ] && n=100
  $PY -X utf8 -u teamfinder/scripts/pikapro/train_doubles_b.py --init vendor/pikapro/work/net2/stage_a.pt --out vendor/pikapro/work/lam_test_$n --minutes 14 --kl-beta0 0 --kl-beta-min 0 --kl-beta-end 0 --no-stop-check --plateau-after-fade2-checks 0 --no-bot --pool-every 50 --check-every-minutes 100 --val-games 8 --hourly-games 8 --lr-hours 8 --lam $lam > vendor/pikapro/work/probe_b/lam_$n.log 2>&1
done
echo done > vendor/pikapro/work/probe_b/lam_done.txt
