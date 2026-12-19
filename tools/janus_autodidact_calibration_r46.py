#!/usr/bin/env python3
"""R4.6: held task forecast calibration, conservative selection and exploration.
R45 negative receipts are calibration evidence, never reused as new exams."""
import argparse,random,math,statistics,time
from pathlib import Path
from janus_autodidact_method_memory import strict,canon,digest,verify_chain
from janus_autodidact_predictive_r45 import trial,dist,utility,forecast,save,METHODS,BUDGET
from janus_g3_hereditary_custody import require
def predict(desc,hist):
    nn=sorted(hist,key=lambda h:dist(desc,h["descriptor"]))[:5]
    return {"distance":dist(desc,nn[0]["descriptor"]),"methods":{
       m:{"p":(1+sum(h["results"][m]["eligible"] for h in nn))/(2+len(nn)),
          "gain":statistics.mean(h["results"][m]["gain"] for h in nn),
          "retention":statistics.mean(h["results"][m]["retention"] for h in nn),
          "cpu":statistics.mean(h["results"][m]["cpu_seconds"] for h in nn)}
       for m in METHODS}}
def choose(p,t,rad):
    if p["distance"]>rad:return None
    eligible=[m for m,v in p["methods"].items() if v["p"]>=t and v["gain"]>.02 and v["retention"]>=-.08]
    return max(eligible,key=lambda m:(p["methods"][m]["p"]*p["methods"][m]["gain"],-p["methods"][m]["cpu"])) if eligible else None
def scores(rows,t,rad):
    selected=[choose(x["prediction"],t,rad) for x in rows]
    n=sum(m is not None for m in selected)
    bad=sum(m is not None and not x["actual"]["results"][m]["eligible"] for x,m in zip(rows,selected))
    return {"coverage":n,"wrong":bad,"wrong_fraction":bad/n if n else None,
        "utility":statistics.mean(utility(x["actual"],m) for x,m in zip(rows,selected))}
def descriptors(seed,n,shift=False):
    r=random.Random(seed)
    return [(round(r.uniform(.08,.7) if shift else r.uniform(.17,.52),6),
       round(r.choice([-1,1])*r.uniform(.9,1.6) if shift else r.uniform(-.78,.78),6),
       round(r.uniform(.35,2.2) if shift else r.uniform(.78,1.55),6)) for _ in range(n)]
