#!/usr/bin/env python3
"""R4.5: extend durable learning memory; actual bounded predictive pilot.
Known real G3 evidence is kept separate from a logistic-model strategy study.
No model promotion, new permissions, native organ invocation, or paid compute."""
import argparse,collections,hashlib,json,math,random,statistics,time,zipfile
from pathlib import Path
from janus_autodidact_method_memory import strict,canon,digest,load_pinned,append,verify_chain,import_r42,summary
from janus_g3_hereditary_custody import safetensors,same_config,persist,read_member,require,PARENT
from janus_autodidact_method_selection import fit,assess,grad,update,METHODS,BUDGET
R42={"blob":"803286c294490498a19557f4f4b3e38bac6f46ef","commit":"4baa7d15ddcbce08cddda090c56a7cbd39de2451","path":"data/JANUS-AUTODIDACT-R42-G3-METHOD-COMPETITION-RESULT-20261204.json"}
TITAN={"blob":"b4bc15581ce798ded6e5eb2648c76189535704fb","commit":"a9be9e5ce0881ff5605311fa47a587dbe999bf58","path":"data/JANUS-TITAN-CORE-MODULE-AND-OPTIMIZER-LINEAGE-CAPSULE-v1.0/40-optimizer-benchmark-provenance.json"}
OLD_HEAD="0653180fe9b997e0a5fdc7e98a246ba8c08bc957d146560f05848d1a41c9ab19"
ZIP_SHA="5e6e6773f80421271130760061d3ee644b08ee4fee7cc9f7483d006a2887c5e5"
# Explicit descriptors: observed class balance, signed feature relation to
# old task, new-signal strength. All known before outcomes in this simulator.
# Not a learned text embedding or representation of a real G3 skill.
TRAIN=[(p,c,s) for p in (.18,.5) for c in (-.8,0.,.8) for s in (.8,1.5)]
TEST=[(.25,-.4,1.1),(.35,.4,1.2),(.45,-.6,1.4),(.3,.6,.9),(.5,-.2,1.1),(.2,.2,1.3)]
SHIFT=[(.08,-1.4,.5),(.6,1.4,.6),(.12,-1.2,2.0),(.7,1.2,2.0)]
def sha(b):return hashlib.sha256(b).hexdigest()
def save(path,obj):persist(path,(canon(obj)+"\n").encode())
def restore(a):
    oldbytes=(a.previous/"journal.jsonl").read_bytes();rows=[strict(l) for l in oldbytes.splitlines()]
    require(len(rows)==15 and verify_chain(rows)==OLD_HEAD,"OLD_JOURNAL")
    additions=import_r42(a.r42,R42)
    require(len(additions)==4 and all(x["decision"]=="NOT_SELECTED" for x in additions),"R42_GATE")
    for e in additions:rows,ok=append(rows,e);require(ok,"EXPECTED_APPEND")
    for e in additions:rows,ok=append(rows,e);require(not ok,"REPLAY")
    require(len(rows)==19 and rows[:15]==[strict(l) for l in oldbytes.splitlines()],"HISTORY_CHANGED")
    jb="".join(canon(x)+"\n" for x in rows).encode();persist(a.out/"journal.jsonl",jb)
    save(a.out/"summary.json",summary(rows))
    report=load_pinned(a.r42,R42)["actual_report"]
    require(report["selected"] is None and report["final"]["admitted"] is False,"R42_NOT_REJECTED")
    require(a.weights.stat().st_size<=24_000_000 and sha(a.weights.read_bytes())==ZIP_SHA,"ZIP_PIN")
    pb=(a.parent/"adapter_model.safetensors").read_bytes();pc=(a.parent/"adapter_config.json").read_bytes()
    spec,n=safetensors(pb,PARENT);require(n==1089536,"PARENT_COUNT")
    preserved=[]
    with zipfile.ZipFile(a.weights) as z:
        for arm in report["arms"]:
            method=arm["arm"];require(method in ("skew_sft","balanced_sft","balanced_replay","gradient_projection"),"METHOD")
            expected=arm["adapter_sha256"];prefix="candidates/"+method+"/"
            b=read_member(z,prefix+"adapter_model.safetensors",8_000_000);c=read_member(z,prefix+"adapter_config.json",100_000)
            cs,cn=safetensors(b,expected);same_config(pc,c);require(cs==spec and cn==n,"LAYOUT")
            dst=a.out/"rejected"/expected
            persist(dst/"adapter_model.safetensors",b);persist(dst/"adapter_config.json",c)
            rec={"method":method,"adapter_sha256":expected,"parent_sha256":PARENT,"source_run":47393750986,"source_artifact":15874031707,"decision":"REJECTED_DEVELOPMENT","production_admission":False}
            save(dst/"lineage.json",rec);preserved.append(rec)
    cursor={"schema":"janus.autodidact.receipt_cursor.v2","previous_head_sha256":OLD_HEAD,"journal_head_sha256":verify_chain(rows),
            "observed_events":[x["event_key"] for x in rows],"model_parent_sha256":PARENT,"mastered_document_ids":[],"approved_new_parent":None}
    save(a.out/"receipt_cursor.json",cursor)
    titan=load_pinned(a.titan,TITAN)
    m=titan["result_files"]["meta_log"]
    require(m["rows"]==542 and m["unique_producer_configurations"]==26,"TITAN_PIN")
    rec={"source":TITAN,"archival_rows":m["rows"],"configurations":m["unique_producer_configurations"],
         "source_hashes":titan["source_lineage"]["distinct_source_hashes"],"raw_rows_recovered":0,
         "training_eligible":False,"status":"AGGREGATE_ONLY_RAW_HOLD","limitations":titan["limitations"]}
    save(a.out/"titan_recovery.json",rec)
    return {"events":len(rows),"head":verify_chain(rows),"new_rejected":preserved,"titan":rec,"g3_forecast":{"decision":"ABSTAIN","reason":"Only one comparable four-arm G3 method cohort; zero eligible methods; no cross-skill labels."}}
