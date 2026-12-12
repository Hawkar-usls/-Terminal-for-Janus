"""Русский компактный монитор нативного обучения DEMIURGE. Только чтение."""
import datetime as dt
import hashlib
import json
import math
import re
import sys
import time
from janus_live_pulse import check_update, RELOAD
from janus_runner_inventory import RunnerWatch, valid_resources
import janus_observatory_r2 as journal
from janus_distributed_metrology import Metrology
from janus_module_watch_r35 import ModuleWatch
from janus_scout_trace_r36 import ScoutWatch

CORE = "Hawkar-usls/Janus-Demiurge"
STATUS = {"in_progress":"В РАБОТЕ", "queued":"В ОЧЕРЕДИ", "pending":"ОЖИДАНИЕ",
          "waiting":"ОЖИДАНИЕ", "requested":"ЗАПРОШЕН", "success":"УСПЕХ",
          "failure":"ОШИБКА", "cancelled":"ОТМЕНЁН", "skipped":"ПРОПУЩЕН",
          "REJECTED":"ОТКЛОНЁН", "PROMOTED":"ПРИНЯТ", "NO_ACTION":"НЕТ ДЕЙСТВИЯ",
          "COMPLETE":"ЗАВЕРШЁН"}
REASONS = {
    "CANDIDATE_REJECTED_BY_ADAPTIVE_HOLDOUT_GATE":"кандидат хуже действующей модели на текущей контрольной выборке",
    "CANDIDATE_REJECTED_BY_ANCHOR_GATE":"нарушена защита прежних знаний",
    "CANDIDATE_REJECTED_BY_VERIFIED_IMPROVEMENT_GATE":"нет подтверждённого существенного улучшения",
    "CANDIDATE_PASSED_VERIFIED_IMPROVEMENT_AND_DUAL_GATES":"проверенное улучшение без недопустимой регрессии",
}
ORGANS = [
    ("CONDUCTOR", "Дирижёр: организует и связывает фазы одного витка.", r"demiurge.conductor"),
    ("RESEARCH SPINE", "Исследует и отбирает знания для следующего решения.", r"research.spine"),
    ("NATIVE MODEL", "Обучает собственные веса, сравнивает кандидата с действующей моделью.", r"native.model"),
    ("REX", "Проверяет и исполняет допущенные инженерные действия.", r"rex.lifecycle"),
    ("OUTCOME LEARNING", "Возвращает проверенные результаты в память обучения.", r"verified.outcome.learning"),
    ("KEY", "Контролирует допуск ресурсов и вклад внешнего контекста.", r"keymaster|key.r"),
    ("NIMB", "Хранит наследуемый опыт и обеспечивает восстановление.", r"nimb"),
    ("MAAT", "Защищает численную устойчивость обучения и градиентов.", r"maat"),
]
STEPS = {
    "Train native candidate":"Обучение кандидата (обновление весов)",
    "R3.11I reserve one bounded audit before any gradient":"Резервирование изолированного обучения",
    "R3.11I measure bounded rejected option without promotion":"Обучение изолированной копии основной сети (без допуска)",
    "Promote or reject candidate and persist lineage state":"Сравнение кандидата и сохранение результата",
    "Native checkpoint acceptance gate":"Проверка допуска весов",
    "Build EYE-firewalled neural corpus":"Подготовка защищённого корпуса знаний",
    "Admit verified Meta Registry memory to existing neural corpus":"Допуск проверенной памяти в обучение",
    "Run JANUS from its own weights with modular organs and self memory":"Нативный вывод с собственными весами",
    "Native bounded repair decision":"Выбор допустимого инженерного решения",
    "Install native runtime":"Подготовка среды нейросети",
    "Checkout JANUS brain":"Получение исходного состояния",
    "Collect target-local verified outcomes":"Сбор проверенных результатов",
}


def fmt(x, n=5):
    return f"{x:.{n}f}" if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else "нет данных"


def count(x):
    return str(x) if type(x) is int else "нет данных"


def diff(a, b):
    if all(isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) for x in (a,b)):
        return f"{a-b:+.5f}"
    return "нет данных"


def status(x):
    return STATUS.get(x, "не определено" if not x else str(x))


