"""Original JANUS source metrology, with explicit historical/live separation."""
import datetime as dt
import hashlib
import io
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import zipfile
import janus_neural_sync_r33 as sync
import janus_tachyon_forecast_view as tachyon_view
import janus_attention_view as attention_view

CORE="Hawkar-usls/Janus-Demiurge"
REG="Hawkar-usls/janus-meta-registry"
GEN="Hawkar-usls/Janus_Genesis"
SOURCES={
 "population":(REG,"data/JANUS-MASS-ENTITY-R11-NATIVE-RESULT-48500713221.json","janus.mass_entity.r11.native_population.result.v1"),
 "spawnch":(REG,"data/JANUS-MASS-ENTITY-R12-NEURAL-SWARM-RESULT-48502342319.json","janus.mass_entity.r12.neural_swarm.result.v1"),
 "kenshi":(CORE,"scout_swarm/orchestrator/outbox/JANUS_FULL_SYSTEM_SCOUT_DIRECTIONS_2026_08_22_V1/43839391281/CAUSAL_ACK_GENOME.json","janus.swarm.causal_ack_ledger.v1"),
 "beacon":(REG,"data/JANUS-BEACON-R3-LIVE-NEURAL-CONTINUITY-2026-12-08.json","janus.beacon.r3.live_neural_continuity.v1"),
 "heredity":(GEN,"research/nimb_neural_population/river-r12a/48758456542/heredity.json","janus.river.heredity.r11.v1"),
}

def number(v):
    return type(v) in (int,float) and math.isfinite(v)

def spark(values):
    """Only plot actual samples; never interpolate absent values."""
    v=[x for x in values if number(x)]
    if not v:return "нет данных"
    low,high=min(v),max(v)
    chars="▁▂▃▄▅▆▇█"
    return "".join(chars[min(7,max(0,int((x-low)/(high-low)*7)))] if high>low else "▄" for x in v)

def f(v,n=5):
    return format(v,f".{n}f") if number(v) else "нет данных"

def read(api,repo,path,head):
    return api(f"repos/{repo}/contents/{path}?ref={head}","-H","Accept: application/vnd.github.raw+json")

def summary_artifact(api,run):
    runid,attempt=run["id"],run["run_attempt"]
    name=f"terminal-neural-activity-{runid}-{attempt}"
    result=api(f"repos/{CORE}/actions/runs/{runid}/artifacts?name={name}&per_page=10")
    rows=[a for a in result["artifacts"] if a.get("name")==name and not a.get("expired")]
    if len(rows)!=1:return None
    a=rows[0]
    if not 0<a.get("size_in_bytes",0)<=262144:return None
    p=subprocess.run(["gh","api","--method","GET",f"repos/{CORE}/actions/artifacts/{a['id']}/zip"],capture_output=True,timeout=20)
    if p.returncode or len(p.stdout)>262144:return None
    if a.get("digest") and a["digest"]!="sha256:"+hashlib.sha256(p.stdout).hexdigest():return None
    with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
        files=z.infolist()
        if len(files)!=1 or files[0].filename!="NEURAL_ACTIVITY_R28.json" or files[0].file_size>524288:return None
        d=json.loads(z.read(files[0]))
    digest=hashlib.sha256(json.dumps({k:v for k,v in d.items() if k!="sha256"},sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    if (d.get("schema")!="janus.neural.activity.observation.r28.v1" or d.get("sha256")!=digest or
        d.get("run_id")!=str(runid) or d.get("run_attempt")!=str(attempt) or d.get("authority_delta")!=0 or
        d.get("training_authority") is not False or d.get("promotion_authority") is not False):return None
    return {"run_id":runid,"attempt":attempt,"head_sha":run.get("head_sha"),"artifact_id":a["id"],"receipt":d}

def collect(api):
    heads={}; data={}; missing=[]
    for key,(repo,path,schema) in SOURCES.items():
        try:
            if repo not in heads:heads[repo]=api(f"repos/{repo}/git/ref/heads/main")["object"]["sha"]
            d=read(api,repo,path,heads[repo])
            if d.get("schema")!=schema:raise ValueError("schema")
            # Retain only bounded numerical/identity data, not arbitrary text or tensors.
            if key=="population":
                report=d["report"]; agents=[]
                for a in report["agents"]:
                    if not isinstance(a.get("resident_id"),str):continue
                    agents.append({k:a.get(k) for k in ("resident_id","gradient_steps","train_losses","adaptive_loss","anchor_loss","checkpoint_sha256","production_admitted")})
                payload={"run_id":report["run_id"],"agents":agents,"concurrent_gradient_execution":report["concurrent_gradient_execution"]}
            elif key=="spawnch":
                report=d["report"]
                payload={k:report.get(k) for k in ("run_id","completed_candidates","gradient_steps","native_gate_pass","max_tested_resident_count","swarm_events","routed_training_packs","trainable_parameters_per_agent","tiers")}
            elif key=="kenshi":
                if d["epistemic_boundary"]["complete_trace_proves_scientific_truth"] is not False:raise ValueError("authority")
                payload={"run_id":d["run_id"],"stats":d["stats"]}
            elif key=="beacon":
                payload={k:d.get(k) for k in ("source","architecture","observations","gradient_updates","restore_exact_weights","restore_exact_steps","admission")}
            else:
                payload={k:d.get(k) for k in ("run_id","status","accepted_local_generations","generation_attempts","production_promotion","generations","final_holdout")}
            data[key]={"source":repo+":"+path,"source_commit":heads[repo],"data":payload}
        except Exception:missing.append(key)
    try:
        runs=api(f"repos/{CORE}/actions/workflows/janus-native-model.yml/runs?status=completed&per_page=3")["workflow_runs"]
        for run in runs:
            if run.get("head_branch")!="main":continue
            v=summary_artifact(api,run)
            if v:
                data["neural_activity"]=v
                break
        if "neural_activity" not in data:missing.append("neural_activity")
    except Exception:missing.append("neural_activity")
    return {"schema":"janus.terminal.distributed_metrology.r32.v1","observed_utc":dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),"historical":data,"missing":missing,"authority_delta":0}

def save_atomic(root,name,value):
    if root is None:return
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=root,delete=False) as fp:
            json.dump(value,fp,ensure_ascii=False,allow_nan=False,indent=2);tmp=fp.name
        os.replace(tmp,Path(root)/name)
    except (OSError,ValueError):
        if tmp:
            try:os.unlink(tmp)
            except OSError:pass

