"""Read-only Russian display of adaptive attention memory in Meta Registry."""
import hashlib,json,math,datetime as dt
REG="Hawkar-usls/janus-meta-registry"
PATH="data/terminal-adaptive-attention/r40/latest.json"
def collect(api):
    head=api(f"repos/{REG}/git/ref/heads/main")["object"]["sha"]
    d=api(f"repos/{REG}/contents/{PATH}?ref={head}","-H","Accept: application/vnd.github.raw+json")
    h=hashlib.sha256(json.dumps({k:v for k,v in d.items() if k!="sha256"},sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    if (h!=d.get("sha256") or d.get("schema")!="janus.terminal.adaptive_attention.r40.v1"
        or d.get("authority_delta")!=0 or d.get("production_admission") is not False):return None
    return d
def show(line,d):
    line("ТОЧКИ ИНТЕРЕСА — АДАПТИВНЫЙ TERMINAL")
    if not d:
        line("Квитанция обучения внимания пока не получена.");return
    f=d["fit"]
    def num(x):return f"{x:.4f}" if type(x) in (int,float) and math.isfinite(x) else "нет данных"
    def pct(x):return f"{100*x:.1f}%" if type(x) in (int,float) and 0<=x<=1 else "нет данных"
    line("Наблюдение UTC",d["finished_utc"],"| обучение",f["train_n"],"| контроль",f["test_n"],"| шагов",f["steps"])
    line("Brier (исторический контроль): база",num(f.get("baseline_brier")),"| нейрон",num(f.get("shadow_brier")),"| допуск: нет")
    line("Будущих исходов проверено в последнем пакете:",len(d.get("feedback",{}).get("rows",[])),"| ожидают:",len(d.get("feedback",{}).get("pending",[])))
    for r in d["mandatory_recent_failures"][:5]:
        line("ОШИБКА",r["repo"].split("/")[-1],r["path"].split("/")[-1],"#"+str(r["id"]),kind="error")
    if len(d["mandatory_recent_failures"])>5:line("Остальные ошибки в Meta Registry:",len(d["mandatory_recent_failures"])-5)
    for r in d["attention_candidates"][:5]:
        line("РИСК",r["repo"].split("/")[-1],r["path"].split("/")[-1],"#"+str(r["id"]),"| база",pct(r["baseline_p"]),"| эксперимент",pct(r["shadow_p"]))
    line("Риск — отказ workflow, не оценка интеллекта. Loss и ошибки не скрываются.")