def data(desc,seed,n,phase,old=False):
    p,c,s=desc;r=random.Random(seed*1009+phase*31+(17 if old else 0));rows=[]
    for _ in range(n):
        y=int(r.random()<(p if phase==1 and not old else .5));sign=2*y-1
        a,b,z=[r.gauss(0,.65) for _ in range(3)]
        if old:a+=1.25*sign
        else:a+=c*sign;b+=s*sign
        rows.append(([1.,a,b,z],y))
    require({y for _,y in rows}=={0,1},"ONE_CLASS")
    return rows
def trial(desc,seed):
    replay=data(desc,seed,160,0,True);w=[0.]*4;r=random.Random(seed+11)
    for _ in range(160):w=update(w,grad(w,r.choice(replay)),.07)
    train=data(desc,seed,180,1);new=data(desc,seed,180,2);old=data(desc,seed,180,2,True)
    bnew=assess(w,new);bold=assess(w,old);out={}
    for m in METHODS:
        child,counts,cpu=fit(m,w,train,replay,seed)
        n=assess(child,new);o=assess(child,old)
        gain=n["macro"]-bnew["macro"];ret=o["macro"]-bold["macro"]
        eligible=gain>.02 and ret>=-.08 and min(n["per_class"].values())>=.45
        out[m]={"gain":gain,"retention":ret,"worst_class":min(n["per_class"].values()),"eligible":eligible,
                "gradient_evaluations":sum(counts.values()),"cpu_seconds":cpu,"weights_sha256":digest(child)}
        require(sum(counts.values())==BUDGET,"BUDGET")
    return {"descriptor":list(desc),"seed":seed,"parent_sha256":digest(w),"results":out}
def dist(a,b):return math.sqrt(sum((x-y)**2 for x,y in zip(a,b)))
def forecast(desc,history):
    close=sorted(history,key=lambda h:dist(desc,h["descriptor"]))[:3]
    if dist(desc,close[0]["descriptor"])>.75:return {"selected":None,"reason":"OUT_OF_SUPPORT"}
    pred={}
    for m in METHODS:
        vals=[h["results"][m] for h in close]
        pred[m]={"mean_gain":statistics.mean(x["gain"] for x in vals),"mean_retention":statistics.mean(x["retention"] for x in vals),
                 "eligible_fraction":statistics.mean(x["eligible"] for x in vals)}
    allowed=[m for m in METHODS if pred[m]["eligible_fraction"]>=2/3 and pred[m]["mean_retention"]>=-.08 and pred[m]["mean_gain"]>.02]
    return {"selected":max(allowed,key=lambda m:pred[m]["mean_gain"]) if allowed else None,"predictions":pred,"reason":"NEIGHBOR_ESTIMATE" if allowed else "INSUFFICIENT_ELIGIBLE_NEIGHBORS"}
