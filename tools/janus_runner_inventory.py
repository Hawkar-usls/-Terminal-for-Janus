"""Read-only distributed Actions inventory, built on existing JANUS topology.
Running job != physical machine != neural activity. No job is started by observer.
"""
import concurrent.futures as cf
import datetime as dt
import json
import hashlib
import io
import math
import subprocess
import zipfile
import os
from pathlib import Path
import tempfile
import re
import threading
import time

OWNER="Hawkar-usls"
REGISTRY=OWNER+"/janus-meta-registry"
CORE=OWNER+"/Janus-Demiurge"
SCHEMA="janus.terminal.runner_inventory.v1"
MAX_PAGES=10
MAX_RUNS=300
MAX_JOBS=300


def pages(api,url,key,limit):
    found={}
    for page in range(1,MAX_PAGES+1):
        d=api(url+("&" if "?" in url else "?")+f"per_page=100&page={page}")
        rows=d[key]
        for r in rows:
            found[r["id"]]=r
        if len(found)>limit:
            return list(found.values())[:limit],False
        if len(rows)<100:
            return list(found.values()),d["total_count"]<=len(found)
    return list(found.values()),False



def valid_resources(r):
    if not isinstance(r,dict) or r.get("scope")!="LINUX_RUNNER_VM_NOT_PHYSICAL_HOST":
        return False
    cpu,total,avail=r.get("cpu_busy_percent"),r.get("memory_total_kib"),r.get("memory_available_kib")
    return (type(cpu) in (int,float) and math.isfinite(cpu) and 0<=cpu<=100
            and type(total) is int and type(avail) is int and 0<=avail<=total and total>0
            and type(r.get("logical_cpu_count")) is int and r["logical_cpu_count"]>0)


def artifact_witness(api,repo,run,attempt,head,slot,phase):
    name=f"terminal-resource-{run}-{attempt}-{slot}-{phase}"
    result=api(f"repos/{repo}/actions/runs/{run}/artifacts?name={name}&per_page=10")
    rows=[a for a in result["artifacts"] if a.get("name")==name and not a.get("expired")]
    if len(rows)!=1:
        return None
    a=rows[0]
    if type(a.get("size_in_bytes")) is not int or not 0<a["size_in_bytes"]<=16384:
        return None
    p=subprocess.run(["gh","api","--method","GET",f"repos/{repo}/actions/artifacts/{a['id']}/zip"],
                     capture_output=True,timeout=20)
    if p.returncode or len(p.stdout)>16384:
        return None
    digest=a.get("digest")
    if digest and digest!="sha256:"+hashlib.sha256(p.stdout).hexdigest():
        return None
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        files=z.infolist()
        if len(files)!=1 or files[0].filename!=f"terminal-resource-{slot}-{phase}.json" or files[0].file_size>4096:
            return None
        r=json.loads(z.read(files[0]))
    sealed=r.get("sha256")
    actual=hashlib.sha256(json.dumps({k:v for k,v in r.items() if k!="sha256"},sort_keys=True,
                                    separators=(",",":"),allow_nan=False).encode()).hexdigest()
    if (sealed!=actual or r.get("schema")!="janus.runner.resource_witness.v1"
        or r.get("repository")!=repo or r.get("run_id")!=str(run)
        or r.get("run_attempt")!=str(attempt) or r.get("event_sha")!=head
        or r.get("slot")!=slot or r.get("phase")!=phase or r.get("authority_delta")!=0
        or not valid_resources(r)):
        return None
    r["artifact_id"]=a["id"]
    return r


def witness_slot(job):
    name=job.get("job") or ""
    if job["repo"]==OWNER+"/janus-lapis" and job["workflow"]=="JANUS Conductor repository node":
        slot=name.rsplit(" / ",1)[-1]
        return slot if slot in ("seed","restore") else None
    if (job["repo"]==OWNER+"/Janus_Genesis" and
        job["workflow"]=="ESSENCE v5.4 Genesis verified cross-repo neural consumer" and
        name=="run-real-receiver-neural-inference"):
        return name
    return None


