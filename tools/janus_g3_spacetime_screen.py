"""Blind, non-IR spatial/temporal screen on public CHIME/FRB Catalog 2."""
import csv, hashlib, io, json, math, random, subprocess
from collections import defaultdict
from pathlib import Path
from urllib.request import Request, urlopen
import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer
from janus_g3_two_turn_staging import BASE, REV, WEIGHTS, CONFIG, SOURCE

OUT=Path("spacetime-output"); OUT.mkdir(exist_ok=True)
URL="https://assets.chime-frb.ca/catalogs/catalog2/releases/20251231/data/chimefrbcat2.csv"
CAT="https://chime-frb.ca/catalogs/catalog2"
SID=0.9972695663
def sha(b): return hashlib.sha256(b).hexdigest()
def dump(name,d): (OUT/name).write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
def num(r,k):
    try:
        x=float(r[k]); return x if math.isfinite(x) else None
    except (ValueError,TypeError,KeyError): return None
def flag(r,k): return str(r.get(k,"")).strip().lower() in {"true","t","yes","1","1.0"}
def sep(a,b):
    x=math.radians(b["dec"]-a["dec"]); y=math.radians(b["ra"]-a["ra"])
    z=math.sin(x/2)**2+math.cos(math.radians(a["dec"]))*math.cos(math.radians(b["dec"]))*math.sin(y/2)**2
    return math.degrees(2*math.asin(min(1,math.sqrt(max(0,z)))))
def spatial_gate(a,b):
    # Report angular separation and screen against capped catalog error radii; not a localization fit.
    e=lambda v: math.hypot(v["ra_err"],v["dec_err"])
    return min(1.,max(.15,2*math.hypot(e(a),e(b))))
def dmgate(a,b): return abs(a["dm_fitb"]-b["dm_fitb"])<=2.0
assert sep({"ra":359.9,"dec":0},{"ra":0.1,"dec":0})<0.21
with urlopen(Request(URL,headers={"User-Agent":"JANUS-COSMOS/1.0 public-research"}),timeout=45) as req:
    raw=req.read(10000001)
assert 0<len(raw)<=10000000
reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
fields=("ra","dec","ra_err","dec_err","dm_fitb","mjd_inf")
assert set(fields+("event_id","tns_name","repeater_name","excluded_flag","sidelobe_flag","sub_num"))<=set(reader.fieldnames or [])
best={}; total=0
for r in reader:
    total+=1
    if flag(r,"excluded_flag") or flag(r,"sidelobe_flag"): continue
    eid=(r["event_id"] or "").strip()
    if not eid: continue
    v={k:num(r,k) for k in fields}
    if any(x is None for x in v.values()): continue
    if not (0<=v["ra"]<360 and abs(v["dec"])<=90 and min(v["ra_err"],v["dec_err"])>=0 and v["dm_fitb"]>0 and v["mjd_inf"]>50000): continue
    v.update(event_id=eid,tns_name=r["tns_name"],repeater=(r["repeater_name"] or "").strip(),sub_num=num(r,"sub_num") or 0)
    if v["repeater"].lower() in ("none","nan","null","-","--"): v["repeater"]=""
    if eid not in best or (v["sub_num"],v["mjd_inf"])<(best[eid]["sub_num"],best[eid]["mjd_inf"]): best[eid]=v
rows=sorted(best.values(),key=lambda v:v["mjd_inf"])
new=[v for v in rows if not v["repeater"]]
known=defaultdict(list)
for v in rows:
    if v["repeater"]: known[v["repeater"]].append(v)
assert len(new)>100 and len(known)>0, (total,len(new),len(known))
pairs=[]
for i,a in enumerate(new):
    for j in range(i+1,len(new)):
        b=new[j]
        if not dmgate(a,b) or abs(a["dec"]-b["dec"])>1: continue
        dist=sep(a,b)
        if dist<=spatial_gate(a,b): pairs.append((i,j,dist))
windows=(1/24,1)
times=[v["mjd_inf"] for v in new]
def stat(ts):
    return [sum(abs(ts[j]-ts[i])<=w for i,j,_ in pairs) for w in windows]
