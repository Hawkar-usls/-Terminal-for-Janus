"""Preregister a BTTC/USDT 168-hour research forecast and ask pinned JANUS G3."""
import csv,hashlib,io,json,math,subprocess,urllib.request,urllib.parse,zipfile
from pathlib import Path
from datetime import datetime,timedelta,timezone
from statistics import median,mean
import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM,AutoTokenizer
from janus_g3_two_turn_staging import BASE,REV,WEIGHTS,CONFIG,SOURCE

OUT=Path("bttc-forecast-output");OUT.mkdir(exist_ok=True)
def sha(b): return hashlib.sha256(b).hexdigest()
def dump(name,x): (OUT/name).write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+"\n")
def get(url,maxbytes):
    with urllib.request.urlopen(url,timeout=18) as r: b=r.read(maxbytes+1)
    if not 0<len(b)<=maxbytes: raise ValueError("size")
    return b
CUTOFF=datetime.fromisoformat("2026-12-07T18:00:00+00:00")
assert datetime.now(timezone.utc)>=CUTOFF
H=3600000
MS=int(CUTOFF.timestamp()*1000)
N=120*24
start=MS-N*H
expected=list(range(start,MS,H))
by={};receipts=[]
def add(rows,step=1):
    for row in rows:
        t=int(row[0])//step
        if t not in valid: continue
        is_us=step==1000
        close_t=int(row[6]); assert close_t==(t+H)*step-1
        a=[float(row[i]) for i in (1,2,3,4,5,7)]
        assert all(math.isfinite(x) for x in a) and min(a[:4])>0 and a[1]>=max(a[0],a[3]) and a[2]<=min(a[0],a[3]) and min(a[4:])>=0
        if t in by: assert by[t]==a
        by[t]=a
valid=set(expected)
for first in range(start,MS,960*H):
    last=min(first+960*H,MS)
    url="https://data-api.binance.vision/api/v3/klines?"+urllib.parse.urlencode({"symbol":"BTTCUSDT","interval":"1h","startTime":first,"endTime":last-1,"limit":960})
    try:
        bb=get(url,1_200_000);rs=json.loads(bb)
        assert [int(r[0]) for r in rs]==list(range(first,last,H))
        add(rs);receipts.append({"url":url,"sha256":sha(bb),"rows":len(rs)})
    except Exception as e:
        receipts.append({"url":url,"status":type(e).__name__})
# Fall back to checksummed monthly/daily archives for missing completed UTC days.
def archive(period,fmt):
    f="BTTCUSDT-1h-"+fmt
    url=f"https://data.binance.vision/data/spot/{period}/klines/BTTCUSDT/1h/{f}.zip"
    bb=get(url,2_000_000);assert sha(bb)==get(url+".CHECKSUM",1024).decode().split()[0].lower()
    with zipfile.ZipFile(io.BytesIO(bb)) as z, z.open(f+".csv") as a:
        rs=list(csv.reader(io.TextIOWrapper(a)))
    add(rs,1000);receipts.append({"url":url,"sha256":sha(bb),"rows":len(rs)})
if len(by)!=N:
    days=sorted({datetime.fromtimestamp(t/1000,timezone.utc).date() for t in expected if t not in by})
    for month in sorted({d.strftime("%Y-%m") for d in days if d.strftime("%Y-%m")<CUTOFF.strftime("%Y-%m")}):
        try: archive("monthly",month)
        except Exception as e: receipts.append({"period":month,"status":type(e).__name__})
    for day in days:
        if day>=CUTOFF.date(): continue
        if any(t not in by and datetime.fromtimestamp(t/1000,timezone.utc).date()==day for t in expected):
            try: archive("daily",day.isoformat())
            except Exception as e: receipts.append({"period":str(day),"status":type(e).__name__})
# If API omitted the current partial UTC day, use the latest contiguous completed sequence ending before the cutoff.
assert by
end=max(by)+H
beg=max(start,end-N*H)
while beg not in by and beg<end: beg+=H
if any(t not in by for t in range(beg,end,H)):
    j=end-H
    while j-H in by: j-=H
    beg=j
