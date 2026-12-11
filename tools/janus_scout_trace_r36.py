"""R3.6 original SCOUT identities, committed mission/result and active matrix steps."""
import re
import datetime as dt
import threading
import time
from concurrent.futures import ThreadPoolExecutor

CORE="Hawkar-usls/Janus-Demiurge"
RAW=("-H","Accept: application/vnd.github.raw+json")
ID=re.compile(r"SCOUT_[A-Z0-9_]+_\d{2}")
TASKS={
"ORACLE_LIAISON":"Проверяет происхождение гипотез AURA",
"COGNITION_RECON":"Исследует структурную память и архитектуру",
"REVERSE_COGNITION_RECON":"Проверяет ассоциативную память и обратные операции",
"COSMOS_RECON":"Проверяет астрономические наблюдения и контроли",
"REGISTRY_RECON":"Ищет знания, происхождение и связи в реестре",
"SWARM_TOPOLOGY_RECON":"Исследует топологию агентов и телеметрию",
"TERMINAL_RECON":"Проверяет транспорт и наблюдение",
"ARBITER_RECON":"Проверяет допуски и границы арбитра",
"FUNDAMENT_RECON":"Ищет доказательства и контрпримеры",
"ADVERSARIAL_RECON":"Исследует ошибки и контрпримеры",
"BIO_MATERIAL_RECON":"Проверяет измерения материалов",
"MATERIAL_SYMBOL_RECON":"Исследует LAPIS и происхождение доставки",
"VOICE_RECON":"Проверяет голосовые контракты и измерения",
"ACOUSTIC_RECON":"Проверяет акустические измерения",
"METHOD_RECON":"Проверяет формализацию методов",
"VERIFIER_RECON":"Проверяет свидетельства и их причинность",
"HABITAT_RECON":"Проверяет наследование и состояние среды",
}
def collect(api):
    head=api(f"repos/{CORE}/git/ref/heads/main")["object"]["sha"]
    def raw(path):return api(f"repos/{CORE}/contents/{path}?ref={head}",*RAW)
    m=raw("scout_swarm/SCOUT_SWARM_MANIFEST-v1.json")
    s=raw("scout_swarm/state/SCOUT_SWARM_STATUS-v1.json")
    access=raw("scout_swarm/JANUS_ACCUMULATIVE_ORGAN_ACCESS-v1.json")
    targets={r["agent_id"]:r["repository"] for r in access["organs"]}
    agents={}
    for a in m["agents"]:
        ident=a.get("id") or a.get("agent_id")
        if not isinstance(ident,str) or not ID.fullmatch(ident) or ident in agents:raise ValueError("SCOUT_ID")
        agents[ident]={"agent_id":ident,"role":a["role"],"target":targets.get(ident),
            "turn":s.get("agent_spiral_turns",{}).get(ident),
            "ascent":s.get("agent_ascent_status",{}).get(ident),
            "snapshot":ident in s.get("agents_snapshot_observed_ids",[]),
            "model_ok":ident in s.get("agents_model_synthesis_ok_ids",[]),
            "model_degraded":ident in s.get("agents_model_synthesis_degraded",[]),
            "execution":[]}
    if len(agents)!=m["agent_count"]:raise ValueError("SCOUT_COUNT")
    gaps=[]
    organs=[]
    try:
        root="Hawkar-usls/Janus"
        mh=api(f"repos/{root}/git/ref/heads/main")["object"]["sha"]
        om=api(f"repos/{root}/contents/organism/JANUS_ORGANISM_v1.json?ref={mh}",*RAW)
        if om.get("schema")!="janus.organism.v1" or om.get("canonical_repository")!=root:raise ValueError("ORGANISM_SCHEMA")
        organs=[{"organ_id":i,"repository":v["repo"],"role":v["role"]} for i,v in om["members"].items() if v.get("class")!="PRIVATE_GATED" and isinstance(v.get("repo"),str)]
    except Exception:gaps.append("organism_manifest_unknown")
    def report(ident):
        d=raw("scout_swarm/state/agents/"+ident+".json")
        if (d.get("schema")!="janus.demiurge.scout_agent.report.v2.spiral" or d.get("agent_id")!=ident
            or d.get("target",{}).get("repository")!=agents[ident]["target"]
            or d.get("spiral",{}).get("turn")!=agents[ident]["turn"]):return None
        return {"status":d.get("status"),"created_at_utc":d.get("created_at_utc"),
                "target_commit":d.get("repository_snapshot",{}).get("target_commit"),
                "model_attempted":d.get("model_preflight",{}).get("model_call_attempted_by_this_scout"),
                "failure_reason":d.get("synthesis_failure_reason")}
    with ThreadPoolExecutor(max_workers=4) as pool:
        fs={i:pool.submit(report,i) for i in agents}
        for i,f in fs.items():
            try:agents[i]["report"]=f.result()
            except Exception:agents[i]["report"]=None
            if agents[i]["report"] is None:gaps.append(i)
    try:
        data=api(f"repos/{CORE}/actions/workflows/janus-demiurge-scout-swarm.yml/runs?status=in_progress&per_page=10")
        if data["total_count"]>len(data["workflow_runs"]):gaps.append("active_runs_partial")
        for r in data["workflow_runs"]:
            if r.get("status")!="in_progress":continue
            j=api(f"repos/{CORE}/actions/runs/{r['id']}/attempts/{r['run_attempt']}/jobs?per_page=100")
            if j["total_count"]>len(j["jobs"]):gaps.append("jobs_partial")
            for job in j["jobs"]:
                matches=set(ID.findall(job["name"]))
                matches.update(i for st in job.get("steps",[]) for i in ID.findall(st.get("name","")))
                matches &= agents.keys()
                if len(matches)!=1:continue
                ident=next(iter(matches))
                step=next((st for st in job.get("steps",[]) if st["status"]=="in_progress"),{})
                stage=step.get("name","")
                mode=("MODEL_SYNTHESIS" if stage==f"Run {ident} with model synthesis" else
                      "REPOSITORY_SNAPSHOT" if stage==f"Run {ident} snapshot-only on policy hold or preflight block" else "WORKFLOW_STAGE")
                agents[ident]["execution"].append({"run_id":r["id"],"job_id":job["id"],"status":job["status"],
                   "conclusion":job.get("conclusion"),"stage":stage,"mode":mode})
    except Exception:gaps.append("live_scout_unknown")
    return {"schema":"janus.terminal.scout_trace.r36.v1","source_sha":head,
            "observed_utc":dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "report_run":s.get("run_id"),"report_utc":s.get("updated_at_utc"),
            "agents":list(agents.values()),"organs":organs,"gaps":gaps,"authority_delta":0}

