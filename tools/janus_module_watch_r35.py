"""R3.5 DEMIURGE module lifecycle, read-only and independent of training display."""
import datetime as dt
import hashlib
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

CORE="Hawkar-usls/Janus-Demiurge"
ACTIVE=("in_progress","queued","waiting","pending","requested")
LABELS={
 "tachyon-organic-forecast-r37.yml":("TACHYON","Фиксирует прогноз до будущего результата"),
 "tachyon-organic-feedback-r37.yml":("TACHYON / WITNESS","Проверяет прежние прогнозы по фактическим исходам"),
 "janus-demiurge-conductor.yml":("CONDUCTOR","Управляет причинным витком и его допусками"),
 "janus-research-spine.yml":("RESEARCH SPINE","Собирает проверяемый контекст и передаёт его модели"),
 "janus-native-model.yml":("DEMIURGE / NATIVE","Обучает кандидата и проверяет прежние знания"),
 "janus-rex-lifecycle.yml":("REX","Проверяет и исполняет допущенные действия"),
 "janus-outcome-learning.yml":("OUTCOME LEARNING","Возвращает проверенный опыт в обучение"),
 "janus-keymaster-attribution.yml":("KEY","Учитывает происхождение ресурсов и контекста"),
 "janus-demiurge-scout-swarm.yml":("SCOUT","Исследует и собирает свидетельства"),
 "janus-systemwide-scout-directions.yml":("SCOUT","Координирует исследовательские направления"),
 "janus-beetle-director.yml":("BEETLE","Маршрутизирует пакеты знаний"),
 "key-r21-periodic-observer.yml":("KEY","Наблюдает доступность ресурсов"),
}
STATES={"in_progress":"РАБОТАЕТ","queued":"В ОЧЕРЕДИ","waiting":"ОЖИДАЕТ","pending":"ОЖИДАЕТ","requested":"ЗАПРОШЕН",
        "success":"ЗАВЕРШЁН","failure":"ОШИБКА","cancelled":"ОТМЕНЁН","skipped":"ПРОПУЩЕН",
        "timed_out":"ТАЙМ-АУТ","completed":"ЗАВЕРШЁН (итог неизвестен)","unknown":"НЕТ ДАННЫХ"}
STEP_RU={
 "Freeze forecasts before future outcomes":"Фиксирует прогнозы будущих запусков",
 "Read immutable forecasts and resolve eligible future outcomes":"Сверяет прогнозы с будущими результатами",
 "Preserve forecast receipt":"Сохраняет квитанцию прогноза",
 "Preserve feedback receipt":"Сохраняет квитанцию проверки",
 "JANUS chooses and presses bounded Demiurge buttons":"Выбирает разрешённые действия и ожидает причинные результаты",
 "Run actions/checkout@v4":"Получает исходный код",
 "Train native candidate":"Обучает веса кандидата",
 "Promote or reject candidate and persist lineage state":"Сравнивает и сохраняет результат обучения",
 "Run JANUS from its own weights with modular organs and self memory":"Нативный вывод с собственной памятью",
 "Build EYE-firewalled neural corpus":"Готовит защищённый учебный корпус",
 "Observe real canonical organism and current GitHub runs":"Наблюдает весь организм",
 "DORMAMMU status and KEY admission check":"Проверяет DORMAMMU и доступ через KEY",
 "Measure independent organic synchronization axes (read-only)":"Измеряет синхронизацию организма",
 "Collect target-local verified outcomes":"Собирает проверенные результаты",
 "Validate conductor receipt authority ceiling":"Проверяет границы полномочий витка",
 "Persist global conductor state and cycle receipt":"Сохраняет состояние и квитанцию витка",
 "Set up job":"Подготавливает вычислительный узел",
 "Complete job":"Завершает вычислительное задание",
}
def clean(s):
    return re.sub(r"[\x00-\x1f\x7f-\x9f]"," ",str(s or ""))[:160]
def when(s):
    try:return dt.datetime.fromisoformat(s.replace("Z","+00:00"))
    except (ValueError,AttributeError,TypeError):return None