def main():
    p=argparse.ArgumentParser();p.add_argument("--previous",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    old=strict((a.previous/"forecast_seal.json").read_bytes());prior=strict((a.previous/"forecast_report.json").read_bytes())
    require(digest(old)==prior["seal_sha256"] or __import__("hashlib").sha256((a.previous/"forecast_seal.json").read_bytes()).hexdigest()==prior["seal_sha256"],"SEAL")
    journal=[strict(l) for l in (a.previous/"journal.jsonl").read_bytes().splitlines()]
    require(len(journal)==19 and verify_chain(journal)=="1aa7dd46faeeb91279c5fc808c776b45d6b5139d7ce91e949120b64439ed5c4a","JOURNAL")
    hist=old["training"]+[x["observed"] for x in prior["results"]]
    require(len(hist)==22,"HISTORY")
    # Choose one informative calibration task from an unlabelled pool using distance.
    pool=descriptors(4601,32);probe=max(pool,key=lambda d:min(dist(d,h["descriptor"]) for h in hist))
    pre=predict(probe,hist);save(a.out/"exploration_seal.json",{"descriptor":probe,"prediction":pre,"criterion":"maximum nearest-history distance in bounded pool"})
    added=trial(probe,460100);hist.append(added)
    cal=[];start=time.process_time()
    for i,d in enumerate(descriptors(4602,24)):
        pred=predict(d,hist);obs=trial(d,460200+i);cal.append({"prediction":pred,"actual":obs})
    options=[]
    for threshold in (.5,.6,.7,.8,.85,1.01):
        for radius in (.35,.55,.75):
            s=scores(cal,threshold,radius);options.append({"threshold":threshold,"radius":radius,**s})
    admissible=[x for x in options if x["coverage"]>=3 and x["wrong"]==0]
    chosen=max(admissible,key=lambda x:(x["utility"],x["coverage"],x["threshold"],-x["radius"])) if admissible else {"threshold":1.01,"radius":.35,"coverage":0,"wrong":0,"utility":0,"reason":"NO_SAFE_CALIBRATION"}
    fixed=max(METHODS,key=lambda m:statistics.mean(utility(h,m) for h in hist))
    plans=[{"regime":reg,"descriptor":d,"seed":base+i,"prediction":predict(d,hist),"old_prediction":forecast(d,old["training"])}
      for reg,ds,base in (("held",descriptors(4603,24),460300),("shift",descriptors(4604,12,True),460400)) for i,d in enumerate(ds)]
    require(not {tuple(x["descriptor"]) for x in hist+ [x["actual"] for x in cal]}&{tuple(x["descriptor"]) for x in plans},"SPLIT")
    save(a.out/"exam_seal.json",{"policy":chosen,"fixed":fixed,"plans":plans,"history_digest":digest(hist),"calibration_digest":digest(cal)})
    results=[]
    for p in plans:
        obs=trial(tuple(p["descriptor"]),p["seed"]);results.append({**p,"actual":obs})
    metrics={}
    for reg in ("held","shift"):
        rows=[x for x in results if x["regime"]==reg]
        s=scores(rows,chosen["threshold"],chosen["radius"])
        def policy(fn):
            ms=[fn(x) for x in rows]
            return {"coverage":sum(m is not None for m in ms),"wrong":sum(m is not None and not x["actual"]["results"][m]["eligible"] for x,m in zip(rows,ms)),
              "utility":statistics.mean(utility(x["actual"],m) for x,m in zip(rows,ms)),
              "selected_training_cpu_seconds":sum(x["actual"]["results"][m]["cpu_seconds"] for x,m in zip(rows,ms) if m)}
        s["selected_training_cpu_seconds"]=policy(lambda x:choose(x["prediction"],chosen["threshold"],chosen["radius"]))["selected_training_cpu_seconds"]
        brier=statistics.mean((x["prediction"]["methods"][m]["p"]-int(x["actual"]["results"][m]["eligible"]))**2 for x in rows for m in METHODS)
        metrics[reg]={"tasks":len(rows),"calibrated":s,"r45_policy":policy(lambda x:x["old_prediction"]["selected"]),"fixed":policy(lambda x:fixed),"abstain_all":policy(lambda x:None),"brier":brier}
    report={"schema":"janus.autodidact.r46.calibration.v1","history_tasks":len(hist),"new_exploration_tasks":1,"calibration_tasks":len(cal),"held_tasks":36,
      "new_candidate_fits":(1+len(cal)+len(results))*len(METHODS),"new_candidate_gradients":(1+len(cal)+len(results))*len(METHODS)*BUDGET,
      "calibration_policy":chosen,"metrics":metrics,"experiment_cpu_seconds_after_probe":time.process_time()-start,
      "exploration_result":added,"calibration":cal,"results":results,
      "gate":"HOLD" if any(metrics[k]["calibrated"]["wrong"] or not metrics[k]["calibrated"]["coverage"] for k in metrics) else "SYNTHETIC_ONLY",
      "payback":None,"energy_joules":None,"g3_forecast":"HOLD_NO_CROSS_SKILL_G3_EVIDENCE","production_admission":False,
      "limitations":["Engineered descriptors, logistic simulator, fixed same-code held tasks. No external SNAP or native organs.","Threshold selected on 24 calibration tasks; zero errors there is not a statistical safety guarantee. Cost includes selected training only, not measured downstream savings. Exploration heuristic is distance, not proved information gain."]}
    save(a.out/"report.json",report);print("JANUS_R46_CALIBRATION "+canon({k:v for k,v in report.items() if k not in ("calibration","results","exploration_result")}),flush=True)
if __name__=="__main__":main()
