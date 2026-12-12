"""TERMINAL adaptive attention R4.0: learn operational risk, not intellectual value.
Public, bounded metadata only. No dispatch, external AI, or authority changes.
"""
import datetime as dt
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

OWNER="Hawkar-usls"
REG=OWNER+"/janus-meta-registry"
CORE=OWNER+"/Janus-Demiurge"
ROOT=OWNER+"/Janus"
SCHEMA="janus.terminal.adaptive_attention.r40.v1"
FEATURES=["history_failure_probability","last_failure","history_count_scaled","recent_failure_fraction","schedule_event"]
HISTORY_LIMIT=40
MIN_HISTORY=3

def stamp(s):return dt.datetime.fromisoformat(s.replace("Z","+00:00"))
def now():return dt.datetime.now(dt.timezone.utc)
def iso(t):return t.isoformat(timespec="seconds")
def digest(d):return hashlib.sha256(json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
def seal(d):return dict(d,sha256=digest(d))
def verified(d):return isinstance(d,dict) and d.get("sha256")==digest({k:v for k,v in d.items() if k!="sha256"})
def api(path,*args):
    return json.loads(subprocess.check_output(["gh","api",path,*args],timeout=25))
def raw(repo,path,ref):
    return api(f"repos/{repo}/contents/{path}?ref={ref}","-H","Accept: application/vnd.github.raw+json")
def scope(root):
    c=json.loads((root/"agent-observatory/JANUS_CONTOUR_MANIFEST.json").read_text(encoding="utf-8"))
    mh=api(f"repos/{ROOT}/git/ref/heads/main")["object"]["sha"]
    m=raw(ROOT,"organism/JANUS_ORGANISM_v1.json",mh)
    if m.get("schema")!="janus.organism.v1":raise ValueError("MANIFEST")
    names={r["repo"] for r in c["repositories"]}
    names.update(v["repo"] for v in m["members"].values() if v.get("class")!="PRIVATE_GATED" and v.get("repo"))
    if not 1<=len(names)<=60 or any(not re.fullmatch(r"Hawkar-usls/[A-Za-z0-9_.-]+",r) for r in names):raise ValueError("SCOPE")
    return sorted(names,key=str.lower),mh

def slim(repo,r):
    if (r.get("head_branch")!="main" or r.get("run_attempt")!=1 or type(r.get("id")) is not int
        or type(r.get("workflow_id")) is not int or not re.fullmatch(r"[a-f0-9]{40}",str(r.get("head_sha","")))):return None
    path=str(r.get("path","")).split("@")[0]
    if not re.fullmatch(r"\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml",path):return None
    if repo==REG and "terminal-adaptive" in path:return None
    for k in ("created_at","updated_at"):stamp(r[k])
    return {"repo":repo,"id":r["id"],"workflow_id":r["workflow_id"],"path":path,
            "head_sha":r["head_sha"],"created_at":r["created_at"],"updated_at":r["updated_at"],
            "status":r.get("status"),"conclusion":r.get("conclusion"),"event":r.get("event")}

def probe(repo):
    # A public manifest entry alone is not permission to publish private data.
    meta=api("repos/"+repo)
    if meta.get("private") is not False or meta.get("archived") is not False:return [],[],"EXCLUDED"
    base=f"repos/{repo}/actions/runs?branch=main"
    done=api(base+f"&status=completed&per_page={HISTORY_LIMIT}")["workflow_runs"]
    d=api(base+"&status=in_progress&per_page=100")
    hist=[x for r in done if (x:=slim(repo,r)) and x["status"]=="completed" and x["conclusion"] in ("success","failure")]
    active=[x for r in d["workflow_runs"] if (x:=slim(repo,r)) and x["status"]=="in_progress"]
    return hist,active,"PARTIAL_ACTIVE" if d["total_count"]>len(d["workflow_runs"]) else "BOUNDED_HISTORY"

def features(r,history):
    # Only outcomes already completed strictly before the target run was created.
    prior=sorted((x for x in history if x["workflow_id"]==r["workflow_id"] and x["repo"]==r["repo"]
                  and x["id"]!=r["id"] and stamp(x["updated_at"])<stamp(r["created_at"])),
                 key=lambda x:(x["updated_at"],x["id"]))[-12:]
    n=len(prior)
    if n<MIN_HISTORY:return None
    failures=[int(x["conclusion"]=="failure") for x in prior]
    p=(sum(failures)+1)/(n+2)
    return {"x":[p,failures[-1],n/12,sum(failures[-3:])/3,int(r["event"]=="schedule")],
            "baseline_p":p,"prior_run_ids":[x["id"] for x in prior]}
def sigmoid(z):return 1/(1+math.exp(-max(-35,min(35,z))))
def predict(x,w):return sigmoid(w[0]+sum(a*b for a,b in zip(x,w[1:])))
def residual_predict(x,baseline,w):
    # The unchanged empirical probability is the offset; w=0 reproduces it.
    if not 0<baseline<1:raise ValueError("BASELINE_PROBABILITY")
    return sigmoid(math.log(baseline/(1-baseline))+w[0]+sum(a*b for a,b in zip(x,w[1:])))
def residual_fit(train,test):
    w=[0.]*(len(FEATURES)+1)
    if any(abs(residual_predict(r["x"],r["baseline_p"],w)-r["baseline_p"])>1e-12 for r in train+test):
        raise ValueError("ZERO_RESIDUAL_IDENTITY")
    for _ in range(120):
        grad=[0.]*len(w)
        for r in train:
            e=residual_predict(r["x"],r["baseline_p"],w)-r["y"]
            for i,v in enumerate([1.]+r["x"]):grad[i]+=e*v
        for i in range(len(w)):w[i]-=.15*(grad[i]/len(train)+.05*w[i])
    preds=[residual_predict(r["x"],r["baseline_p"],w) for r in test]
    brier=sum((p-r["y"])**2 for p,r in zip(preds,test))/len(test)
    # Minority support is explicit; a good pooled Brier does not imply a safe failure classifier.
    by={}
    for label in (0,1):
        vals=[(p-r["y"])**2 for p,r in zip(preds,test) if r["y"]==label]
        by[str(label)]={"n":len(vals),"brier":sum(vals)/len(vals) if vals else None}
    return {"status":"SHADOW_RESIDUAL_TRAINED","weights":w,"steps":120,"brier":brier,"by_class":by,
            "zero_correction_identity":True,"production_admission":False,
            "label_scope":"WORKFLOW_FAILURE_PROXY_ONLY_NOT_CAUSAL_SILENCE"}
def train(rows):
    # Pooled operational failure target only; never mix Loss from different models.
    rows=sorted(rows,key=lambda r:(r["created_at"],r["id"]))
    if len(rows)<40:return {"status":"HOLD_INSUFFICIENT_HISTORY","train_n":0,"test_n":0,"weights":None,"steps":0}
    cut=stamp(rows[int(.75*len(rows))]["created_at"])
    train=[r for r in rows if stamp(r["updated_at"])<cut]
    test=[r for r in rows if stamp(r["created_at"])>=cut]
    if len(train)<30 or len(test)<10 or {r["y"] for r in train}!={0,1}:
        return {"status":"HOLD_TEMPORAL_SPLIT","train_n":len(train),"test_n":len(test),"weights":None,"steps":0}
    w=[0.]*(len(FEATURES)+1)
    def objective():
        return sum(-r["y"]*math.log(predict(r["x"],w))-(1-r["y"])*math.log1p(-predict(r["x"],w)) for r in train)/len(train)+.025*sum(v*v for v in w[1:])
    before=objective()
    for _ in range(120):
        grad=[0.]*len(w)
        for r in train:
            e=predict(r["x"],w)-r["y"]
            for i,v in enumerate([1.]+r["x"]):grad[i]+=e*v
        for i in range(len(w)):w[i]-=.15*(grad[i]/len(train)+(.05*w[i] if i else 0))
    b=sum((r["baseline_p"]-r["y"])**2 for r in test)/len(test)
    s=sum((predict(r["x"],w)-r["y"])**2 for r in test)/len(test)
    return {"status":"SHADOW_TRAINED","weights":w,"steps":120,"train_n":len(train),"test_n":len(test),
            "train_failures":sum(r["y"] for r in train),"test_failures":sum(r["y"] for r in test),
            "cutoff_utc":iso(cut),"initial_objective":before,"final_objective":objective(),
            "baseline_brier":b,"shadow_brier":s,"train_ids":[r["id"] for r in train],"test_ids":[r["id"] for r in test],
            "production_admission":False,"residual":residual_fit(train,test)}

def prior_feedback(root,cutoff):
    """Reopen prior durable packet; score only subsequent terminal outcomes.
    A run update timestamp is a proxy; not independent scientific attestation.
    """
    p=root/"data/terminal-adaptive-attention/r40/latest.json"
    if not p.exists():return {"status":"FIRST_PACKET","rows":[],"pending":[]}
    d=json.loads(p.read_text(encoding="utf-8"))
    if not verified(d) or d.get("schema")!=SCHEMA:raise ValueError("PREVIOUS_PACKET")
    prior=api(f"repos/{REG}/actions/runs/{d['registry_run']}")
    if prior.get("status")!="completed" or prior.get("conclusion")!="success" or str(prior.get("run_attempt"))!=d["registry_attempt"]:
        return {"status":"HOLD_PREVIOUS_RUN","rows":[],"pending":d.get("attention_candidates",[])}
    frozen=stamp(prior["updated_at"])
    candidates=d.get("attention_candidates",[])+d.get("feedback",{}).get("pending",[])
    rows=[];pending=[];seen=set();gaps=[]
    for r in candidates[:100]:
        k=(r["repo"],r["id"])
        if k in seen:continue
        seen.add(k)
        try:
            a=api(f"repos/{r['repo']}/actions/runs/{r['id']}")
            if a.get("head_sha")!=r["head_sha"] or a.get("run_attempt")!=1 or a.get("workflow_id")!=r["workflow_id"]:continue
            since=stamp(r.get("frozen_after_utc") or iso(frozen))
            if a.get("status")!="completed":
                if (cutoff-since).total_seconds()<86400:pending.append(dict(r,frozen_after_utc=iso(since)))
                continue
            if a.get("conclusion") not in ("success","failure") or not since<stamp(a["updated_at"])<cutoff:continue
            # Require actual completed job timestamps after the sealed observation;
            # not merely an updated workflow timestamp.
            jobs=api(f"repos/{r['repo']}/actions/runs/{r['id']}/attempts/1/jobs?per_page=100")
            if jobs["total_count"]>len(jobs["jobs"]):continue
            ends=[stamp(j["completed_at"]) for j in jobs["jobs"] if j.get("completed_at")]
            if not ends or max(ends)<=since:continue
            y=int(a["conclusion"]=="failure")
            rows.append({"repo":r["repo"],"id":r["id"],"head_sha":r["head_sha"],"actual_failure":y,
                "baseline_p":r["baseline_p"],"shadow_p":r["shadow_p"],"baseline_brier":(r["baseline_p"]-y)**2,
                "shadow_brier":(r["shadow_p"]-y)**2 if r["shadow_p"] is not None else None,
                "residual_p":r.get("residual_p"),"residual_brier":(r["residual_p"]-y)**2 if r.get("residual_p") is not None else None,
                "frozen_after_utc":iso(since),"last_job_completed_utc":iso(max(ends))})
        except Exception:gaps.append({"repo":r["repo"],"id":r["id"]})
    return {"status":"PLATFORM_READBACK_NOT_EGO_ATTESTED","previous_packet_sha256":d["sha256"],"rows":rows,"pending":pending,"gaps":gaps}


def causal_observation():
    """Separate measured pin drift, completed step outcomes and missing evidence.
    Never derive a cause label from a successful workflow alone.
    """
    result={"status":"HOLD_NO_ATTESTED_SEMANTIC_LABELS","observed_utc":iso(now()),
            "source_sha":None,"pins":[],"native":None,"gaps":[],
            "intentional_abstention":None,"missed_learning_opportunity":None,"authority":False}
    try:
        head=api(f"repos/{CORE}/git/ref/heads/main")["object"]["sha"]
        result["source_sha"]=head
        policy=raw(CORE,"demiurge/JANUS_CONDUCTOR_POLICY.json",head)
        pins=policy["workflow_blob_pins"]
        if set(pins)!=set(policy["startup_sequence"]) or len(pins)>16:raise ValueError("PIN_SCOPE")
        for name,expected in pins.items():
            if not re.fullmatch(r"[A-Za-z0-9_.-]+\.yml",name) or not re.fullmatch(r"[0-9a-f]{40}",expected):raise ValueError("PIN_FORMAT")
            try:
                obj=api(f"repos/{CORE}/contents/.github/workflows/{name}?ref={head}")
                actual=obj["sha"]
                if not re.fullmatch(r"[0-9a-f]{40}",actual):raise ValueError("BLOB")
                result["pins"].append({"workflow":name,"expected":expected,"actual":actual,
                                       "status":"MATCH" if actual==expected else "PIN_DRIFT"})
            except Exception:result["gaps"].append("WORKFLOW:"+name)
    except Exception:result["gaps"].append("POLICY_READ")
    try:
        runs=api(f"repos/{CORE}/actions/workflows/janus-native-model.yml/runs?branch=main&status=completed&per_page=5")["workflow_runs"]
        r=next(x for x in runs if x.get("head_branch")=="main" and x.get("run_attempt")==1)
        jobs=api(f"repos/{CORE}/actions/runs/{r['id']}/attempts/1/jobs?per_page=100")
        if jobs["total_count"]>len(jobs["jobs"]):raise ValueError("JOB_PAGE")
        job=next(j for j in jobs["jobs"] if j["name"]=="native")
        steps={s["name"]:s["conclusion"] for s in job["steps"]}
        row={"run":r["id"],"head_sha":r["head_sha"],"completed_utc":r["updated_at"],"conclusion":r["conclusion"],
             "job":job["id"],"admission_step":steps.get("R3.11E guard automatic method budget"),
             "train_step":steps.get("Train native candidate"),"state":"UNKNOWN","witness_sha256":None}
        if row["train_step"]=="success":row["state"]="TRAIN_STEP_SUCCESS_UPDATES_UNVERIFIED"
        elif row["train_step"]=="failure":row["state"]="TRAIN_STEP_FAILURE"
        elif row["train_step"]=="skipped":row["state"]="SKIPPED_CAUSE_UNKNOWN"
        if row["train_step"]=="skipped" and result["source_sha"]:
            try:
                base=f"janus_model/state/counterfactual-r311i/observations/{r['id']}/1/"
                a=raw(CORE,base+"method-admission.json",result["source_sha"])
                w=raw(CORE,base+"anticipatory-execution.json",result["source_sha"])
                if (verified(a) and verified(w) and a["schema"]=="janus.phylogenesis.r311e.admission"
                    and w["schema"]=="janus.anticipatory_plasticity.r311h.execution.v1"
                    and a["run"]==w["run"]==str(r["id"]) and a["attempt"]==w["attempt"]=="1"
                    and w["admission_sha256"]==a["sha256"] and w["parent"]==a["parent"]
                    and a["promotion_authority"] is False and w["authority"] is False
                    and a["allow_training"] is False and w["allow_training"] is False
                    and w["native_training_step_outcome"]=="skipped" and w["observed_native_candidate_updates"]==0
                    and w["status"]=="HOLD_ENFORCED"):
                    row.update(state="ATTESTED_POLICY_ABSTENTION",witness_sha256=w["sha256"],reason=a["reason"],observed_candidate_updates=0)
                    result["intentional_abstention"]=True
                else:result["gaps"].append("NATIVE_WITNESS_BINDING")
            except Exception:result["gaps"].append("NATIVE_WITNESS_UNAVAILABLE")
        result["native"]=row
    except Exception:result["gaps"].append("NATIVE_RUN_READ")
    return result

# R5.3: learn only from causally witnessed native outcomes, never from a missing label.
CAUSAL_CLASSES=("FAILURE","ABSTENTION","MISSED_OPPORTUNITY")
def causal_attention_r53(cutoff):
    result={"schema":"janus.terminal.causal_attention.r53.v1","authority":False,
            "production_admission":False,"steps":0,"rows":[],"gaps":[],"fit":None,
            "scope":"native workflow; FAILURE means observed native train step failure, not inferred root cause; ABSTENTION means enforced policy, not optimality; no qualified counterfactual intake yet",
            "missed_opportunity_contract":{"requires":["sealed prior HOLD","same parent and corpus","actual isolated alternative training","original MAAT and independent EGO pass","measured net benefit"],"status":"HOLD_NO_INDEPENDENT_MATCHED_COUNTERFACTUAL_INTAKE"}}
    try:
        head=api(f"repos/{CORE}/git/ref/heads/main")["object"]["sha"]
        result["source_sha"]=head
        runs=api(f"repos/{CORE}/actions/workflows/janus-native-model.yml/runs?branch=main&status=completed&per_page=40")["workflow_runs"]
        runs=[r for v in runs if (r:=slim(CORE,v)) and stamp(r["updated_at"])<cutoff]
    except Exception:
        result["status"]="HOLD_SOURCE_UNAVAILABLE";return seal(result)
    def inspect(r):
        row={"id":r["id"],"head_sha":r["head_sha"],"created_at":r["created_at"],"updated_at":r["updated_at"],
             "event":r["event"],"state":"UNKNOWN","label":None,"witness":None,"features":None}
        try:
            jobs=api(f"repos/{CORE}/actions/runs/{r['id']}/attempts/1/jobs?per_page=100")
            if jobs["total_count"]>len(jobs["jobs"]):raise ValueError("JOB_PAGE")
            j=next(j for j in jobs["jobs"] if j["name"]=="native")
            steps={s["name"]:s["conclusion"] for s in j["steps"]}
            row.update(job=j["id"],train_step=steps.get("Train native candidate"))
            if row["train_step"]=="failure":
                row.update(state="FAILURE",label="FAILURE",evidence="PLATFORM_NATIVE_STEP_FAILURE")
            elif row["train_step"]=="success":
                row.update(state="TRAIN_STEP_SUCCESS_OUTSIDE_TARGET",evidence="PLATFORM_NATIVE_STEP_SUCCESS")
            elif row["train_step"]=="skipped":
                base=f"janus_model/state/counterfactual-r311i/observations/{r['id']}/1/"
                a=raw(CORE,base+"method-admission.json",head);w=raw(CORE,base+"anticipatory-execution.json",head)
                if not (verified(a) and verified(w) and a["schema"]=="janus.phylogenesis.r311e.admission"
                    and w["schema"]=="janus.anticipatory_plasticity.r311h.execution.v1"
                    and a["run"]==w["run"]==str(r["id"]) and a["attempt"]==w["attempt"]=="1"
                    and w["admission_sha256"]==a["sha256"] and w["parent"]==a["parent"]
                    and w["plan_sha256"]==a["plan_sha256"] and a["promotion_authority"] is False
                    and w["authority"] is False and a["allow_training"] is False and w["allow_training"] is False
                    and w["native_training_step_outcome"]=="skipped" and w["observed_native_candidate_updates"]==0
                    and w["status"]=="HOLD_ENFORCED"):raise ValueError("WITNESS_BINDING")
                row.update(state="ABSTENTION",label="ABSTENTION",witness=w["sha256"],admission=a["sha256"],
                           parent=a["parent"],reason=a["reason"],evidence="SEALED_POLICY_EXECUTION")
            else:row["gap"]="NO_NATIVE_STEP_OUTCOME"
        except Exception:row["gap"]="MISSING_OR_INVALID_EVIDENCE"
        return row
    # Receipt reads are bounded; labels are read back from the current immutable core head.
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows=list(pool.map(inspect,runs))
    # Use only platform completion history before target creation, not present-day witness availability.
    # Restrict predictions to the conditional population of these observed target classes.
    for row,r in zip(rows,runs):
        f=features(r,[v for v in runs if v["conclusion"] in ("success","failure")])
        if f:row["features"]=f
    rows.sort(key=lambda x:(x["created_at"],x["id"]))
    result["rows"]=rows
    result["counts"]={k:sum(r["state"]==k for r in rows) for k in (*CAUSAL_CLASSES,"UNKNOWN","TRAIN_STEP_SUCCESS_OUTSIDE_TARGET")}
    result["research_requests"]=[{"run":r["id"],"question":"Which sealed admission and execution witness explains the skipped native training step?","status":"OPEN_EVIDENCE_REQUEST"} for r in rows if r["state"]=="UNKNOWN" and r.get("train_step")=="skipped"]
    result["gaps"]=[{"run":r["id"],"gap":r["gap"]} for r in rows if "gap" in r]
    known=[r for r in rows if r["label"] in CAUSAL_CLASSES and r["features"] is not None]
    if len(known)<12:
        result.update(status="HOLD_INSUFFICIENT_CAUSAL_LABELS",eligible_rows=len(known));return seal(result)
    cut=stamp(known[int(.75*len(known))]["created_at"])
    tr=[r for r in known if stamp(r["updated_at"])<cut]
    te=[r for r in known if stamp(r["created_at"])>=cut]
    def counts(rs):return [sum(r["label"]==k for r in rs) for k in CAUSAL_CLASSES]
    a,b=counts(tr),counts(te)
    result["split"]={"cutoff":iso(cut),"train_support":a,"test_support":b,"classes":list(CAUSAL_CLASSES)}
    # An absent class cannot be learned by treating unknown or safe HOLD as a negative example.
    if min(a)<3 or min(b)<2:
        result["status"]="HOLD_CLASS_SUPPORT";return seal(result)
    prior=[(v+1)/(len(tr)+len(a)) for v in a]
    w=[[0.]*(len(FEATURES)+1) for _ in a]
    def pred(r):
        x=[1.]+r["features"]["x"]
        z=[math.log(p)+sum(v*q for v,q in zip(x,ww)) for p,ww in zip(prior,w)]
        z=[math.exp(v-max(z)) for v in z];return [v/sum(z) for v in z]
    if any(max(abs(x-y) for x,y in zip(pred(r),prior))>1e-12 for r in tr):raise ValueError("R53_ZERO_IDENTITY")
    for _ in range(120):
        grad=[[0.]*len(w[0]) for _ in w]
        for r in tr:
            x=[1.]+r["features"]["x"];p=pred(r);y=CAUSAL_CLASSES.index(r["label"])
            for k in range(len(w)):
                for i,v in enumerate(x):grad[k][i]+=(p[k]-int(k==y))*v
        for k in range(len(w)):
            for i in range(len(w[k])):w[k][i]-=.1*(grad[k][i]/len(tr)+.05*w[k][i])
    def metric(rs,fn):
        vals=[sum((p-int(k==CAUSAL_CLASSES.index(r["label"])))**2 for k,p in enumerate(fn(r))) for r in rs]
        return {"brier":sum(vals)/len(vals),"by_class":{k:sum(v for r,v in zip(rs,vals) if r["label"]==k)/sum(r["label"]==k for r in rs) for k in CAUSAL_CLASSES}}
    result.update(status="SHADOW_TRAINED_NO_ADMISSION",steps=120,fit={"weights":w,"prior":prior,"train_ids":[r["id"] for r in tr],"test_ids":[r["id"] for r in te],"baseline":metric(te,lambda r:prior),"residual":metric(te,pred)})
    return seal(result)

def collect(root):
    cutoff=now();feedback=prior_feedback(root,cutoff);names,mh=scope(root);history=[];active=[];coverage={}
    def safe(repo):
        try:return repo,probe(repo)
        except Exception:return repo,([],[],"UNKNOWN")
    with ThreadPoolExecutor(max_workers=6) as pool:
        for repo,(h,a,status) in pool.map(safe,names):
            history.extend(h);active.extend(a);coverage[repo]=status
    history=[r for r in history if stamp(r["updated_at"])<cutoff]
    byrepo=defaultdict(list)
    for r in history:byrepo[r["repo"]].append(r)
    samples=[]
    for r in history:
        f=features(r,byrepo[r["repo"]])
        if f:samples.append(dict(r,**f,y=int(r["conclusion"]=="failure")))
    fit=train(samples)
    points=[]
    for r in active:
        f=features(r,byrepo[r["repo"]])
        if not f:continue
        points.append(dict(r,**f,shadow_p=predict(f["x"],fit["weights"]) if fit["weights"] is not None else None,
            residual_p=residual_predict(f["x"],f["baseline_p"],fit["residual"]["weights"]) if fit.get("residual") else None))
    points.sort(key=lambda r:(-r["baseline_p"],r["repo"],r["id"]))
    # Failures always visible independently of the model.
    critical=sorted([r for r in history if r["conclusion"]=="failure"],key=lambda r:r["updated_at"],reverse=True)
    critical=[r for r in critical if (cutoff-stamp(r["updated_at"])).total_seconds()<=7200]
    native=None
    try:
        head=api(f"repos/{CORE}/git/ref/heads/main")["object"]["sha"]
        s=raw(CORE,"janus_model/state/JANUS_MODEL_STATE.json",head)
        h=s["history"][-1]
        native={"source_sha":head,"attempts":s["attempt_count"],"promotions":s["promotion_count"],"rejections":s["rejection_count"],
                "last_run":h["run_id"],"status":h["status"],"anchor_incumbent":h.get("incumbent_anchor_eval_loss"),"anchor_candidate":h.get("candidate_anchor_eval_loss")}
    except Exception:pass
    return seal({"schema":SCHEMA,"observed_before_utc":iso(cutoff),"finished_utc":iso(now()),
        "registry_run":os.environ["GITHUB_RUN_ID"],"registry_attempt":os.environ["GITHUB_RUN_ATTEMPT"],
        "terminal_source_sha":os.environ["TERMINAL_SOURCE_SHA"],"manifest_sha":mh,"coverage":coverage,
        "features":FEATURES,"training_samples":samples,"source_history":history,"fit":fit,
        "attention_candidates":points,"mandatory_recent_failures":critical,"native_training":native,
        "feedback":feedback,"active_without_features":len(active)-len(points),"production_admission":False,"authority_delta":0,
        "gs_delta":0,"label_scope":"WORKFLOW_FAILURE_PROXY_NOT_INTELLECTUAL_VALUE",
        "causal_attention_r53":causal_attention_r53(cutoff),
        "causal_silence":dict(causal_observation(),observed_workflow_failures=len(critical),unknown_repository_reads=sum(v=="UNKNOWN" for v in coverage.values()))})
def main():
    root=Path(sys.argv[1]);d=collect(root)
    dest=root/"data"/"terminal-adaptive-attention"/"r40";dest.mkdir(parents=True,exist_ok=True)
    file=dest/(d["registry_run"]+"-"+d["registry_attempt"]+".json")
    if file.exists():raise ValueError("REPLAY")
    raw=json.dumps(d,sort_keys=True,allow_nan=False,separators=(",",":"))+"\n"
    if len(raw.encode())>2_000_000:raise ValueError("PACKET_BOUND")
    file.write_text(raw,encoding="utf-8")
    (dest/"latest.json").write_text(raw,encoding="utf-8")
    print("TERMINAL_R40",json.dumps({"sha":d["sha256"],"coverage":d["coverage"],"samples":len(d["training_samples"]),
         "fit":{k:v for k,v in d["fit"].items() if k not in ("train_ids","test_ids")},"attention":len(d["attention_candidates"]),
         "critical":len(d["mandatory_recent_failures"]),"feedback_rows":len(d["feedback"]["rows"]),"native":d["native_training"],"causal_silence":d["causal_silence"]}))
if __name__=="__main__":main()