def runtime(r):
    try:
        start = dt.datetime.fromisoformat(r["run_started_at"].replace("Z","+00:00"))
        end = dt.datetime.fromisoformat(r["updated_at"].replace("Z","+00:00")) if r["status"] == "completed" else dt.datetime.now(dt.timezone.utc)
        seconds = max(0,int((end-start).total_seconds()))
        return f"{seconds//60} мин {seconds%60:02d} с"
    except (ValueError,KeyError,TypeError):
        return "нет данных"


def receipt(api, link, s):
    path = s.get("last_training_receipt", "")
    if not re.fullmatch(r"janus_model/receipts/training-\d+\.json", path):
        raise ValueError("invalid receipt path")
    d = api(f"repos/{CORE}/contents/{path}?ref={link.head}", "-H", "Accept: application/vnd.github.raw+json")
    h = s.get("history", [])
    row = h[-1] if h else {}
    if (d.get("schema") != "janus.model.training_receipt.v2" or
        str(row.get("run_id")) != re.search(r"training-(\d+)",path)[1] or
        d.get("source_digest") != row.get("source_digest") or
        d.get("status") != row.get("status")):
        raise ValueError("training receipt mismatch")
    return d, row


def render(api, link, out, prev, color=True, redraw=True, runner_watch=None, metrology=None, agents=False, modules=None, scouts=None):
    # Collect first, then draw. Do not erase the existing screen while network calls run.
    link.bind()
    s = link.source("model_state")
    try:
        w = link.verified_weights()
    except Exception:
        w = {}
    c = link.source("conductor")
    scout = link.source("scouts")
    d = link.source("decision")
    runs = api(f"repos/{CORE}/actions/runs?per_page=50")["workflow_runs"]
    # Dedicated workflow endpoint avoids hiding training under unrelated CI.
    native = api(f"repos/{CORE}/actions/workflows/janus-native-model.yml/runs?per_page=5")["workflow_runs"]
    con = api(f"repos/{CORE}/actions/workflows/janus-demiurge-conductor.yml/runs?per_page=3")["workflow_runs"]
    training = next((r for r in native if r["status"] == "in_progress"), None)
    stage = None
    progress = {}
    training_step_active = False
    if training:
        try:
            jobs = api(f"repos/{CORE}/actions/runs/{training['id']}/jobs?per_page=30")["jobs"]
            stage = next((st["name"] for j in jobs for st in j.get("steps",[]) if st["status"]=="in_progress"),None)
            training_step_active = stage in ("Train native candidate","R3.11I measure bounded rejected option without promotion")
        except Exception:
            pass
        try:
            p = api(f"repos/{CORE}/contents/terminal-live/native-training.json?ref=janus%2Fterminal-training-telemetry",
                    "-H", "Accept: application/vnd.github.raw+json")
            age = (dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(p["observed_at_utc"])).total_seconds()
            if (p.get("schema")=="janus.terminal.native_training_progress.v1"
                and p.get("authority_delta")==0 and p.get("training_scope","NATIVE_ADMITTED_CANDIDATE") in ("NATIVE_ADMITTED_CANDIDATE","ISOLATED_NATIVE_RESEARCH_NO_PROMOTION") and str(training["id"])==p.get("run_id")
                and str(training["run_attempt"])==p.get("run_attempt")
                and training.get("head_sha")==p.get("event_sha")
                and type(p.get("step")) is int and type(p.get("total_steps")) is int
                and 1<=p["step"]<=p["total_steps"]
                and all(type(p.get(k)) in (int,float) and math.isfinite(p[k]) and p[k]>=0
                        for k in ("train_loss","preclip_grad_norm","learning_rate"))
                and -30<=age<=300):
                progress=dict(p,age=round(max(0,age)))
        except Exception:
            pass
    try:
        rec, row = receipt(api,link,s)
    except Exception:
        rec, row = {}, {}
    # Research observations are a separate ledger: never inflate promotion counters.
    research=[]
    def sealed(obj):
        body={k:v for k,v in obj.items() if k!="sha256"}
        return obj.get("sha256")==hashlib.sha256(json.dumps(body,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
    for rr in native[:5]:
        if rr.get("status")!="completed" or rr.get("run_attempt")!=1:continue
        try:
            rid=str(rr["id"]);base=f"janus_model/state/counterfactual-r311i/observations/{rid}/1/"
            o=api(f"repos/{CORE}/contents/{base}counterfactual-observation.json?ref={link.head}","-H","Accept: application/vnd.github.raw+json")
            w0=api(f"repos/{CORE}/contents/{base}anticipatory-execution.json?ref={link.head}","-H","Accept: application/vnd.github.raw+json")
            if (sealed(o) and sealed(w0) and o.get("schema")=="janus.counterfactual.r311i.observation.v1"
                and o.get("run")==w0.get("run")==rid and o.get("attempt")==w0.get("attempt")=="1"
                and o.get("witness_sha256")==w0.get("sha256") and o.get("parent")==w0.get("parent")
                and o.get("authority") is False and o.get("production_promotion") is False
                and o.get("actual_audit_updates")==24 and o.get("production_checkpoint_unchanged") is True):
                research.append(o)
        except Exception:pass
    if redraw and sys.stdout.isatty():
        print("\x1b[2J\x1b[H",end="",flush=True)
    def line(*a, kind=None):
        out(*a,kind=kind,persist=False)
    line("═"*76)
    line("ЯНУС / ДЕМИУРГ    •    ЖИВОЕ ОБУЧЕНИЕ", kind="active")
    line("Обновлено:",dt.datetime.now().astimezone().strftime("%d.%m.%Y %H:%M:%S %z"),"| источник:",link.head[:12])
    line("═"*76)
    line("1. СОСТОЯНИЕ НЕЙРОСЕТИ  (меньше Loss — лучше на одинаковом экзамене)")
    line("Контрольный Loss (Anchor) действующих весов:",fmt(row.get("incumbent_anchor_eval_loss") if row.get("status")=="REJECTED" else row.get("candidate_anchor_eval_loss") if row.get("status")=="PROMOTED" else w.get("checkpoint_meta",{}).get("candidate_anchor_eval_loss")))
    line("Последний Train Loss:",fmt(rec.get("final_train_loss")),"| среднее 20 шагов:",fmt(rec.get("mean_last_20_train_loss")))
    line("Текущий экзамен (Eval Loss): действующая",fmt(rec.get("incumbent_eval_loss")),"→ кандидат",fmt(rec.get("candidate_eval_loss")),"| Δ",diff(rec.get("candidate_eval_loss"),rec.get("incumbent_eval_loss")))
    line("Защита знаний (Anchor): действующая",fmt(rec.get("incumbent_anchor_eval_loss")),"→ кандидат",fmt(rec.get("candidate_anchor_eval_loss")),"| Δ",diff(rec.get("candidate_anchor_eval_loss"),rec.get("incumbent_anchor_eval_loss")))
    line("Последняя попытка:",status(rec.get("status")),"| шагов:",count(rec.get("steps")),"| запуск:",row.get("run_id","нет данных"))
    if rec:
        line("Причина:",REASONS.get(rec.get("promotion_reason"),"см. квитанцию: "+str(rec.get("promotion_reason","нет данных"))),kind="warning" if rec.get("status")=="REJECTED" else "info")
    line("Попыток:",count(s.get("attempt_count")),"| принято:",count(s.get("promotion_count")),"| отклонено:",count(s.get("rejection_count")),"| параметров:",count(w.get("parameter_count")))
    line("Изменение попыток с прошлого опроса:",diff(s.get("attempt_count"),prev.get("attempt_count")) if prev else "первый замер")
    line("Изолированное обучение основной сети (последние 5 запусков):",sum(o["actual_audit_updates"] for o in research) if research else "нет подтверждённых квитанций","| рабочие веса не заменены")
    line("2. ОБУЧЕНИЕ СЕЙЧАС")
    if training:
        line("Нативный запуск #"+str(training["id"]),"|",runtime(training),"|",STEPS.get(stage,"служебный этап GitHub" if stage else "этап не опубликован"),kind="active")
        if progress:
            line("Контур:", "ИЗОЛИРОВАННОЕ ИССЛЕДОВАНИЕ, БЕЗ ДОПУСКА" if progress.get("training_scope")=="ISOLATED_NATIVE_RESEARCH_NO_PROMOTION" else "НАТИВНЫЙ КАНДИДАТ",kind="active")
            line("Последний измеренный Train Loss текущего запуска:",fmt(progress["train_loss"]),"| шаг:",str(progress["step"])+"/"+str(progress["total_steps"]),"| градиент:",fmt(progress["preclip_grad_norm"]),"| LR:",fmt(progress["learning_rate"],7),"| возраст:",progress["age"],"с",kind="active")
            res=progress.get("resources")
            if progress.get("repository")=="Hawkar-usls/Janus-Demiurge" and progress.get("job")=="native" and valid_resources(res):
                line("Машина DEMIURGE: CPU",fmt(res["cpu_busy_percent"],1)+"%","| RAM",fmt((res["memory_total_kib"]-res["memory_available_kib"])/1048576,2),"/",fmt(res["memory_total_kib"]/1048576,2),"ГиБ | логических CPU:",res["logical_cpu_count"])
        else:
            line("Обучение весов: "+("идёт, измерение ещё не получено" if training_step_active else "не подтверждено на текущем этапе")+"; Loss выше — завершённая попытка.",kind="warning")
    else:
        last = native[0] if native else {}
        line("Активное обучение в последних 5 запусках не обнаружено.",
             "| последний запуск:",status(last.get("conclusion") or last.get("status")),kind="info")
    if not progress:
        line("Градиенты и LR текущего шага: нет подтверждённых данных.")
    line("3. ПОСЛЕДНИЕ ПОПЫТКИ  (Anchor: кандидат / действующая модель)")
    for h in s.get("history",[])[-3:]:
        line(str(h.get("run_id","?")),status(h.get("status")),fmt(h.get("candidate_anchor_eval_loss")),"/",fmt(h.get("incumbent_anchor_eval_loss")),kind="warning" if h.get("status")=="REJECTED" else "success" if h.get("status")=="PROMOTED" else "info")
    line("4. ВИТКИ И ОРГАНЫ  (статус последнего запуска, не доказательство интеллекта)")
    for name, desc, pattern in ORGANS:
        pool = con if name=="CONDUCTOR" else native if name=="NATIVE MODEL" else runs
        r = next((r for r in pool if re.search(pattern,r.get("name",""),re.I)),None)
        state = r.get("conclusion") or r.get("status") if r else None
        kind = "active" if state=="in_progress" else "success" if state=="success" else "error" if state=="failure" else "info"
        line(f"{name:18} {status(state):14} | {desc}",kind=kind)
    line("CONDUCTOR: последний записанный виток",c.get("last_cycle_id","нет данных"),"|",status(c.get("last_final_phase")))
    if con:
        line("Длительность последнего запуска CONDUCTOR:",runtime(con[0]),"(по GitHub, оценка)")
    line("SCOUT: снимки",count(scout.get("agents_snapshot_observed")),"/",count(scout.get("agents_expected")),"| модельный синтез:",count(scout.get("agents_model_synthesis_ok")),"| одновременное обучение: нет данных")
    if d.get("checkpoint_sha256")==link.checkpoint() and d.get("native_model_decision") is True and all(d.get("authority",{}).get(k) is False for k in ("truth","evidence","direct_repository_mutation","autonomous_merge")):
        line("Решение Януса:",status(d.get("status")))
    line("GEAR SCORE: текущий подтверждённый итог не подключён.")
    if modules:
        modules.show(line,link,c)
    fleet = None
    if runner_watch:
        fleet, fault, busy = runner_watch.view()
        line("5. ВЫЧИСЛИТЕЛЬНЫЕ УЗЛЫ  (все обнаруженные активные jobs)")
        if fleet:
            gaps=len(fleet["unknown_repos"])+len(fleet["partial_repos"])+len(fleet["unknown_jobs"])+fleet["unscanned_runs"]
            line("Публичных репозиториев:",len(fleet["scope"]),"| контур Януса:",len(fleet["janus_scope"]),"| активных запусков:",fleet["active_runs"],"| активных jobs:",len(fleet["jobs"]),
                 "| пробелов:",gaps,"| снимок UTC:",fleet["finished_utc"],
                 kind="warning" if gaps or fault or not fleet["contour_ok"] else "info")
            groups={}
            for job in fleet["jobs"]:
                groups.setdefault(job["repo"].split("/",1)[1],[]).append(job)
            for repo, jobs in groups.items():
                line(repo+(":" if jobs[0]["repo"] in fleet["janus_scope"] else " (вне контура):"),len(jobs),"|", "; ".join(str(j["job"]) for j in jobs[:3])+
                     (f"; ещё {len(jobs)-3}" if len(jobs)>3 else ""))
            measured=0
            for j in fleet["jobs"]:
                r=j.get("resources") or j.get("resource_witness")
                if valid_resources(r):
                    measured+=1
                    line(j["repo"].split("/",1)[1],"/",j["job"],"| CPU",fmt(r["cpu_busy_percent"],1)+"%","| RAM",fmt((r["memory_total_kib"]-r["memory_available_kib"])/1048576,2),"/",fmt(r["memory_total_kib"]/1048576,2),"ГиБ |",r.get("sampled_at_utc") or r.get("observed_at_utc"))
            line("Runner ID:",fleet.get("reported_runner_ids","нет данных"),"| замеры ресурсов:",measured,"/",len(fleet["jobs"]),"| нейросетевая параллельность: не подтверждена.")
            for r in fleet.get("historical_resource_witnesses",[]):
                line("Последний замер LAPIS",r["slot"],"| CPU",fmt(r["cpu_busy_percent"],1)+"%","| RAM",fmt((r["memory_total_kib"]-r["memory_available_kib"])/1048576,2),"ГиБ |",r["observed_at_utc"],"(история)")

            if fault or not fleet["contour_ok"]:
                line("Часть источников недоступна; показан последний снимок.",kind="warning")
        else:
            line("Инвентаризация выполняется..." if busy else "Инвентаризация недоступна.",kind="warning")
    if scouts:
        scouts.show(line,fleet,details=agents)
    if metrology:
        try:
            spine=link.source("research")
        except Exception:
            spine={}
        metrology.show(line,fleet,progress,s,scout,spine,agents)
    line("═"*76)
    line("Автообновление • Ctrl+C — выход • --full — технический журнал")
    snapshot = {"attempt_count":s.get("attempt_count"),"promotion_count":s.get("promotion_count"),
                "rejection_count":s.get("rejection_count"),"last_run":row.get("run_id"),"train_loss":rec.get("final_train_loss"),
                "anchor":rec.get("candidate_anchor_eval_loss"),"training":training["id"] if training else None,
                "stage":stage,"cycle":c.get("last_cycle_id"),"live_step":progress.get("step"),"live_loss":progress.get("train_loss"),"live_scope":progress.get("training_scope"),"research_updates_recent":sum(o["actual_audit_updates"] for o in research) if research else None}
    if snapshot != prev:
        if progress:
            message=("измеренный шаг "+str(snapshot["live_step"])+" | Loss "+fmt(snapshot["live_loss"])+(" | исследование без допуска" if snapshot["live_scope"]=="ISOLATED_NATIVE_RESEARCH_NO_PROMOTION" else ""))
        elif training:
            message="обучающий шаг не измерен; "+("ожидание телеметрии" if training_step_active else "другой этап или статус неизвестен")
        else:
            message="активный нативный запуск не найден в выборке"
        out("EVENT ОБУЧЕНИЕ | попыток:",count(snapshot["attempt_count"]),"| принято:",count(snapshot["promotion_count"]),"|",message,"| завершённый Train Loss:",fmt(snapshot["train_loss"]),kind="event")
    return snapshot


def run(a, api, link, out, discover):
    watch = RunnerWatch(api, discover, journal_dir=journal.JOURNAL)
    scouts = ScoutWatch(api, journal.JOURNAL)
    scouts.request(sync=a.once)
    modules = ModuleWatch(api, journal.JOURNAL)
    modules.request(sync=a.once)
    metrology = Metrology(api, journal.JOURNAL)
    metrology.request(sync=a.once)
    if a.once:
        watch._collect()
    else:
        watch.request()
    prev = {}
    next_update = 0
    failures = 0
    interval = max(15, a.pulse_interval or 30)
    while True:
        try:
            if a.auto_update and time.monotonic() >= next_update:
                if check_update(out):
                    return RELOAD
                next_update = time.monotonic()+60
            budget = api("rate_limit")["resources"]["core"]
            if budget["remaining"] < 200:
                raise RuntimeError("budget")
            watch.request()
            modules.request()
            scouts.request()
            metrology.request()
            prev = render(api,link,out,prev,redraw=not a.once,runner_watch=watch,metrology=metrology,agents=a.agents,modules=modules,scouts=scouts)
            failures = 0
            if a.once:
                return 0
        except Exception:
            failures += 1
            out("МОНИТОР: новые данные недоступны; предыдущие значения не обновлены.",kind="warning")
            if a.once:
                return 1
        time.sleep(min(300,interval*2**min(failures,3)))
