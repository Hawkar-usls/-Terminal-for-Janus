#!/usr/bin/env python3
"""AUTODIDACT R4: bounded learning-method selection, not a model authority.
A small actual gradient-based experiment validates the protocol before G3.
Same parent, examples, update budget, and split per method; choose on dev only.
Final test cannot choose a different winner. No model-generated commands."""
import argparse,hashlib,json,math,random,time
from pathlib import Path
from collections import Counter
METHODS=("uniform_sgd","balanced_sgd","balanced_replay","balanced_projected")
SKILLS=("rare_positive","new_feature","retention_conflict")
SEEDS=(41,73,109)
BUDGET=240
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)
def digest(x):return hashlib.sha256(canonical(x).encode()).hexdigest()
def sig(z):return 1/(1+math.exp(-max(-40,min(40,z))))
def grad(w,row):
    x,y=row;d=sig(sum(a*b for a,b in zip(w,x)))-y
    return [d*a for a in x]
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def update(w,g,lr):return [a-lr*b for a,b in zip(w,g)]
def assess(w,rows):
    cnt=Counter();ok=Counter()
    for x,y in rows:
        cnt[str(y)]+=1;ok[str(y)]+=int((dot(w,x)>=0)==bool(y))
    assert set(cnt)=={"0","1"}
    return {"total":len(rows),"correct":sum(ok.values()),"per_class":{k:ok[k]/cnt[k] for k in sorted(cnt)},"macro":sum(ok[k]/cnt[k] for k in cnt)/2}
def dataset(seed,skill,split,n,old=False):
    # Distinct random streams. Explicit synthetic feature learning, not JSON language.
    r=random.Random(seed*100000+SKILLS.index(skill)*1000+split+(200 if old else 0))
    rows=[]
    for i in range(n):
        y=int(r.random()<(0.15 if skill=="rare_positive" and split==1 and not old else 0.5))
        sign=2*y-1
        a=r.gauss(0,0.65);b=r.gauss(0,0.65);c=r.gauss(0,0.65)
        if old:a+=1.25*sign
        elif skill=="rare_positive":b+=1.35*sign
        elif skill=="new_feature":c+=1.45*sign
        else:a-=0.75*sign;c+=1.35*sign
        rows.append(([1.0,a,b,c],y))
    assert {y for x,y in rows}=={0,1}
    return rows
def parent_for(seed,skill):
    rows=dataset(seed,skill,0,160,True);w=[0.]*4;r=random.Random(seed+11)
    for i in range(160):w=update(w,grad(w,r.choice(rows)),0.07)
    return w,rows