class ScoutWatch:
    def __init__(self,api,root):
        self.api=api;self.root=root;self.data=None;self.next=0;self.busy=False;self.lock=threading.Lock();self.failed=False
    def request(self,sync=False):
        with self.lock:
            if self.busy or time.monotonic()<self.next:return
            self.busy=True
        if sync:self._collect()
        else:threading.Thread(target=self._collect,daemon=True).start()
    def _collect(self):
        try:
            d=collect(self.api)
            from janus_distributed_metrology import save_atomic
            save_atomic(self.root,"scout-trace-latest.json",d)
            with self.lock:self.data=d;self.failed=False
        except Exception:
            with self.lock:self.failed=True
        finally:
            with self.lock:self.busy=False;self.next=time.monotonic()+60
    def show(self,line,fleet=None,details=False):
        with self.lock:d=self.data;failed=self.failed
        line("АГЕНТЫ SCOUT — ИНДИВИДУАЛЬНЫЕ ЗАДАЧИ И РЕЗУЛЬТАТЫ")
        if not d:
            line("Снимок агентов пока не получен.");return
        line("Снимок UTC:",d["observed_utc"],"| последний отчёт:",d["report_utc"],"| пробелов:",len(d["gaps"]),kind="warning" if failed or d["gaps"] else "info")
        if failed:line("Новый опрос не удался; ниже предыдущие наблюдения.",kind="warning")
        if fleet is not None:
            jobs={}
            for j in fleet["jobs"]:jobs.setdefault(j["repo"].lower(),[]).append(j)
            scope={x.lower() for x in fleet["scope"]}
            missing={x.lower() for x in fleet["unknown_repos"]+fleet["partial_repos"]}
            active=sum(bool(jobs.get(x["repository"].lower())) for x in d["organs"])
            line("Канонических публичных ролей:",len(d["organs"]),"| с наблюдаемыми заданиями:",active,"| остальные не равны отключённым органам.")
            if details:
                for o in d["organs"]:
                    key=o["repository"].lower();n=len(jobs.get(key,[]))
                    state=str(n)+" активных заданий" if n else "нет данных" if key not in scope or key in missing or fleet["unknown_jobs"] or fleet["unscanned_runs"] else "активных заданий не обнаружено"
                    line("  "+o["organ_id"],"|",o["repository"].split("/")[-1],"|",state)
        for a in d["agents"]:
            active=[x for x in a["execution"] if x["status"]=="in_progress"]
            modes={x["mode"] for x in active}
            waiting=any(x["status"] in ("queued","pending","waiting","requested") for x in a["execution"])
            state=("синтез модели (не обучение)" if "MODEL_SYNTHESIS" in modes else "снимает состояние репозитория" if "REPOSITORY_SNAPSHOT" in modes else "выполняется служебный этап" if active else "ожидает запуска задания" if waiting else "нет активного задания в выборке")
            kind="event" if "MODEL_SYNTHESIS" in modes else "success" if "REPOSITORY_SNAPSHOT" in modes else "active" if active else "warning" if any(x["status"] in ("queued","pending","waiting") for x in a["execution"]) else "info"
            line(a["agent_id"],"|",state,"| виток",a["turn"],kind=kind)
            line("  "+TASKS.get(a["role"],a["role"]),"|",str(a["target"]).split("/")[-1])
            if active or waiting:
                for x in a["execution"]:
                    if x["status"] in ("in_progress","queued","pending","waiting","requested"):
                        line("  Запуск #"+str(x["run_id"]),"| задание #"+str(x["job_id"]),"|",x["stage"] or "этап ещё не опубликован")
            rep=a["report"] or {}
            line("  Последний отчёт:",("снимок получен" if a["snapshot"] else "снимок не подтверждён"),"|",("синтез успешен" if a["model_ok"] else "синтез ограничен" if a["model_degraded"] else "синтез не подтверждён"),"|",("новые свидетельства" if a["ascent"]=="ASCENDED_NEW_EVIDENCE" else "новые свидетельства не подтверждены"),"|",rep.get("created_at_utc") or "нет квитанции")
            if rep.get("failure_reason")=="policy_hold":line("  Причина ограничения синтеза: политика допуска; снимок сохранён.")
            if details and rep.get("target_commit"):line("  Исходный коммит:",rep["target_commit"][:12])