def utility(obs,m):
    if m is None:return 0.
    x=obs["results"][m]
    return x["gain"] if x["eligible"] else 0.
def evaluate(a):
    # Build training history from actual gradient trials. Seal before held outcomes.
    history=[trial(d,45100+i) for i,d in enumerate(TRAIN)]
    fixed=max(METHODS,key=lambda m:statistics.mean(utility(h,m) for h in history))
    forecasts=[{"regime":reg,"descriptor":list(d),"seed":seed,"forecast":forecast(d,history)}
        for reg,ds,base in (("held",TEST,45200),("shift",SHIFT,45300)) for i,d in enumerate(ds) for seed in [base+i]]
    sealed={"training":history,"fixed":fixed,"forecasts":forecasts,"scope":"synthetic pre-outcome forecasts; same-code holdout, not external SNAP"}
    save(a.out/"forecast_seal.json",sealed)
    results=[]
    for f in forecasts:
        obs=trial(tuple(f["descriptor"]),f["seed"]);selected=f["forecast"]["selected"]
        oracle=max([None]+list(METHODS),key=lambda m:utility(obs,m))
        results.append({**f,"observed":obs,"fixed_method":fixed,"oracle":oracle,"predictive_utility":utility(obs,selected),"fixed_utility":utility(obs,fixed),
          "oracle_utility":utility(obs,oracle),"wrong_admission":selected is not None and not obs["results"][selected]["eligible"],
          "chosen_actual_eligible":None if selected is None else obs["results"][selected]["eligible"]})
    def summarize(reg):
        rr=[x for x in results if x["regime"]==reg]
        return {"tasks":len(rr),"coverage":sum(x["forecast"]["selected"] is not None for x in rr),
            "wrong_admissions":sum(x["wrong_admission"] for x in rr),
            "predictive_mean_utility":statistics.mean(x["predictive_utility"] for x in rr),
            "fixed_mean_utility":statistics.mean(x["fixed_utility"] for x in rr),
            "oracle_mean_utility":statistics.mean(x["oracle_utility"] for x in rr),
            "mean_regret":statistics.mean(x["oracle_utility"]-x["predictive_utility"] for x in rr)}
    # Same quality criterion required before any physical payback claim.
    # No downstream inference savings measured, so no real break-even number.
    def breakeven(train_cpu,saved_cpu):
        if train_cpu is None or saved_cpu is None or saved_cpu<=0:return None
        return math.ceil(train_cpu/saved_cpu)
    require(breakeven(100,3)==34 and breakeven(100,0) is None and breakeven(None,3) is None,"BREAK_EVEN")
    require(forecast((10.,10.,10.),history)["selected"] is None,"OOD")
    require(len({tuple(h["descriptor"]) for h in history}&{tuple(x["descriptor"]) for x in forecasts})==0,"SPLIT")
    return {"training_tasks":len(history),"held_tasks":len(TEST),"shift_tasks":len(SHIFT),"methods":list(METHODS),
       "candidate_fits":(len(history)+len(forecasts))*len(METHODS),"candidate_gradient_evaluations":(len(history)+len(forecasts))*len(METHODS)*BUDGET,
       "seal_sha256":sha((a.out/"forecast_seal.json").read_bytes()),"fixed_method":fixed,
       "metrics":{"held":summarize("held"),"shift":summarize("shift")},"results":results,
       "break_even":{"actual_applications":None,"downstream_saved_cpu_seconds":None,"energy_joules":None,"status":"HOLD_UNMEASURED_DOWNSTREAM_SAVINGS"},
       "scope":"Logistic simulator with engineered descriptors and nearest-neighbor method prediction, not G3 prediction or native TACHYON. Retention tolerance 8 pp. No external independent SNAP. Oracle evaluates all methods diagnostically; predictor forecast frozen first.",
       "production_admission":False}
def main():
    p=argparse.ArgumentParser()
    for k in ("previous","parent","r42","titan","weights","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    custody=restore(a);save(a.out/"custody.json",custody);print("JANUS_R45_CUSTODY "+canon(custody),flush=True)
    pred=evaluate(a);save(a.out/"forecast_report.json",pred)
    print("JANUS_R45_PREDICTIVE "+canon({k:v for k,v in pred.items() if k!="results"}),flush=True)
if __name__=="__main__":main()