def fit(method,parent,train,replay,seed):
    w=parent[:];r=random.Random(seed+500);classes={v:[x for x in train if x[1]==v] for v in (0,1)}
    counts=Counter();start=time.process_time()
    # Each arm spends exactly BUDGET gradient evaluations, not BUDGET
    # steps plus hidden replay/projection computations.
    while sum(counts.values())<BUDGET:
        t=sum(counts.values());balanced=method!="uniform_sgd"
        row=r.choice(classes[(t//2)%2] if balanced else train)
        g=grad(w,row);counts["new"]+=1
        if method=="balanced_replay" and sum(counts.values())<BUDGET and t%3==0:
            old=grad(w,r.choice(replay));counts["old"]+=1
            w=update(w,[(a+b)/2 for a,b in zip(g,old)],0.07)
        elif method=="balanced_projected" and sum(counts.values())<BUDGET:
            old=grad(w,r.choice(replay));counts["old"]+=1
            if dot(g,old)<0:
                coeff=dot(g,old)/max(1e-12,dot(old,old))
                g=[a-coeff*b for a,b in zip(g,old)]
            w=update(w,g,0.07)
        else:w=update(w,g,0.07)
    assert sum(counts.values())==BUDGET
    return w,dict(counts),time.process_time()-start
def decision(rows,baseline):
    # Per-skill average over development seeds. Protected old-task controls.
    # No final test fields accepted here.
    assert set(rows)==set(METHODS)
    eligible=[];details={}
    for m,rr in rows.items():
        assert len(rr)==len(SEEDS)
        assert all(set(x)=={"new","old","gradients"} for x in rr)
        assert all(x["gradients"]==BUDGET for x in rr)
        gains=[x["new"]["macro"]-b["new"]["macro"] for x,b in zip(rr,baseline)]
        retention=[x["old"]["macro"]-b["old"]["macro"] for x,b in zip(rr,baseline)]
        worst=min(min(x["new"]["per_class"].values()) for x in rr)
        ok=min(retention)>=-0.08 and sum(gains)/len(gains)>0.02 and worst>=0.45
        details[m]={"mean_dev_gain":sum(gains)/len(gains),"worst_old_delta":min(retention),"worst_class":worst,"eligible":ok}
        if ok:eligible.append((details[m]["mean_dev_gain"],min(retention),m))
    return {"selected":max(eligible)[2] if eligible else None,"details":details,"selection_split":"development_only"}
def exam(candidate,parent):
    # Confirm the chosen method or HOLD; never switch to a runner-up using test.
    checks={"new_mean_gain":sum(x["new"]["macro"]-b["new"]["macro"] for x,b in zip(candidate,parent))/len(parent)>0.02,
            "old_retention":all(x["old"]["macro"]>=b["old"]["macro"]-0.08 for x,b in zip(candidate,parent)),
            "worst_class":all(min(x["new"]["per_class"].values())>=0.45 for x in candidate)}
    return {"checks":checks,"admitted":all(checks.values()),"scope":"synthetic protocol only"}
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    results=[]
    for skill in SKILLS:
        baselines=[];dev={m:[] for m in METHODS};states={m:[] for m in METHODS};parents=[]
        for seed in SEEDS:
            parent,replay=parent_for(seed,skill);train=dataset(seed,skill,1,180)
            newdev=dataset(seed,skill,2,120);olddev=dataset(seed,skill,2,120,True)
            parents.append(parent)
            baselines.append({"new":assess(parent,newdev),"old":assess(parent,olddev)})
            for m in METHODS:
                w,counts,cpu=fit(m,parent,train,replay,seed)
                dev[m].append({"new":assess(w,newdev),"old":assess(w,olddev),"gradients":sum(counts.values())})
                states[m].append({"weights":w,"gradient_counts":counts,"cpu_seconds":cpu,"parent_sha256":digest(parent),"train_sha256":digest(train),"replay_sha256":digest(replay)})
        chosen=decision(dev,baselines)
        # Seal candidate weights and method selection before constructing final fixtures.
        sealed={"skill":skill,"dev":dev,"baseline_dev":baselines,"decision":chosen,"states":states}
        path=a.out/(skill+"-sealed.json");path.write_text(canonical(sealed)+"\n")
        seal=hashlib.sha256(path.read_bytes()).hexdigest()
        selected=chosen["selected"];test_base=[];test_candidate=[]
        for i,seed in enumerate(SEEDS):
            newtest=dataset(seed,skill,3,180);oldtest=dataset(seed,skill,3,180,True)
            test_base.append({"new":assess(parents[i],newtest),"old":assess(parents[i],oldtest)})
            if selected:
                w=states[selected][i]["weights"];test_candidate.append({"new":assess(w,newtest),"old":assess(w,oldtest)})
        result={"skill":skill,"sealed_sha256":seal,"development_decision":chosen,"test_parent":test_base,"test_selected":test_candidate,
                "final":exam(test_candidate,test_base) if selected else {"admitted":False,"reason":"NO_DEVELOPMENT_CANDIDATE"},
                "no_fallback_after_test":True}
        results.append(result);print("JANUS_AUTODIDACT_METHOD_RESULT "+canonical(result),flush=True)
    report={"schema":"janus.autodidact.method_selection.r1","skills":list(SKILLS),"methods":list(METHODS),"seeds":list(SEEDS),
            "gradient_budget_per_arm":BUDGET,"candidate_fits":len(SKILLS)*len(METHODS)*len(SEEDS),"results":results,
            "model":"4-parameter logistic learner with actual SGD updates","g3_weights_changed":False,
            "production_admission":False,"native_autodidact_integration":False,"authority_delta":0,
            "limitations":["Synthetic tasks only, not language or JSON mastery.","Balanced methods change sampling; replay/projected methods spend part of fixed gradient budget on old data. Compute costs per gradient not identical; CPU time recorded.","Final fixtures are deterministic in same script; not independent externally sealed SNAP.","Selection is fixed policy, not learned strategy prediction. No automatic execution or recursive self-modification."]}
    (a.out/"report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    print("JANUS_AUTODIDACT_METHOD_REPORT "+canonical(report),flush=True)
if __name__=="__main__":main()
