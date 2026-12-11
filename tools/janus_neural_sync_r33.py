"""R3.3: sealed original per-agent spans and cross-runner UTC overlap candidates.
The GitHub runner ID is a logical runner, not a physical host. No clock
calibration means no confirmed cross-runner simultaneity, even with UTC overlap.
"""
import hashlib
import io
import json
import math
import re
import subprocess
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

CORE="Hawkar-usls/Janus-Demiurge"
SWARM="Hawkar-usls/janus-distributed-ai-swarm"
SOURCES=((CORE,"janus-native-model.yml","terminal-native-spans","native"),
         (SWARM,"validate-kenshi-swarm-foundation.yml","terminal-agent-steps-r11","causal-collective-plasticity"),
         (SWARM,"kenshi-selective-neural-symbiosis-r12a.yml","terminal-agent-steps-r12a","paired-development"))
HEX=re.compile(r"[a-f0-9]{64}")
SHA=re.compile(r"[a-f0-9]{40}")
def seal(d):
    return hashlib.sha256(json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
def number(x):
    return type(x) in (int,float) and math.isfinite(x) and x>=0
def verified(row,repo,run,job):
    if not isinstance(row,dict) or row.get("sha256")!=seal({k:v for k,v in row.items() if k!="sha256"}):
        return False
    if row.get("authority_delta")!=0 or row.get("clock_cross_runner_verified") is not False:
        return False
    if row.get("run_id")!=str(run["id"]):return False
    a,b,e,c=(row.get(k) for k in ("start_utc_ns","end_utc_ns","elapsed_monotonic_ns","process_cpu_ns"))
    if any(type(x) is not int for x in (a,b,e,c)) or not 0<a<b or e<=0 or c<0 or abs(b-a-e)>50_000_000:
        return False
    if repo==CORE:
        return (row.get("schema")=="janus.neural.activity.span.v1" and row.get("attempt")==str(run["run_attempt"])
                and row.get("operation") in ("TRAIN_STEP","NATIVE_GENERATE")
                and SHA.fullmatch(str(row.get("source_sha",""))) is not None
                and HEX.fullmatch(str(row.get("state_reference_sha256",""))) is not None
                and type(row.get("ordinal")) is int and 1<=row["ordinal"]<=4096)
    return (row.get("schema")=="janus.terminal.agent_step.r33.v1" and row.get("repository")==repo
            and row.get("run_attempt")==str(run["run_attempt"]) and row.get("event_sha")==run["head_sha"]
            and row.get("job")==job and row.get("production_admitted") is False
            and row.get("operation")=="TRAIN_STEP" and row.get("experiment") in ("KENSHI_R11","KENSHI_R12A")
            and re.fullmatch(r"agent-[0-3]",str(row.get("agent_id",""))) is not None
            and type(row.get("seed")) is int and isinstance(row.get("arm"),str)
            and type(row.get("step")) is int and 1<=row["step"]<=24
            and number(row.get("train_loss")) and (row.get("gradient_norm") is None or number(row["gradient_norm"]))
            and type(row.get("trainable_parameters")) is int and row["trainable_parameters"]>0
            and HEX.fullmatch(str(row.get("parent_tensor_sha256",""))) is not None
            and isinstance(row.get("handoff_id"),str) and bool(row["handoff_id"]))
def load_bundle(api,repo,run,prefix,job_name):
    name=f"{prefix}-{run['id']}-{run['run_attempt']}"
    a=api(f"repos/{repo}/actions/runs/{run['id']}/artifacts?name={name}&per_page=10")["artifacts"]
    a=[x for x in a if x.get("name")==name and not x.get("expired")]
    if len(a)!=1:return None
    a=a[0]
    if not 0<a.get("size_in_bytes",0)<=2_000_000:return None
    jobs=api(f"repos/{repo}/actions/runs/{run['id']}/attempts/{run['run_attempt']}/jobs?per_page=100")["jobs"]
    jobs=[j for j in jobs if j.get("name")==job_name]
    if len(jobs)!=1:return None
    job=jobs[0]
    p=subprocess.run(["gh","api","--method","GET",f"repos/{repo}/actions/artifacts/{a['id']}/zip"],capture_output=True,timeout=25)
    if p.returncode or len(p.stdout)>2_000_000:return None
    if a.get("digest") and a["digest"]!="sha256:"+hashlib.sha256(p.stdout).hexdigest():return None
    rows=[]
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        files=z.infolist()
        if not 1<=len(files)<=4097 or sum(f.file_size for f in files)>8_000_000:return None
        for f in files:
            if repo==CORE:
                if not re.fullmatch(r"(?:TRAIN_STEP|NATIVE_GENERATE)-\d{4}\.json",f.filename) or f.file_size>4096:return None
                rows.append(json.loads(z.read(f)))
            else:
                if len(files)!=1 or f.filename!="agent-steps.jsonl":return None
                rows.extend(json.loads(line) for line in z.read(f).splitlines() if line.strip())
    if not 0<len(rows)<=4097:return None
    keys=set()
    for r in rows:
        if not verified(r,repo,run,job_name):return None
        if repo==CORE:key=(r["operation"],r["ordinal"])
        else:key=(r["experiment"],r["seed"],r["arm"],r["agent_id"],r["step"])
        if key in keys:return None
        keys.add(key)
    return {"repository":repo,"run_id":run["id"],"run_attempt":run["run_attempt"],"head_sha":run["head_sha"],
            "job_id":job["id"],"runner_id":job.get("runner_id"),"job_conclusion":job.get("conclusion"),
            "artifact_id":a["id"],"rows":rows}

def clock_bundle(api,repo,run,job_name):
    name=f"terminal-clock-{run['id']}-{run['run_attempt']}"
    rows=api(f"repos/{repo}/actions/runs/{run['id']}/artifacts?name={name}&per_page=10")["artifacts"]
    rows=[x for x in rows if x.get("name")==name and not x.get("expired")]
    if len(rows)!=1:return None
    a=rows[0]
    if type(a.get("size_in_bytes")) is not int or not 0<a["size_in_bytes"]<=16384:return None
    p=subprocess.run(["gh","api","--method","GET",f"repos/{repo}/actions/artifacts/{a['id']}/zip"],capture_output=True,timeout=20)
    if p.returncode or len(p.stdout)>16384:return None
    if a.get("digest") and a["digest"]!="sha256:"+hashlib.sha256(p.stdout).hexdigest():return None
    values={}
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        files=z.infolist()
        if len(files)!=2 or {f.filename for f in files}!={"before.json","after.json"}:return None
        for f in files:
            if f.file_size>8192:return None
            v=json.loads(z.read(f))
            phase=f.filename[:-5]
            if (v.get("sha256")!=seal({k:x for k,x in v.items() if k!="sha256"})
                or v.get("schema")!="janus.chronosync.runner_clock.r34.v1"
                or v.get("repository")!=repo or v.get("run_id")!=str(run["id"])
                or v.get("run_attempt")!=str(run["run_attempt"]) or v.get("event_sha")!=run["head_sha"]
                or v.get("job")!=job_name or v.get("phase")!=phase
                or v.get("independent_utc_attestation") is not False or v.get("authority_delta")!=0):return None
            keys=("wall_before_ns","wall_after_ns","mono_before_ns","mono_after_ns")
            if any(type(v.get(k)) is not int or v[k]<=0 for k in keys):return None
            if v["wall_after_ns"]<v["wall_before_ns"] or v["mono_after_ns"]<v["mono_before_ns"]:return None
            values[phase]=v
    return {"artifact_id":a["id"],"observations":values}

def conditional_window(b):
    # Two local clock estimates are not an independently authenticated UTC source.
    # The 1000 ppm drift allowance is a declared conservative assumption, not
    # a guarantee; the result never changes confirmed concurrency from UNKNOWN.
    clock=b.get("clock")
    if not clock:return None
    a=clock["observations"]["before"];z=clock["observations"]["after"]
    bounds=[]
    for v in (a,z):
        if v.get("status")!="LOCAL_CHRONY_ESTIMATE":return None
        r=v.get("chrony",{})
        if (r.get("leap_normal") is not True or type(r.get("stratum")) is not int or not 1<=r["stratum"]<=15
            or not all(number(r.get(k)) for k in ("root_delay_s","root_dispersion_s","skew_ppm"))
            or type(r.get("system_offset_s")) not in (int,float) or not math.isfinite(r["system_offset_s"])):return None
        expected=math.ceil((abs(r["system_offset_s"])+r["root_delay_s"]/2+r["root_dispersion_s"])*1e9)
        if r.get("estimated_error_ns")!=expected or expected>1_000_000_000:return None
        bounds.append(expected)
    lo,hi=a["wall_after_ns"],z["wall_before_ns"]
    elapsed=z["mono_before_ns"]-a["mono_after_ns"]
    if not 0<hi-lo<=600_000_000_000 or elapsed<=0:return None
    # Reject visible clock jumps and excessively long sampling calls.
    if abs((hi-lo)-elapsed)>max(5_000_000,elapsed//1000):return None
    duration=max(hi-lo,elapsed)
    skew=max(a["chrony"]["skew_ppm"],z["chrony"]["skew_ppm"],1000)
    bound=max(bounds)+math.ceil(duration*skew/1e6)+max(
        a["mono_after_ns"]-a["mono_before_ns"],z["mono_after_ns"]-z["mono_before_ns"])
    return lo,hi,bound

def sweep(spans):
    events=[]
    for a,b,rid in spans:
        if a<b:events.extend(((a,1,rid),(b,-1,rid)))
    counts=defaultdict(int);peak=0;overlap=0;last=None
    for t,sign,rid in sorted(events):
        if last is not None and len(counts)>=2:overlap+=t-last
        counts[rid]+=sign
        if counts[rid]==0:del counts[rid]
        peak=max(peak,len(counts));last=t
    return peak if events else None,overlap/1e9 if events else None

def compare(bundles):
    spans=[];conditional=[];clock_windows=[]
    for b in bundles:
        rid=b.get("runner_id")
        if type(rid) is not int or rid<=0:continue
        spans.extend((r["start_utc_ns"],r["end_utc_ns"],rid) for r in b["rows"])
        window=conditional_window(b)
        if window:
            lo,hi,error=window
            clock_windows.append({"runner_id":rid,"run_id":b["run_id"],"conditional_error_ns":error})
            conditional.extend((r["start_utc_ns"]+error,r["end_utc_ns"]-error,rid)
                for r in b["rows"] if lo<=r["start_utc_ns"]<r["end_utc_ns"]<=hi)
    peak,overlap=sweep(spans)
    cp,co=sweep(conditional)
    return {"raw_utc_peak_runner_envelopes":peak,"raw_utc_overlap_seconds":overlap,
            "conditional_clock_windows":clock_windows,"conditional_peak_runner_envelopes":cp,
            "conditional_overlap_seconds":co,"confirmed_cross_runner_neural_concurrency":None,
            "clock_cross_runner_verified":False}
def collect_source(api, source):
    repo,wf,prefix,job=source
    try:
        runs=api(f"repos/{repo}/actions/workflows/{wf}/runs?per_page=5")["workflow_runs"]
        for run in runs:
            if run.get("head_branch")!="main":continue
            try:b=load_bundle(api,repo,run,prefix,job)
            except Exception:b=None
            if b:
                try:b["clock"]=clock_bundle(api,repo,run,job)
                except Exception:b["clock"]=None
                return prefix,b
    except Exception:pass
    return prefix,None

def collect(api):
    # Independent observations, bounded fan-out, failures remain isolated.
    # Inspired by original COOLING TOWER; no dispatch or scheduling authority.
    bundles=[];missing=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures={pool.submit(collect_source,api,s):s[2] for s in SOURCES}
        for future in as_completed(futures):
            prefix=futures[future]
            try:_,b=future.result()
            except Exception:b=None
            if b:bundles.append(b)
            else:missing.append(prefix)
    bundles.sort(key=lambda b:(b["repository"],b["run_id"]))
    return {"schema":"janus.terminal.neural_sync.r33.v1","bundles":bundles,
            "missing":sorted(missing),"comparison":compare(bundles),"authority_delta":0}

def live_snapshot(api,run,job,slot):
    name=f"terminal-agent-live-r12a-{run['id']}-{run['run_attempt']}-{slot}"
    rows=api(f"repos/{SWARM}/actions/runs/{run['id']}/artifacts?name={name}&per_page=10")["artifacts"]
    rows=[x for x in rows if x.get("name")==name and not x.get("expired")]
    if len(rows)!=1:return None
    a=rows[0]
    if type(a.get("size_in_bytes")) is not int or not 0<a["size_in_bytes"]<=32768:return None
    p=subprocess.run(["gh","api","--method","GET",f"repos/{SWARM}/actions/artifacts/{a['id']}/zip"],capture_output=True,timeout=12)
    if p.returncode or len(p.stdout)>32768:return None
    if a.get("digest") and a["digest"]!="sha256:"+hashlib.sha256(p.stdout).hexdigest():return None
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        fs=z.infolist()
        if len(fs)!=1 or fs[0].filename!=f"snapshot-{slot}.json" or fs[0].file_size>65536:return None
        d=json.loads(z.read(fs[0]))
    if (d.get("schema")!="janus.terminal.agent_live_snapshot.r34.v1" or d.get("repository")!=SWARM
        or d.get("run_id")!=str(run["id"]) or d.get("run_attempt")!=str(run["run_attempt"])
        or d.get("event_sha")!=run["head_sha"] or d.get("job")!=job["name"]
        or d.get("slot")!=slot or d.get("authority_delta")!=0
        or type(d.get("captured_utc_ns")) is not int or d["captured_utc_ns"]<=0
        or type(d.get("completed_rows_observed")) is not int or not 1<=d["completed_rows_observed"]<=576
        or type(d.get("worker_exit_known_at_capture")) is not bool or not isinstance(d.get("rows"),list)
        or not 1<=len(d["rows"])<=4):return None
    seen=set()
    for r in d["rows"]:
        if (not verified(r,SWARM,run,job["name"]) or r["experiment"]!="KENSHI_R12A"
            or r["end_utc_ns"]>d["captured_utc_ns"] or r["agent_id"] in seen):return None
        seen.add(r["agent_id"])
    if len({(r["seed"],r["arm"]) for r in d["rows"]})!=1:return None
    return dict(d,artifact_id=a["id"],artifact_created_at=a.get("created_at"),
                job_id=job["id"],runner_id=job.get("runner_id"),job_status=job.get("status"))

def collect_live(api):
    # Current workflow only. A completed artifact must not be relabelled as live.
    runs=api(f"repos/{SWARM}/actions/workflows/kenshi-selective-neural-symbiosis-r12a.yml/runs?status=in_progress&per_page=3")["workflow_runs"]
    for run in runs:
        if run.get("head_branch")!="main" or run.get("status")!="in_progress":continue
        jobs=api(f"repos/{SWARM}/actions/runs/{run['id']}/attempts/{run['run_attempt']}/jobs?per_page=100")["jobs"]
        job=next((j for j in jobs if j["name"]=="paired-development" and j["status"]=="in_progress"),None)
        if not job:continue
        for slot in (3,2,1):
            d=live_snapshot(api,run,job,slot)
            if d:return d
    return None

class LiveWatch:
    def __init__(self,api):
        import threading
        self.api=api;self.lock=threading.Lock();self.data=None;self.busy=False;self.next=0;self.failed=False
    def request(self):
        import threading,time
        with self.lock:
            if self.busy or time.monotonic()<self.next:return
            self.busy=True
        threading.Thread(target=self._collect,daemon=True).start()
    def _collect(self):
        import time
        try:
            d=collect_live(self.api)
            with self.lock:self.data=d;self.failed=False
        except Exception:
            with self.lock:self.data=None;self.failed=True
        finally:
            with self.lock:self.busy=False;self.next=time.monotonic()+15
    def show(self,line,f):
        import time
        with self.lock:d=self.data;failed=self.failed
        if not d:
            line("KENSHI / живые датчики:","источник недоступен" if failed else "свежий снимок активного запуска не получен")
            return
        age=(time.time_ns()-d["captured_utc_ns"])/1e9
        if not -30<=age<=90 or d["worker_exit_known_at_capture"]:
            line("KENSHI / живые датчики: снимок устарел или завершение уже было известно.")
            return
        line("KENSHI / последний промежуточный снимок #"+d["run_id"],"| возраст",round(max(0,age)),"с | шагов получено",d["completed_rows_observed"],"| не гарантия работы сейчас")
        for r in d["rows"]:
            line(r["agent_id"],"|",r["arm"],"| шаг",r["step"],"| Loss",f(r["train_loss"]),"| градиент",f(r["gradient_norm"]),"| параметры",r["trainable_parameters"])

def show(line,data,spark,f,agents):
    if not data:return
    line("7. СИНХРОНИЗАЦИЯ НЕЙРОСЕТЕЙ")
    for b in data["bundles"]:
        rows=b["rows"];groups=defaultdict(list)
        for r in rows:
            if "agent_id" in r:groups[(r["experiment"],r["seed"],r["arm"],r["agent_id"])].append(r)
        line(b["repository"].split("/")[-1],"#"+str(b["run_id"]),"| runner",b["runner_id"],"| операций",len(rows),
             "| отдельных исследовательских траекторий",len(groups),"| результат job",b["job_conclusion"])
        if agents:
            for k,rr in sorted(groups.items())[-8:]:
                rr.sort(key=lambda r:r["step"]);r=rr[-1]
                line("/".join(map(str,k)),"| шаг",r["step"],"| Loss",f(r["train_loss"]),spark([x["train_loss"] for x in rr]),
                     "| градиент",f(r["gradient_norm"]),"| параметры",r["trainable_parameters"])
    c=data["comparison"]
    line("Совпадение UTC-интервалов (не аттестация):",f(c["raw_utc_overlap_seconds"],3),"с | пиковых runner",c["raw_utc_peak_runner_envelopes"])
    line("CHRONOSYNC: локальных оценок часов",len(c.get("conditional_clock_windows",[])),"| условное пересечение",f(c.get("conditional_overlap_seconds"),3),"с")
    line("Подтверждённая межмашинная одновременность: нет данных; независимой аттестации часов нет.")
    if data["missing"]:line("Датчики без полученной квитанции:",", ".join(data["missing"]),kind="warning")