def duration(start,end=None):
    a=when(start);b=when(end) if end else dt.datetime.now(dt.timezone.utc)
    if not a or not b or b<a:return "—"
    v=int((b-a).total_seconds())
    return f"{v//60}м {v%60:02}с"
def label(r):
    filename=str(r.get("path","")).split("/")[-1].split("@")[0]
    if filename in LABELS:return LABELS[filename]
    exact={"JANUS Keymaster Attribution R2":LABELS["janus-keymaster-attribution.yml"],
           "JANUS Secret Persistence Guard":("SECRET GUARD","Проверяет отсутствие утечки секретов в сохранённое состояние"),
           "JANUS Native Observability":("NEURAL ACTIVITY","Наблюдает нативные нейросетевые операции")}
    if r.get("name") in exact:return exact[r["name"]]
    return clean(r.get("name") or filename),"Отдельный workflow; назначение не аттестовано"
def read_runs(api,endpoint):
    data=api(endpoint)
    return data["workflow_runs"],data.get("total_count",len(data["workflow_runs"]))
def collect(api):
    observed=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    # Different status queries are independent. Recent completed runs are
    # separately sampled; an old queued run is never displayed as executing.
    specs={s:f"repos/{CORE}/actions/runs?status={s}&per_page=100" for s in ACTIVE}
    specs["recent"]=f"repos/{CORE}/actions/runs?status=completed&per_page=15"
    result={};gaps=[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        fs={pool.submit(read_runs,api,v):k for k,v in specs.items()}
        for f in as_completed(fs):
            key=fs[f]
            try:
                rows,total=f.result()
                result[key]=rows
                if key!="recent" and total>len(rows):gaps.append(key+":неполный список")
            except Exception:gaps.append(key+":нет ответа")
    now=dt.datetime.now(dt.timezone.utc)
    runs={}
    for status in ACTIVE:
        for r in result.get(status,[]):
            if r.get("status") not in ACTIVE:continue
            key=(r["id"],r.get("run_attempt",1))
            runs[key]=r
    active=[r for r in runs.values() if r["status"]=="in_progress"]
    queued=[r for r in runs.values() if r["status"]!="in_progress"]
    fresh=[r for r in queued if when(r.get("updated_at")) and (now-when(r["updated_at"])).total_seconds()<=86400]
    old=len(queued)-len(fresh)
    active.sort(key=lambda r:r.get("run_started_at") or "")
    def detail(r):
        j=api(f"repos/{CORE}/actions/runs/{r['id']}/attempts/{r.get('run_attempt',1)}/jobs?per_page=100")
        if j.get("total_count",0)>len(j["jobs"]):raise ValueError("jobs incomplete")
        return j["jobs"]
    details={}
    with ThreadPoolExecutor(max_workers=4) as pool:
        fs={pool.submit(detail,r):r for r in active[:16]}
        for f in as_completed(fs):
            r=fs[f]
            try:details[r["id"]]=f.result()
            except Exception:gaps.append("jobs#"+str(r["id"]))
    if len(active)>16:gaps.append("jobs:лимит 16 запусков")
    # Only allowlisted metadata. Do not export raw logs or credentials.
    rows=[]
    for r in active+fresh[:8]+result.get("recent",[])[:8]:
        name,desc=label(r)
        jrows=[]
        for j in details.get(r["id"],[]):
            if j.get("status") not in ("in_progress","completed","queued"):continue
            steps=[{k:s.get(k) for k in ("name","number","status","conclusion","started_at","completed_at")} for s in j.get("steps",[])]
            jrows.append({"id":j["id"],"name":clean(j.get("name")),"status":j["status"],"conclusion":j.get("conclusion"),
                          "started_at":j.get("started_at"),"completed_at":j.get("completed_at"),"steps":steps})
        rows.append({"id":r["id"],"attempt":r.get("run_attempt",1),"name":name,"description":desc,
                     "status":r["status"],"conclusion":r.get("conclusion"),"started_at":r.get("run_started_at"),
                     "updated_at":r.get("updated_at"),"jobs":jrows,"jobs_observed":r["id"] in details})
    return {"schema":"janus.terminal.module_lifecycle.r35.v1","observed_utc":observed,"active":len(active),"queued":len(fresh),
            "old_queue":old,"gaps":gaps,"rows":rows,"authority_delta":0}

def cycle_receipt(api,link,state):
    cid=state.get("last_cycle_id","")
    if not re.fullmatch(r"demiurge-\d{8}T\d{6}Z-[0-9a-f]{8}",cid):return None
    d=api(f"repos/{CORE}/contents/demiurge/conductor/runs/{cid}.json?ref={link.head}","-H","Accept: application/vnd.github.raw+json")
    digest=hashlib.sha256(json.dumps(d,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode("utf-8")).hexdigest()
    if (digest!=state.get("last_receipt_sha256") or d.get("cycle_id")!=cid or d.get("schema")!="janus.demiurge.conductor_receipt.v1"
        or d.get("repository")!=CORE or d.get("authority_delta")!=0):return None
    return d


def behavior_trace(receipt,state):
    """SALO-inspired structured view; retain every actual result, no severity suppression."""
    if receipt.get("cycle_id")!=state.get("last_cycle_id"):raise ValueError("CYCLE_ID")
    children=receipt["child_runs"]
    decisions=[d for d in receipt["decisions"] if d.get("chosen",{}).get("kind")=="WORKFLOW"]
    if len(children)!=len(decisions) or receipt["dispatch_count"]!=len(children):raise ValueError("TRACE_COUNT")
    rows=[]
    for child,decision in zip(children,decisions):
        chosen=decision["chosen"]
        if any(child.get(k)!=chosen.get(k) for k in ("workflow","phase")):raise ValueError("TRACE_BINDING")
        ms=child.get("observation_ms")
        if type(ms) is not int or ms<0:ms=None
        count=decision.get("candidate_count")
        rows.append({"workflow":child["workflow"],"phase":child["phase"],"run_id":child.get("run_id"),
            "conclusion":child.get("conclusion"),"status":child.get("status"),"terminal":child.get("terminal") is True,
            "observation_ms":ms,"candidate_count":count if type(count) is int and count>0 else None,
            "selection_scope":"ONLY_ADMITTED_OPTION" if count==1 else "MULTIPLE_ADMITTED_OPTIONS" if type(count) is int and count>1 else "UNKNOWN"})
    return {"schema":"janus.terminal.heritage.behavior_trace.r50.v1","cycle_id":receipt["cycle_id"],
            "receipt_sha256":state["last_receipt_sha256"],"source_sha":receipt["source_sha"],
            "rows":rows,"planned_order":state.get("module_boot_order",[]),
            "terminal_reason":receipt["terminal_reason"],"original_mode_executed":None,
            "scope":"COMPLETED_CAUSAL_RECEIPT_NOT_INTERNAL_PYTHON_EXECUTION","authority_delta":0}

def show_behavior(line,d):
    line("ПОВЕДЕНИЕ CONDUCTOR — подтверждённый виток",d["cycle_id"])
    if d["planned_order"]:
        line("  План запуска:", " → ".join(LABELS.get(w,(w,""))[0] for w in d["planned_order"]))
    for row in d["rows"]:
        name=LABELS.get(row["workflow"],(row["workflow"],""))[0]
        reason={"ONLY_ADMITTED_OPTION":"единственный допущенный вариант","MULTIPLE_ADMITTED_OPTIONS":"выбор среди допущенных вариантов","UNKNOWN":"основание выбора не измерено"}[row["selection_scope"]]
        ms=row["observation_ms"]
        line("  "+row["phase"],"→",name,"| #"+str(row["run_id"] or "—"),"|",
             STATES.get(row["conclusion"],"нет подтверждения"),"|",f"{ms/1000:.1f} с наблюдения" if ms is not None else "время неизвестно",
             "|",reason,"|",row["status"],kind="success" if row["terminal"] and row["conclusion"]=="success" else "warning")
    line("  Режимы оригинального CORE V7.2: исполнение не подтверждено. Время наблюдения ≠ CPU-время.")

class ModuleWatch:
    def __init__(self,api,root=None):
        self.api=api;self.root=root;self.data=None;self.lock=threading.Lock();self.busy=False;self.next=0;self.failed=False
        self.cycle_id=None;self.cycle=None;self.last_saved_trace=None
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
            save_atomic(self.root,"demiurge-modules-latest.json",d)
            with self.lock:self.data=d;self.failed=False
        except Exception:
            with self.lock:self.failed=True
        finally:
            with self.lock:self.busy=False;self.next=time.monotonic()+30
    def show(self,line,link,state):
        with self.lock:d=self.data;failed=self.failed
        line("4A. ДЕМИУРГ — ЗАПУСК И РАБОТА МОДУЛЕЙ")
        if not d:
            line("Снимок модулей ещё не получен.",kind="warning")
        else:
            line("Работают:",d["active"],"| свежая очередь:",d["queued"],"| старые заявки:",d["old_queue"],"| замер UTC:",d["observed_utc"])
            if failed or d["gaps"]:line("Неполное наблюдение:",", ".join(d["gaps"]) or "ошибка нового опроса",kind="warning")
            for r in d["rows"]:
                if r["status"]=="completed":continue
                running=r["status"]=="in_progress"
                line(r["name"],"|",STATES.get(r["status"],r["status"]),"| #"+str(r["id"]),
                     "|",duration(r["started_at"]) if running else "не выполняется",kind="active" if running else "warning")
                line("  "+r["description"])
                if running:
                    for j in r["jobs"]:
                        if j["status"]!="in_progress":continue
                        s=next((x for x in j["steps"] if x["status"]=="in_progress"),None)
                        if s:
                            text=STEP_RU.get(s["name"],clean(s["name"]))
                            done=sum(x["status"]=="completed" and x["conclusion"]!="skipped" for x in j["steps"])
                            # Only exact known step names earn semantic labels. Other
                            # running workflow stages are not proof of neural compute.
                            mode,kind={"Train native candidate":("ОБУЧЕНИЕ","training"),
                                "Run JANUS from its own weights with modular organs and self memory":("НЕЙРОСЕТЕВОЙ ВЫВОД","compute"),
                                "Publish bounded data-only resource witness":("ПЕРЕДАЧА ТЕЛЕМЕТРИИ","transfer"),
                                "Persist global conductor state and cycle receipt":("СОХРАНЕНИЕ СОСТОЯНИЯ","transfer")}.get(s["name"],("ЭТАП WORKFLOW","active"))
                            line("  "+j["name"],"|",mode,"|",text,"| этап",s["number"],"/",len(j["steps"]),"| завершено",done,"|",duration(s["started_at"]),kind=kind)
                        else:line("  "+j["name"],"| точный этап ещё не опубликован")
                    if not r["jobs_observed"]:line("  Детали выполнения не получены.")
            line("Последние завершения (выборка):")
            for r in [x for x in d["rows"] if x["status"]=="completed"][:4]:
                line("  "+r["name"],"|",STATES.get(r["conclusion"],r["conclusion"] or "нет итога"),"| #"+str(r["id"]),
                     "|",duration(r["started_at"],r["updated_at"]),kind="error" if r["conclusion"]=="failure" else "info")
        cid=state.get("last_cycle_id")
        if cid!=self.cycle_id or self.cycle is None:
            try:self.cycle=cycle_receipt(self.api,link,state);self.cycle_id=cid
            except Exception:self.cycle=None
        if self.cycle:
            try:
                trace=behavior_trace(self.cycle,state)
                if trace["receipt_sha256"]!=self.last_saved_trace:
                    from janus_distributed_metrology import save_atomic
                    save_atomic(self.root,"conductor-behavior-latest.json",trace)
                    self.last_saved_trace=trace["receipt_sha256"]
                show_behavior(line,trace)
            except Exception:
                line("Поведенческий след не аттестован; квитанция витка получена.",kind="warning")
        else:line("Причинная квитанция последнего витка пока не получена.",kind="warning")
