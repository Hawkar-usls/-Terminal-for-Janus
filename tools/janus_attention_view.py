"""Read-only Russian display of adaptive attention memory in Meta Registry."""
import hashlib,json,math,datetime as dt
REG="Hawkar-usls/janus-meta-registry"
PATH="data/terminal-adaptive-attention/r40/latest.json"
METHOD_REF="92c279f2c5e987ec4e2af87a627b489ffc7d9415"
METHOD_PATH="data/legacy-learning/r42/TERMINAL-R46-METHOD-SELECTION-48876940728.json"

def method_event(api):
    d=api(f"repos/{REG}/contents/{METHOD_PATH}?ref={METHOD_REF}","-H","Accept: application/vnd.github.raw+json")
    if (d.get("schema")!="janus.terminal.learning_interest.r46.v1" or d.get("event_id")!="DEMIURGE-R46-48876940728-1"
        or d.get("source",{}).get("report_sha256")!="c4d734174080cc59f216dda9c301a009b93883fc1f7e9fdd62359999c0373b8b"
        or d.get("training_admission") is not False or d.get("production_authority") is not False
        or d.get("authority_delta")!=0 or d.get("delta_order")!=["adaptive","anchor","train"]):return None
    return d

def show_method_event(line,d):
    if not d:return
    line("ИСТОРИЧЕСКАЯ ТОЧКА ИНТЕРЕСА — R4.6 #"+str(d["source"]["run"]),"| UTC",d["observed_utc"])
    line("  Решение:",d["decision"],"| сохранено исходное состояние:",d["critic"]["kept"],"| избегнутых регрессий C:",d["critic"]["avoided_best_regression"],"| пропущенных допусков L:",d["critic"]["missed_probe_L"])
    for s in d["shards"]:
        a=s["summary"]["L"];v=a["delta"]
        line("  Корпус",s["shard"],"| LR 0.1 | Δ adaptive",f"{100*v[0]:+.3f}%","| Δ anchor",f"{100*v[1]:+.3f}%","| Δ train",f"{100*v[2]:+.3f}%","| допуск экзамена",str(a["passes"])+"/"+str(s["n"]))
    line("  Вопрос: можно ли до обучения определить полезный корпус и метод? Причинность HOLD; EGO",d["critic"]["ego"],"| GS 0",kind="warning")
def collect(api):
    head=api(f"repos/{REG}/git/ref/heads/main")["object"]["sha"]
    d=api(f"repos/{REG}/contents/{PATH}?ref={head}","-H","Accept: application/vnd.github.raw+json")
    h=hashlib.sha256(json.dumps({k:v for k,v in d.items() if k!="sha256"},sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    if (h!=d.get("sha256") or d.get("schema")!="janus.terminal.adaptive_attention.r40.v1"
        or d.get("authority_delta")!=0 or d.get("production_admission") is not False):return None
    # Attach only after validating the original packet. This is display metadata,
    # not a mutation of the sealed packet in Meta Registry.
    try:historical=method_event(api)
    except Exception:historical=None
    return {**d,"_historical_method_event":historical}
def show(line,d):
    line("ТОЧКИ ИНТЕРЕСА — АДАПТИВНЫЙ TERMINAL")
    if not d:
        line("Квитанция обучения внимания пока не получена.");return
    f=d["fit"]
    def num(x):return f"{x:.4f}" if type(x) in (int,float) and math.isfinite(x) else "нет данных"
    def pct(x):return f"{100*x:.1f}%" if type(x) in (int,float) and 0<=x<=1 else "нет данных"
    line("Наблюдение UTC",d["finished_utc"],"| обучение",f["train_n"],"| контроль",f["test_n"],"| шагов",f["steps"])
    line("Brier (исторический контроль): база",num(f.get("baseline_brier")),"| нейрон",num(f.get("shadow_brier")),"| допуск: нет")
    residual=f.get("residual")
    if residual:
        failure=residual.get("by_class",{}).get("1",{})
        line("R5.1 остаточное внимание | Brier",num(residual.get("brier")),"| отказов в контроле",failure.get("n","нет данных"),"| Brier отказов",num(failure.get("brier")),"| допуск: нет")
    causal=d.get("causal_silence",{})
    if causal.get("source_sha"):
        line("R5.2 причины тишины | замер UTC",causal.get("observed_utc"),"| SHA",causal["source_sha"][:12])
        for pin in causal.get("pins",[]):
            if pin["status"]=="PIN_DRIFT":
                line("  БЛОКЕР CONDUCTOR",pin["workflow"],"| ожидался",pin["expected"][:12],"| получен",pin["actual"][:12],kind="warning")
        native=causal.get("native")
        if native:
            line("  NATIVE #"+str(native["run"]),"|",native["state"],"| шаг обучения",native.get("train_step"),"| причина",native.get("reason","не доказана"))
        if causal.get("gaps"):line("  Недостаток свидетельств:",", ".join(causal["gaps"]),kind="warning")
    line("  Причинная модель внимания: HOLD; наблюдение не равно обучающей метке.")
    line("Будущих исходов проверено в последнем пакете:",len(d.get("feedback",{}).get("rows",[])),"| ожидают:",len(d.get("feedback",{}).get("pending",[])))
    for r in d["mandatory_recent_failures"][:5]:
        line("ОШИБКА",r["repo"].split("/")[-1],r["path"].split("/")[-1],"#"+str(r["id"]),kind="error")
    if len(d["mandatory_recent_failures"])>5:line("Остальные ошибки в Meta Registry:",len(d["mandatory_recent_failures"])-5)
    for r in d["attention_candidates"][:5]:
        line("РИСК",r["repo"].split("/")[-1],r["path"].split("/")[-1],"#"+str(r["id"]),"| база",pct(r["baseline_p"]),"| R4",pct(r["shadow_p"]),"| R5.1",pct(r.get("residual_p")))
    line("Риск — отказ workflow, не оценка интеллекта. Loss и ошибки не скрываются.")
    show_method_event(line,d.get("_historical_method_event"))