def inventory(api,discover):
    start=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    janus_scope=sorted(set(discover(False)),key=str.lower)
    scope=sorted(set(discover(True)),key=str.lower)
    # Recover original Meta Registry contour; union with current observer discovery.
    contour_ok=True
    try:
        c=api(f"repos/{REGISTRY}/contents/agent-observatory/JANUS_CONTOUR_MANIFEST.json?ref=main",
              "-H","Accept: application/vnd.github.raw+json")
        public={r.lower():r for r in scope}
        janus_scope=sorted(set(janus_scope)|{public[r["repo"].lower()] for r in c["repositories"]
                                if r["repo"].lower() in public},key=str.lower)
    except Exception:
        contour_ok=False
    budget=api("rate_limit")["resources"]["core"]
    if budget["remaining"]<max(200,len(scope)*3+100):
        raise RuntimeError("API reserve")
    def repo_runs(repo):
        rows,ok=pages(api,f"repos/{repo}/actions/runs?status=in_progress","workflow_runs",MAX_RUNS)
        return repo,[r for r in rows if r.get("status")=="in_progress"],ok
    active=[]; missing=[]; partial=[]
    with cf.ThreadPoolExecutor(max_workers=6) as pool:
        futures={pool.submit(repo_runs,r):r for r in scope}
        for f in cf.as_completed(futures):
            repo=futures[f]
            try:
                repo,rows,ok=f.result()
                active.extend((repo,r) for r in rows)
                if not ok:partial.append(repo)
            except Exception:missing.append(repo)
    active.sort(key=lambda x:x[1].get("updated_at",""),reverse=True)
    def run_jobs(repo,r):
        rows,ok=pages(api,f"repos/{repo}/actions/runs/{r['id']}/attempts/{r.get('run_attempt',1)}/jobs","jobs",MAX_JOBS)
        out=[]
        for j in rows:
            if j.get("status")!="in_progress":
                continue
            step=next((s.get("name") for s in j.get("steps",[]) if s.get("status")=="in_progress"),None)
            out.append({"repo":repo,"workflow":r.get("name"),"run_id":r["id"],"attempt":r.get("run_attempt",1),
                        "head_sha":r.get("head_sha"),"job_id":j["id"],"job":j.get("name"),"runner_id":j.get("runner_id"),
                        "runner_name":j.get("runner_name"),"labels":j.get("labels",[]),
                        "started_at":j.get("started_at"),"step":step,"source":"GITHUB_ACTIONS_JOB_METADATA"})
        return out,ok
    jobs=[]; job_unknown=[]
    with cf.ThreadPoolExecutor(max_workers=6) as pool:
        futures={pool.submit(run_jobs,repo,r):(repo,r["id"]) for repo,r in active[:MAX_RUNS]}
        for f in cf.as_completed(futures):
            repo,run=futures[f]
            try:
                rows,ok=f.result()
                jobs.extend(rows)
                if not ok:job_unknown.append(f"{repo}#{run}:partial")
            except Exception:job_unknown.append(f"{repo}#{run}:unknown")
    jobs.sort(key=lambda j:(j["repo"].lower(),j["job_id"]))
    # Bind the existing MAAT relay only to the original native training job.
    candidates=[j for j in jobs if j["repo"]==CORE and j["workflow"]=="JANUS Native Model" and j["job"]=="native"]
    if candidates:
        try:
            p=api(f"repos/{CORE}/contents/terminal-live/native-training.json?ref=janus%2Fterminal-training-telemetry",
                  "-H","Accept: application/vnd.github.raw+json")
            age=(dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(p["observed_at_utc"])).total_seconds()
            for j in candidates:
                if (p.get("schema")=="janus.terminal.native_training_progress.v1"
                    and p.get("authority_delta")==0 and p.get("run_id")==str(j["run_id"])
                    and p.get("run_attempt")==str(j["attempt"]) and p.get("event_sha")==j["head_sha"]
                    and type(p.get("step")) is int and type(p.get("total_steps")) is int
                    and 1<=p["step"]<=p["total_steps"] and -30<=age<=300):
                    j["native_progress"]={k:p.get(k) for k in ("step","total_steps","train_loss","preclip_grad_norm","learning_rate","observed_at_utc","model_id","agent_id")}
                    if p.get("repository")==CORE and p.get("job")=="native" and valid_resources(p.get("resources")):
                        j["resources"]=p["resources"]
        except Exception:
            pass
    for j in jobs:
        slot=witness_slot(j)
        if slot:
            try:
                for phase in ("end","start"):
                    r=artifact_witness(api,j["repo"],j["run_id"],j["attempt"],j["head_sha"],slot,phase)
                    if r:
                        j["resource_witness"]=r
                        break
            except Exception:
                pass
    # The short LAPIS seed/restore jobs may finish between scans. Preserve a
    # separately labelled historical observation, never count it as active.
    historical=[]
    try:
        repo=OWNER+"/janus-lapis"
        runs=api(f"repos/{repo}/actions/workflows/conductor-repository-node.yml/runs?status=completed&per_page=1")["workflow_runs"]
        for run in runs:
            for slot in ("seed","restore"):
                try:
                    r=artifact_witness(api,repo,run["id"],run["run_attempt"],run["head_sha"],slot,"end")
                    if r:historical.append(r)
                except Exception:pass
    except Exception:pass
    return {"schema":SCHEMA,"started_utc":start,
            "finished_utc":dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "scope":scope,"janus_scope":janus_scope,"contour_ok":contour_ok,"unknown_repos":missing,"partial_repos":partial,
            "active_runs":len(active),"unscanned_runs":max(0,len(active)-MAX_RUNS),
            "unknown_jobs":job_unknown,"jobs":jobs,"historical_resource_witnesses":historical,"reported_runner_ids":len({j["runner_id"] for j in jobs if type(j["runner_id"]) is int and j["runner_id"]>0}),
            "jobs_without_runner_id":sum(not(type(j["runner_id"]) is int and j["runner_id"]>0) for j in jobs),
            "physical_machine_count":None,
            "neural_concurrency":None,"authority_delta":0}


class RunnerWatch:
    def __init__(self,api,discover,interval=120,journal_dir=None):
        self.api=api;self.discover=discover;self.interval=max(120,interval)
        self.snapshot=None;self.error=False;self.busy=False;self.next=0
        self.lock=threading.Lock()
        self.journal_dir=Path(journal_dir) if journal_dir else None

    def request(self):
        with self.lock:
            if self.busy or time.monotonic()<self.next:return
            self.busy=True
        threading.Thread(target=self._collect,daemon=True).start()

    def _collect(self):
        try:
            result=inventory(self.api,self.discover)
            if self.journal_dir:
                try:
                    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=self.journal_dir,delete=False) as fp:
                        json.dump(result,fp,ensure_ascii=False,indent=2)
                        tmp=fp.name
                    os.replace(tmp,self.journal_dir/"runner-inventory-latest.json")
                except OSError:
                    if "tmp" in locals():
                        try: os.unlink(tmp)
                        except OSError: pass
            with self.lock:self.snapshot=result;self.error=False
        except Exception:
            with self.lock:self.error=True
        finally:
            with self.lock:self.busy=False;self.next=time.monotonic()+self.interval

    def view(self):
        with self.lock:return self.snapshot,self.error,self.busy