assert end-beg>=100*24*H
times=list(range(beg,end,H))
v=[by[t] for t in times]; p=[a[3] for a in v]; P=p[-1]
anchor=datetime.fromtimestamp(end/1000,timezone.utc)
assert CUTOFF-anchor<=timedelta(hours=24)
w=168
def q(v,x):
    v=sorted(v);i=(len(v)-1)*x;j=math.floor(i);return v[j]+(v[min(j+1,len(v)-1)]-v[j])*(i-j)
anchors=list(range(len(p)-1-w,0,-24))
hist=[p[t+w]/p[t]-1 for t in anchors]
nonover=[p[t+w]/p[t]-1 for t in range(len(p)-1-w,0,-w)]
methods={"no_change":lambda i:0.,"recent_week_momentum":lambda i:p[i]/p[i-w]-1,
         "trailing_four_week_drift":lambda i:median([p[i-j*w]/p[i-(j+1)*w]-1 for j in range(4)])}
tests=list(range(len(p)-1-w,4*w-1,-w))
scores={m:round(mean(abs(f(i)-(p[i+w]/p[i]-1))*100 for i in tests),4) for m,f in methods.items()}
quant={str(x):round(q(hist,x)*100,4) for x in (.1,.25,.5,.75,.9)}
def px(x): return format(x,".11f")
def rng(a,b): return [px(P*(1+q(hist,k))) for k in (a,b)]
r={"schema":"janus.g3.bttc.forecast.v1","symbol":"BTTCUSDT","venue":"Binance Spot","as_of_candle_close_utc":anchor.isoformat(),"target_candle_close_utc":(anchor+timedelta(hours=w)).isoformat(),"hour_count":len(v),"start_utc":datetime.fromtimestamp(beg/1000,timezone.utc).isoformat(),
   "anchor_usdt":px(P),"point_baseline_usdt":px(P),"historical_scenario_50_usdt":rng(.25,.75),"historical_scenario_80_usdt":rng(.1,.9),
   "recent_price_change_pct":{"24h":round(100*(P/p[-25]-1),4),"7d":round(100*(P/p[-169]-1),4)},
   "recent_7d_low_high_usdt":[px(min(x[2] for x in v[-w:])),px(max(x[1] for x in v[-w:]))],
   "recent_24h_quote_volume_usdt":round(sum(t[5] for t in v[-24:]),2),
   "historical_7d_return_quantiles_pct":quant,"overlapping_7d_windows":len(hist),"nonoverlap_7d_windows":len(nonover),
   "observed_historical_7d_outcomes":{"up":sum(x>1e-10 for x in hist),"flat":sum(abs(x)<=1e-10 for x in hist),"down":sum(x< -1e-10 for x in hist)},
   "walk_forward_nonoverlapping_folds":len(tests),"walk_forward_MAE_percentage_points":scores,
   "notes":["Ranges describe historical moves, not calibrated probabilities of future prices.","Execution and fees not modelled; no trading or recommendations.","Fixed 168-hour horizon at candle boundary; no prices after the cutoff were used."]}
dump("forecast.json",r);dump("source-receipts.json",receipts);dump("source-hourly.json",{"utc_open_ms":times,"columns":["open","high","low","close","base_volume","quote_volume"],"rows":v})
print("JANUS_BTTC_FORECAST",json.dumps(r),flush=True)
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


ask=("Ты экспериментальная модель JANUS G3. Задача владельца: проанализируй BTTC/USDT на 168 часов по таблице. "
     "Дай краткий вывод по-русски: базовый сценарий, диапазон, риск. Назови цены в USDT за BTTC. Цены и границы только копируй из таблицы; MAE это ошибка в процентных пунктах, меньше лучше. "
     "Если убедительного прогностического преимущества нет, так и скажи. Не давай рекомендаций покупать или продавать.\n"+json.dumps(r,ensure_ascii=False))
ans=query_model(ask,180);dump("janus-g3-answer.json",{"base":BASE,"revision":REV,"weights":WEIGHTS,**ans});print("JANUS_BTTC_G3",json.dumps({"raw":ans["raw"],"sha256":ans["raw_sha256"]},ensure_ascii=False),flush=True)