class Metrology:
    def __init__(self,api,root=None):
        self.api=api;self.root=root;self.data=None;self.busy=False;self.next=0;self.lock=threading.Lock()
        self.live_watch=sync.LiveWatch(api)
        self.samples={}
        if root:
            try:
                d=json.loads((Path(root)/"native-loss-series.json").read_text(encoding="utf-8"))
                if d.get("schema")=="janus.terminal.native_loss_series.v1":
                    self.samples={k:v for k,v in d["runs"].items() if isinstance(v,dict)}
            except (OSError,ValueError,KeyError):pass

    def request(self,sync=False):
        self.live_watch.request()
        with self.lock:
            if self.busy or time.monotonic()<self.next:return
            self.busy=True
        if sync:self._collect()
        else:threading.Thread(target=self._collect,daemon=True).start()

    def _collect(self):
        try:
            d=collect(self.api)
            d["neural_sync"]=sync.collect(self.api)
            try:d["attention"]=attention_view.collect(self.api)
            except Exception:d["attention"]=None
            try:d["tachyon_forecast"]=tachyon_view.collect(self.api)
            except Exception:d["tachyon_forecast"]=None
            save_atomic(self.root,"distributed-metrology-latest.json",d)
            with self.lock:self.data=d
        except Exception:
            pass
        finally:
            with self.lock:self.busy=False;self.next=time.monotonic()+300

    def record(self,p):
        if not p or not number(p.get("train_loss")):return []
        # Per attempt and training identity: no blending with different objectives.
        key=":".join(str(p.get(k)) for k in ("run_id","run_attempt","training_identity_sha256"))
        if not p.get("training_identity_sha256"):return []
        series=self.samples.setdefault(key,{})
        step=str(p["step"])
        series.setdefault(step,{k:p.get(k) for k in ("step","train_loss","preclip_grad_norm","observed_at_utc")})
        if len(self.samples)>20:self.samples=dict(list(self.samples.items())[-20:])
        save_atomic(self.root,"native-loss-series.json",{"schema":"janus.terminal.native_loss_series.v1","runs":self.samples})
        return [v["train_loss"] for _,v in sorted(series.items(),key=lambda x:int(x[0])) if number(v.get("train_loss"))]

    def show(self,line,fleet,progress,state,scout,spine,agents=False):
        hist=state.get("history",[])
        # Paired differences are local to each exam; no cross-corpus absolute loss claim.
        delta=[r["candidate_anchor_eval_loss"]-r["incumbent_anchor_eval_loss"] for r in hist if number(r.get("candidate_anchor_eval_loss")) and number(r.get("incumbent_anchor_eval_loss"))][-32:]
        line("6. НЕЙРОСЕТЕВАЯ МЕТРОЛОГИЯ")
        if delta:line("Anchor Δ по попыткам:",spark(delta),"| мин",f(min(delta)),"макс",f(max(delta)),"| >0 хуже; парные экзамены")
        live=self.record(progress)
        if live:line("Train Loss этой попытки:",spark(live[-32:]),"| измерений",len(live),"| мин",f(min(live)),"макс",f(max(live)))
        if fleet:
            unique={}
            for j in fleet["jobs"]:
                r=j.get("resources") or j.get("resource_witness")
                rid=j.get("runner_id")
                if type(rid) is int and rid>0 and isinstance(r,dict):
                    t=r.get("sampled_at_utc") or r.get("observed_at_utc")
                    try:age=(dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(t)).total_seconds()
                    except (ValueError,TypeError):continue
                    if -30<=age<=120 and all(type(r.get(k)) is int for k in ("logical_cpu_count","memory_total_kib","memory_available_kib")):
                        unique[rid]=r
            if unique:
                rs=list(unique.values())
                line("Измеренная часть ресурсов:",len(rs),"/",fleet.get("reported_runner_ids"),"runner | CPU логич.",sum(r["logical_cpu_count"] for r in rs),
                     "| RAM",f(sum(r["memory_total_kib"]-r["memory_available_kib"] for r in rs)/1048576,2),"/",f(sum(r["memory_total_kib"] for r in rs)/1048576,2),"ГиБ (разновременные замеры)")
            else:line("Суммарные ресурсы: свежих индивидуальных замеров нет.")
        line("Обучающиеся агенты одновременно: не измерено; jobs ≠ агенты.")
        self.live_watch.show(line,f)
        ext=spine.get("external_context",{})
        line("BEETLE / RESEARCH SPINE: обработанная последовательность",ext.get("beetle_processed_sequence","нет данных"),"| маршрутов",ext.get("beetle_route_count","нет данных"),"(контекст, не усвоение)")
        with self.lock:d=self.data
        if not d:
            line("Исторические квитанции органов: сбор / нет данных.")
            return
        h=d["historical"]
        if "neural_activity" in h:
            n=h["neural_activity"];r=n["receipt"];m=r["metrics"]
            line("NEURAL ACTIVITY, завершённый #"+str(n["run_id"]),"| шагов",r["training_step_receipts"],"| CPU процесса",f(m.get("measured_process_cpu_seconds"),2),"с | интервалы операций",f(m.get("observed_operation_envelope_seconds"),2),"с")
            c=r.get("state_continuity",{})
            line("NIMB: восстановленный шаг",c.get("restored_step"),"→",c.get("final_step"),"| цепочка внутри попытки:",c.get("within_attempt"),"| между запусками: не подтверждено")
        if "spawnch" in h:
            p=h["spawnch"]["data"]
            line("SPAWNCH (история #"+str(p["run_id"])+"):",p["completed_candidates"],"кандидатов |",p["gradient_steps"],"шагов | обучаемых параметров/агент",p["trainable_parameters_per_agent"],"| допуск",p["native_gate_pass"],"| не одновременные агенты")
        if "kenshi" in h:
            p=h["kenshi"]["data"];s=p["stats"]
            line("KENSHI (история #"+p["run_id"]+"):",s["causal_ack_count"],"ACK | полных трасс",s["status_counts"].get("COMPLETE_TRACE",0),"| изменений состояния",s["state_change_count"],"| не доказательство усвоения")
        if "beacon" in h:
            p=h["beacon"]["data"]
            line("BEACON (история #"+str(p["source"]["run"])+"):",p["observations"],"наблюдений |",p["gradient_updates"],"обновлений |",p["architecture"]["parameters"],"параметр | точное восстановление:",p["restore_exact_weights"],"| допуск:",p["admission"])
        if "heredity" in h:
            p=h["heredity"]["data"]
            line("RIVER / NIMB (история #"+p["run_id"]+"):",p["accepted_local_generations"],"/",p["generation_attempts"],"локальных поколений | производство: нет")
        if "population" in h:
            p=h["population"]["data"]
            line("SCOUT: индивидуальная история",len(p["agents"]),"агентов | --agents для подробностей")
            if agents:
                for a in p["agents"]:
                    ident=a["resident_id"]
                    losses=[v for v in a.get("train_losses",[]) if number(v)]
                    line(ident,"| виток",scout.get("agent_spiral_turns",{}).get(ident,"?"),"| исторический Loss",spark(losses),f(losses[-1] if losses else None),"| Anchor",f(a["anchor_loss"]),"| шагов",a["gradient_steps"],"| градиент/параметры: нет данных")
        if d["missing"]:line("Не получены квитанции:",", ".join(d["missing"]),kind="warning")
        sync.show(line,d.get("neural_sync"),spark,f,agents)
        tachyon_view.show(line,d.get("tachyon_forecast"))
        attention_view.show(line,d.get("attention"))
