#!/usr/bin/env python3
"""KLGJ-derived AUTODIDACT measurement journal, not a training authority.
Pinned archival records -> append-only hash-linked events and recomputable views.
No claims of resource savings without comparable downstream measurements."""
import argparse,hashlib,json,math,statistics,unittest
from pathlib import Path
SCHEMA="janus.autodidact.method_gain_journal.v1"
PINS={
 "r1":{"commit":"a549856a212ac9f0036d7e2ec6dfa130e422d6b9","path":"data/JANUS-G3-JSON-PLASTICITY-R1-RESULT-20261204.json","blob":"b7f61051e0dfaa79eabd0d7330ac43fa4a457863"},
 "r3":{"commit":"0ce76c8a0b99b6a313a4799f8847a652aec0a32d","path":"data/JANUS-AUTODIDACT-R4-AND-G3-SEMANTIC-R3-RESULT-20261204.json","blob":"cbba402567c8cfcd79e4e86eb9fb36d7565ad751"}
}
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)
def digest(x):return hashlib.sha256(canon(x).encode()).hexdigest()
def gitblob(b):return hashlib.sha1(("blob %d"%len(b)).encode()+b"\0"+b).hexdigest()
def unique(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise ValueError("duplicate key")
        d[k]=v
    return d
def strict(b):
    return json.loads(b,object_pairs_hook=unique,parse_constant=lambda _:(_ for _ in ()).throw(ValueError("nonfinite")))
def load_pinned(path,pin):
    b=path.read_bytes()
    if len(b)>8_000_000 or gitblob(b)!=pin["blob"]:raise ValueError("source pin mismatch")
    return strict(b)
def validate_score(v):
    if not isinstance(v,dict) or type(v.get("correct")) is not int or type(v.get("total")) is not int or not 0<=v["correct"]<=v["total"] or v["total"]==0:raise ValueError("invalid score")
    return v["correct"]/v["total"]
def paired_metrics(base,cur):
    if set(base)!=set(cur):raise ValueError("class set mismatch")
    result={}
    for k,b in sorted(base.items()):
        c=cur[k]
        if b["total"]!=c["total"]:raise ValueError("denominator mismatch")
        v=validate_score(c)-validate_score(b)
        result[k]={"before":b,"after":c,"delta":v}
    return result
def event_key(e):
    return digest([e["source"]["blob"],e["run"],e["scope"],e["method"],e["skill"]])
def validate_event(e):
    for k in ("source","run","scope","method","skill","model_family","parent","candidate","measurements","cost","decision"):
        if k not in e:raise ValueError("missing "+k)
    if e["decision"] not in ("HOLD","SHADOW_CONFIRMED","DEVELOPMENT_ONLY","NOT_SELECTED"):raise ValueError("authority")
    for k in ("wall_seconds","cpu_seconds","input_tokens","gradient_evaluations","optimizer_updates","energy_joules","peak_rss_bytes","downstream_saved_cpu_seconds"):
        v=e["cost"].get(k)
        if v is not None and (type(v) not in (int,float) or not math.isfinite(v) or v<0):raise ValueError("invalid cost "+k)
    if not isinstance(e["source"],dict) or len(e["source"].get("blob",""))!=40:raise ValueError("source blob")
def verify_chain(rows):
    prev=None;keys=set()
    for i,e in enumerate(rows):
        validate_event(e)
        body={k:v for k,v in e.items() if k!="event_sha256"}
        if e.get("sequence")!=i+1 or e.get("previous_sha256")!=prev or digest(body)!=e.get("event_sha256"):raise ValueError("chain mismatch")
        key=event_key(e)
        if key in keys or e.get("event_key")!=key:raise ValueError("duplicate or identity mismatch")
        keys.add(key);prev=e["event_sha256"]
    return prev
def append(rows,raw):
    verify_chain(rows);validate_event(raw)
    key=event_key(raw)
    prior=next((e for e in rows if e["event_key"]==key),None)
    if prior is not None:
        old={k:v for k,v in prior.items() if k not in ("schema","sequence","previous_sha256","event_key","event_sha256")}
        if canon(old)!=canon(raw):raise ValueError("conflicting replay")
        return rows,False
    e=dict(raw,schema=SCHEMA,sequence=len(rows)+1,previous_sha256=rows[-1]["event_sha256"] if rows else None,event_key=key)
    e["event_sha256"]=digest(e)
    return rows+[e],True
def costs(**kw):
    out=dict.fromkeys(("wall_seconds","cpu_seconds","input_tokens","gradient_evaluations","optimizer_updates","energy_joules","peak_rss_bytes","downstream_saved_cpu_seconds"))
    out.update(kw);return out
def g3_events(report,source,run,method,scope,base,candidate,decision,steps,wall):
    # Derive only within each actual same-test pair, never pool R1 and R3.
    changes=paired_metrics(base,candidate)
    return {"source":source,"run":str(run),"scope":scope,"method":method,"skill":"typed_json_and_retention","model_family":"G3_1.5B_LoRA",
            "parent":report["parent_sha256"],"candidate":report["child_sha256"],"measurements":{"class_deltas":changes,"evaluation_scope":report["scope"]},
            "cost":costs(wall_seconds=wall,gradient_evaluations=steps,optimizer_updates=steps),
            "cost_scope":"R1 training only; R3 training including development; not matched total run cost",
            "decision":decision,"decision_reason":"semantic admission HOLD; archived gate not evidence of general understanding"}
def mean_macro(rows,field):
    return statistics.mean(x[field]["macro"] for x in rows)
def seed(r1,r3):
    a=r1["actual_report"];b=r3["g3"]["actual_report"];t=r3["autodidact"]["actual_report"]
    assert r1["run"]==47377341109 and r3["g3"]["run"]==47383879195 and r3["autodidact"]["run"]==47389087127
    assert a["metrics"]["candidate"]["typed_lookup"]["correct"]==0 and b["semantic_research_gate"] is False
    out=[g3_events(a,PINS["r1"],r1["run"],"R1_STRATIFIED_SFT_REPLAY","r1_original_held",a["metrics"]["parent"],a["metrics"]["candidate"],"HOLD",a["training_steps"],a["training_seconds"]),
         g3_events(b,PINS["r3"],r3["g3"]["run"],"R3_PAIRED_POSITIVE_REPLAY","r3_paired_plus_original",b["metrics"]["parent"],b["metrics"]["candidate"],"HOLD",b["training_steps"],b["training_seconds_including_dev"])]
    for skill in t["results"]:
        d=skill["development_decision"];selected=d["selected"]
        for m,v in sorted(d["details"].items()):
            ev={"source":PINS["r3"],"run":str(r3["autodidact"]["run"]),"scope":"synthetic_development_3_seeds","method":m,"skill":skill["skill"],
                "model_family":"LOGISTIC_4_PARAMETERS","parent":None,"candidate":None,
                "measurements":{"development":v,"selected":m==selected},
                "cost":costs(gradient_evaluations=t["gradient_budget_per_arm"]*len(t["seeds"])),
                "cost_scope":"3 candidate fits; CPU timings not in archived report",
                "decision":"DEVELOPMENT_ONLY" if m==selected else "NOT_SELECTED","decision_reason":"fixed development gate"}
            out.append(ev)
        if selected:
            before=skill["test_parent"];after=skill["test_selected"]
            out.append({"source":PINS["r3"],"run":str(r3["autodidact"]["run"]),"scope":"synthetic_final_selected_only","method":selected,
                 "skill":skill["skill"],"model_family":"LOGISTIC_4_PARAMETERS","parent":None,"candidate":None,
                 "measurements":{"new_before":mean_macro(before,"new"),"new_after":mean_macro(after,"new"),"old_before":mean_macro(before,"old"),"old_after":mean_macro(after,"old"),"checks":skill["final"]["checks"]},
                 "cost":costs(),"cost_scope":"Final evaluation cost unavailable; training already counted in development receipt",
                 "decision":"SHADOW_CONFIRMED" if skill["final"]["admitted"] else "HOLD","decision_reason":"Synthetic-only final test; no G3 admission"})
    return out
def import_r42(path,pin):
    # Only archived reports pinned by explicit operator-provided blob, not
    # candidate-generated instructions or an automatically discovered latest file.
    d=load_pinned(path,pin);r=d["actual_report"]
    if r["schema"]!="janus.autodidact.g3_method_competition.r42":raise ValueError("unsupported report")
    if r["gradient_budget_per_arm"]!=32 or len(r["arms"])!=4 or {x["arm"] for x in r["arms"]}!={"skew_sft","balanced_sft","balanced_replay","gradient_projection"}:raise ValueError("protocol mismatch")
    if r["parent_unchanged"] is not True or r["base_unchanged"] is not True or r["production_admission"] is not False:raise ValueError("integrity/authority")
    out=[]
    base={}
    for x in r["baseline_dev"]:
        v=base.setdefault(x["kind"],{"correct":0,"total":0});v["correct"]+=int(x["correct"]);v["total"]+=1
    for arm in r["arms"]:
        if arm["gradient_evaluations"]!=32:raise ValueError("budget")
        out.append({"source":pin,"run":str(d["run"]),"scope":"r42_development","method":arm["arm"],"skill":"semantic_json_format_transfer",
           "model_family":"G3_1.5B_LoRA","parent":r["parent_sha256"],"candidate":arm["adapter_sha256"],
           "measurements":{"class_deltas":paired_metrics(base,arm["metrics"]),"projection_count":arm["projection_count"],"gradient_counts":arm["gradient_counts"],"eligible":arm["eligible"]},
           "cost":costs(wall_seconds=arm["train_wall_seconds"],cpu_seconds=arm["train_cpu_seconds"],input_tokens=arm["input_tokens"],gradient_evaluations=arm["gradient_evaluations"],optimizer_updates=arm["updates"]),
           "cost_scope":"training only; no downstream savings measured","decision":"DEVELOPMENT_ONLY" if r["selected"]==arm["arm"] else "NOT_SELECTED","decision_reason":"development comparison, never production admission"})
    if r["selected"] and "metrics" in r["final"]:
        f=r["final"];arm=next(x for x in r["arms"] if x["arm"]==r["selected"])
        out.append({"source":pin,"run":str(d["run"]),"scope":"r42_final_selected_only","method":r["selected"],"skill":"semantic_json_format_transfer",
            "model_family":"G3_1.5B_LoRA","parent":r["parent_sha256"],"candidate":arm["adapter_sha256"],
            "measurements":{"class_deltas":paired_metrics(f["metrics"]["parent"],f["metrics"]["selected"]),"checks":f["checks"]},
            "cost":costs(),"cost_scope":"final evaluation cost unknown; training already counted","decision":"SHADOW_CONFIRMED" if f["admitted"] else "HOLD",
            "decision_reason":"research gate only; no native admission"})
    return out
def summary(rows):
    head=verify_chain(rows)
    # Scope/model family separation; no sum across units or different workloads.
    scopes={}
    for e in rows:
        k=e["model_family"]+"|"+e["scope"]
        s=scopes.setdefault(k,{"events":0,"gradient_evaluations_observed":0,"gradient_evaluation_missing":0,"decisions":{}})
        s["events"]+=1
        v=e["cost"]["gradient_evaluations"]
        if v is None:s["gradient_evaluation_missing"]+=1
        else:s["gradient_evaluations_observed"]+=v
        d=e["decision"];s["decisions"][d]=s["decisions"].get(d,0)+1
    return {"events":len(rows),"head_sha256":head,"scopes":scopes,"plateau":{"status":"INSUFFICIENT_MATCHED_LONGITUDINAL_HISTORY","minimum_checkpoints":6},
       "amortization":{"status":"HOLD_NO_COMPARABLE_DOWNSTREAM_SAVINGS","net_cpu_seconds":None,"energy_joules":None},
       "production_admission":False,"authority_delta":0}
def main():
    p=argparse.ArgumentParser();p.add_argument("--r1",type=Path,required=True);p.add_argument("--r3",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--existing",type=Path);p.add_argument("--r42",type=Path);p.add_argument("--r42-blob")
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    rows=[strict(l) for l in a.existing.read_bytes().splitlines()] if a.existing else []
    verify_chain(rows);initial=len(rows)
    raw=seed(load_pinned(a.r1,PINS["r1"]),load_pinned(a.r3,PINS["r3"]))
    if a.r42:
        if not a.r42_blob:raise ValueError("explicit source blob required")
        raw+=import_r42(a.r42,{"blob":a.r42_blob,"path":"operator_pinned_archived_r42"})
    for e in raw:rows,_=append(rows,e)
    # Replay must be idempotent.
    for e in raw:rows,added=append(rows,e);assert not added
    report=summary(rows);report["added"]=len(rows)-initial;report["source_pins"]=PINS
    (a.out/"journal.jsonl").write_text("".join(canon(x)+"\n" for x in rows),encoding="utf-8")
    (a.out/"summary.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print("JANUS_METHOD_MEMORY_REPORT "+canon(report),flush=True)
if __name__=="__main__":main()