obs=stat(times)
# Shuffle integer sidereal-day labels locally; retain phase and coarse observing season/declination.
# No exact exposure or downtime model; purely descriptive null, not a detection significance.
bins=defaultdict(list)
nights=[math.floor(t/SID) for t in times]
for i,v in enumerate(new): bins[(nights[i]//30,math.floor(v["dec"]/15))].append(i)
rng=random.Random(314159); sims=[]
for _ in range(499):
    ts=times.copy()
    for inds in bins.values():
        labels=[nights[i] for i in inds]; rng.shuffle(labels)
        for i,n in zip(inds,labels): ts[i]+=(n-nights[i])*SID
    sims.append(stat(ts))
short=[]
for i,j,ang in sorted(pairs,key=lambda p: abs(times[p[0]]-times[p[1]])):
    if abs(times[j]-times[i])>1: break
    short.append({"events":[new[i],new[j]],"dt_hours":round(abs(times[j]-times[i])*24,6),"separation_deg":round(ang,6),"dm_difference":round(abs(new[i]["dm_fitb"]-new[j]["dm_fitb"]),6)})
control={k:0 for k in ("groups","pairs","within_1h","within_24h")}
for g in known.values():
    hit=False
    for i,a in enumerate(g):
        for b in g[i+1:]:
            if not dmgate(a,b) or sep(a,b)>spatial_gate(a,b): continue
            hit=True; control["pairs"]+=1
            dt=abs(a["mjd_inf"]-b["mjd_inf"])
            control["within_1h"]+=dt<=windows[0]; control["within_24h"]+=dt<=1
    control["groups"]+=hit
out={"schema":"janus.spacetime.frb.screen.v1","catalog":CAT,"url":URL,"archive_sha256":sha(raw),"rows":total,"eligible_unique_events":len(rows),"unassociated_events":len(new),"known_repeater_groups":len(known),"eligible_spatial_DM_pairs":len(pairs),"observed_within_1h_24h":obs,
     "rough_null_mean_1h_24h":[sum(s[k] for s in sims)/len(sims) for k in range(2)],"rough_null_at_least_observed_of_499":[sum(s[k]>=obs[k] for s in sims) for k in range(2)],
     "known_repeater_positive_control":control,"unassociated_short_pairs":short,
     "limitations":["catalog-only: no raw voltage or time-resolved observation exposure verified","nearby bursts with similar dispersion may be the same natural repeater","approximate permutation null is descriptive, not a discovery p-value","no physical spacetime metric measurement; sky position plus arrival time only","no evidence for artificial origin from these statistics"]}
dump("screen.json",out); (OUT/"chimefrbcat2.csv").write_bytes(raw)
print("JANUS_SPACETIME_SCREEN",json.dumps({k:v for k,v in out.items() if k!="unassociated_short_pairs"}),flush=True)
root=Path("candidate")
adapter=root/"research/weights/g3"/WEIGHTS
assert subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()==SOURCE
assert sha((adapter/"adapter_model.safetensors").read_bytes())==WEIGHTS
assert sha((adapter/"adapter_config.json").read_bytes())==CONFIG
torch.set_num_threads(4)
tk=AutoTokenizer.from_pretrained(BASE,revision=REV,trust_remote_code=False)
base=AutoModelForCausalLM.from_pretrained(BASE,revision=REV,trust_remote_code=False,use_safetensors=True,torch_dtype=torch.float32).to("cpu").eval()
assert base.config._commit_hash==REV
model=PeftModel.from_pretrained(base,str(adapter),is_trainable=False).eval()
model.requires_grad_(False)
def enc(text):
    return tk.apply_chat_template([{"role":"system","content":"Ты JANUS G3. Используй только приведённые измерения. Не выдумывай координаты, анализ и доказательства."},{"role":"user","content":text}],tokenize=True,add_generation_prompt=True,return_tensors="pt")
def query_model(text,max_new_tokens):
    ids=enc(text)
    assert ids.shape[1]<4096
    with torch.inference_mode():
        seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=max_new_tokens,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
    tokens=seq[0,ids.shape[1]:].tolist()
    raw=tk.decode(tokens,skip_special_tokens=True,clean_up_tokenization_spaces=False)
    return {"prompt":text,"raw":raw,"raw_sha256":sha(raw.encode()),"tokens":tokens}

summary={**out,"unassociated_short_pairs":short[:2]}
ask=("Прямое поручение владельца: больше не ищи по ИК-цвету. Самостоятельно ищи пространственно-временные флуктуации в открытых данных, без заданных координат: согласованные отклонения по положению на небе и времени. "
     "Это данные первого радиоэксперимента CHIME. Они не измеряют метрику пространства-времени. Сравни с известными повторителями и инструментальной периодичностью. "
     "Если искусственное происхождение не отличимо от естественного, скажи это прямо. Не используй высокий SNR, повторяемость или отсутствие отметки в каталоге как доказательство искусственности. Назови один следующий проверяемый тест. Ответь по-русски.\n"
     +json.dumps(summary,ensure_ascii=False))
result=query_model(ask,145)
dump("janus-answer.json",{"model":BASE,"revision":REV,"weights":WEIGHTS,**result})
print("JANUS_SPACETIME_ANSWER",json.dumps({"raw":result["raw"],"sha256":result["raw_sha256"]},ensure_ascii=False),flush=True)
