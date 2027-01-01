import sys,re; sys.path.insert(0,'vendor/pikapro/work/ots'); sys.path.insert(0,'.')
from replay_probe import *
import dbl_ots_search_b as O
FR=re.compile(r"(\d+)/(\d+)")
def match(t,c,tol):
    if len(t)!=len(c): return False
    for x,y in zip(t,c):
        if x==y: continue
        fx=FR.findall(x); fy=FR.findall(y)
        if not fx or len(fx)!=len(fy) or FR.sub("#",x)!=FR.sub("#",y): return False
        for (a,b),(c_,d) in zip(fx,fy):
            if abs(int(a)/int(b)-int(c_)/int(d))*100>tol: return False
    return True
rng=np.random.default_rng(1); pr_=O.prior()
for pi in range(4):
    ta,tb=pool[pairs[pi][0]],pool[pairs[pi][1]]
    bt,hist,snaps=play(ta,tb,100+pi,5)
    for t in (2,3,4):
        if t not in snaps: continue
        upto,truelog=snaps[t]; n=1500; acc={0:0,2:0,4:0,6:0,10:0}; accP={0:0,2:0,4:0,6:0,10:0}
        sheet=O.open_sheet(tb)
        for i in range(n):
            b=replay(ta,tb,int(rng.integers(1<<30)),hist,upto)
            if b is not None:
                l=list(b.log(0))
                for k in acc: acc[k]+=match(truelog,l,k)
            blocks=[O.with_spread(x,(pr_.get(O.species_key(x)) or [[]])[int(rng.integers(len(pr_.get(O.species_key(x)) or [[]])))]) for x in sheet]
            tbp="\n\n".join(blocks); 
            # same order as true required: rebuild in true order
            bl=O.split_blocks(tb); tbp="\n\n".join(O.with_spread(O.strip_block(x),(pr_.get(O.species_key(x)) or [[]])[int(rng.integers(len(pr_.get(O.species_key(x)) or [[]])))]) for x in bl)
            b=replay(ta,tbp,int(rng.integers(1<<30)),hist,upto)
            if b is not None:
                l=list(b.log(0))
                for k in accP: accP[k]+=match(truelog,l,k)
        print(pi,"turn",t,"true-team spreads",acc,"prior spreads",accP,"of",n,flush=True)
