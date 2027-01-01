import sys, os, re, time, json
for _v in ("OMP_NUM_THREADS","MKL_NUM_THREADS","RAYON_NUM_THREADS","OPENBLAS_NUM_THREADS"): os.environ.setdefault(_v,"1")
sys.path.insert(0,'teamfinder/scripts/pikapro')
os.environ.setdefault("PIKAPRO_USAGE","vendor/pikapro/work/usage/doubles_md_usage.txt")
import numpy as np, pikapro
import dbl_pairs as P, dbl_playout as D, stage_b_rollout as SB
pool={t["id"]:t["text"] for t in P.load_pool()}; pairs=SB.val_pairs()
def blocks(t): return [b for b in t.strip().split("\n\n")]
def play(ta,tb,seed,maxturn):
    bt=pikapro.Battle(D.FMT,[ta,tb],seed,log=True); S=[D.Seat(bt,0,"richer",ta,view="real"),D.Seat(bt,1,"richer",tb,view="real")]; hist=[]; snaps={}
    r=0
    while not bt.over and bt.turn<=maxturn and r<200:
        r+=1; cur=[]
        for k in (0,1):
            if S[k].needs(): S[k].act(S[k].s.choose_builtin("simple_heuristics",seed+r+k)); cur.append((k,S[k].last_txt))
        hist.append(cur)
        if not bt.over:
            for s in S: s.sync()
        snaps[bt.turn]=(len(hist),list(bt.log(0)))
    return bt,hist,snaps
def replay(ta,tb2,seed,hist,upto):
    b=pikapro.Battle(D.FMT,[ta,tb2],seed,log=True)
    for rnd in hist[:upto]:
        for k,txt in rnd:
            try: b.submit(k,b.parse_choice(k,txt))
            except Exception as e: return None
    return b
if __name__=="__main__":
    rng=np.random.default_rng(1); res={}
    for pi in range(6):
        ta,tb=pool[pairs[pi][0]],pool[pairs[pi][1]]
        bt,hist,snaps=play(ta,tb,100+pi,6)
        for t in (2,3,4,5):
            if t not in snaps: continue
            upto,truelog=snaps[t]
            # (a) same seed, same team (sanity), (b) random seeds same team, (c) random seed + other spreads of the same team (permuted spreads among members)
            acc={"sameseed":0,"randseed":0}; n=200; t0=time.time()
            for i in range(n):
                b=replay(ta,tb,100+pi,hist,upto); acc["sameseed"]+= b is not None and list(b.log(0))==truelog
                b=replay(ta,tb,int(rng.integers(1<<30)),hist,upto); acc["randseed"]+= b is not None and list(b.log(0))==truelog
            print(pi,"turn",t,acc,"of",n,f"{(time.time()-t0)/(2*n)*1000:.1f} ms/replay",flush=True)
