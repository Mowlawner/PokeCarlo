cd /c/Users/elias/PycharmProjects/PokeCarlo
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 RAYON_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
PY=vendor/pikapro/venv/Scripts/python.exe; CK=vendor/pikapro/work/stage_b_ab/winner_best_val.pt; T=teamfinder/scripts/pikapro/dbl_teacher_b.py
$PY -X utf8 -u $T gen vendor/pikapro/work/teacher/pilot_train --checkpoint $CK --minutes 45 --workers 22 --device cuda --k 6 --replies 8 --seed 101 --teams train > vendor/pikapro/work/teacher/pilot_gen.log 2>&1
echo gen_done > vendor/pikapro/work/teacher/pilot_gen_done.txt
$PY -X utf8 -u $T gen vendor/pikapro/work/teacher/pilot_heldout --checkpoint $CK --minutes 5 --workers 22 --device cuda --k 6 --replies 8 --seed 202 --teams hourly > vendor/pikapro/work/teacher/pilot_heldout.log 2>&1
echo heldout_done > vendor/pikapro/work/teacher/pilot_heldout_done.txt
