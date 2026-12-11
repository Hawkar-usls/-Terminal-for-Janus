"""Read-only view of native TACHYON frozen forecast artifact."""
import datetime as dt
import hashlib
import io
import json
import math
import subprocess
import zipfile

CORE="Hawkar-usls/Janus-Demiurge"
NAMES={"janus-native-model.yml":"DEMIURGE","janus-demiurge-conductor.yml":"CONDUCTOR",
       "janus-research-spine.yml":"RESEARCH SPINE","janus-rex-lifecycle.yml":"REX",
       "janus-outcome-learning.yml":"OUTCOME LEARNING"}
def stamp(s):return dt.datetime.fromisoformat(s.replace("Z","+00:00"))
def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()).hexdigest()
def collect(api):
    runs=api(f"repos/{CORE}/actions/workflows/tachyon-organic-forecast-r37.yml/runs?branch=main&status=completed&per_page=5")["workflow_runs"]
    for r in runs:
        if r.get("conclusion")!="success" or r.get("run_attempt")!=1 or r.get("head_branch")!="main":continue
        name=f"tachyon-forecast-r37-{r['id']}-1"
        rows=api(f"repos/{CORE}/actions/runs/{r['id']}/artifacts?name={name}&per_page=10")["artifacts"]
        rows=[a for a in rows if a.get("name")==name and not a.get("expired")]
        if len(rows)!=1:continue
        a=rows[0]
        if not 0<a.get("size_in_bytes",0)<=262144:continue
        p=subprocess.run(["gh","api",f"repos/{CORE}/actions/artifacts/{a['id']}/zip"],capture_output=True,timeout=20)
        if p.returncode or len(p.stdout)>262144:continue
        if a.get("digest") and a["digest"]!="sha256:"+hashlib.sha256(p.stdout).hexdigest():continue
        with zipfile.ZipFile(io.BytesIO(p.stdout)) as z:
            fs=z.infolist()
            if len(fs)!=1 or fs[0].filename!="forecast.json" or fs[0].file_size>524288:continue
            f=json.loads(z.read(fs[0]))
        if (f.get("schema")!="janus.tachyon.organic.forecast.r37.v1"
            or f.get("sha256")!=digest({k:v for k,v in f.items() if k!="sha256"})
            or f.get("producer_run")!=str(r["id"]) or f.get("producer_attempt")!="1"
            or f.get("producer_sha")!=r["head_sha"] or f.get("authority_delta")!=0
            or f.get("training_admission") is not False or f.get("horizon_seconds")!=21600
            or f.get("method")!="LAPLACE_FREQUENCY_AND_MEDIAN_NOT_NEURAL"
            or [x["workflow"] for x in f["targets"]]!=list(NAMES)
            or not stamp(r["created_at"])<=stamp(f["observed_before_utc"])<=stamp(a["created_at"])<=stamp(r["updated_at"])):continue
        end=stamp(r["updated_at"])+dt.timedelta(seconds=21660)
        return {"forecast":f,"artifact_id":a["id"],"window_end_utc":end.isoformat()}
    return None
def show(line,d):
    line("TACHYON — ЗАФИКСИРОВАННЫЕ ПРОГНОЗЫ")
    if not d:
        line("Подтверждённый артефакт прогноза не получен.");return
    f=d["forecast"]
    def percent(x):return f"{100*x:.1f}%" if type(x) in (int,float) and math.isfinite(x) and 0<=x<=1 else "нет данных"
    def sec(x):return f"{x:.1f} с" if type(x) in (int,float) and math.isfinite(x) and x>=0 else "нет данных"
    line("Прогноз #"+f["producer_run"],"| окно до UTC",d["window_end_utc"],"| статистическая база, не обученная модель")
    for x in f["targets"]:
        b=x["baseline"]
        line("  "+NAMES[x["workflow"]],"| успех workflow",percent(b["p_workflow_success"]),"| длительность",sec(b["wall_seconds"]),"| история",len(x["history"]))
    line("  Риск ухудшения Anchor кандидата:",percent(f["anchor"]["p_candidate_anchor_regression"]),"| один фиксированный экзамен")
    line("  Проверка будущих исходов: отдельная квитанция; вывод о точности пока не показан.")
