"""BTTC annual dollar-value scenarios for a hypothetical USD 150 position."""
import hashlib,json,math,subprocess,urllib.request,urllib.parse
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D, ROUND_HALF_UP
from fractions import Fraction
from pathlib import Path
import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM,AutoTokenizer
from janus_g3_two_turn_staging import BASE,REV,WEIGHTS,CONFIG,SOURCE

OUT=Path("bttc-annual-output");OUT.mkdir(exist_ok=True)
def sha(b): return hashlib.sha256(b).hexdigest()
def dump(name,x): (OUT/name).write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False)+"\n")
anchor=datetime.fromisoformat("2026-12-07T19:00:00+00:00")
assert anchor<=datetime.now(timezone.utc)
h=3_600_000;day=h*24
def ms(t): return int(t.timestamp()*1000)
E=ms(anchor); S=ms(datetime(2022,12,7,tzinfo=timezone.utc)); DE=E//day*day
receipts=[]
def fetch(interval,s,e,step):
    url="https://data-api.binance.vision/api/v3/klines?"+urllib.parse.urlencode({"symbol":"BTTCUSDT","interval":interval,"startTime":s,"endTime":e-1,"limit":1000})
    with urllib.request.urlopen(url,timeout=22) as r: raw=r.read(1500001)
    assert 0<len(raw)<=1500000
    p=json.loads(raw)
    assert [int(k[0]) for k in p]==list(range(s,e,step))
    assert all(int(k[6])==int(k[0])+step-1 and D(k[4]).is_finite() and D(k[4])>0 for k in p)
    receipts.append({"url":url,"sha256":sha(raw),"count":len(p)})
    return [k[4] for k in p]
rows=[]
for i in range(S,DE,900*day): rows+=fetch("1d",i,min(i+900*day,DE),day)
p=D(fetch("1h",E-h,E,h)[0]);cash=D(150);tokens=cash/p
dates=[datetime.fromtimestamp(t/1000,timezone.utc).date().isoformat() for t in range(S,DE,day)]
closes=list(map(D,rows));assert len(closes)>1400
daily=[closes[i+365]/closes[i]-1 for i in range(len(closes)-365)]
nonover=[closes[i+365]/closes[i]-1 for i in range(len(closes)-366,-1,-365)]
def quant(xs,z):
    x=sorted(xs);t=D(len(xs)-1)*D(z);j=int(t)
    return x[j]+(x[min(j+1,len(x)-1)]-x[j])*(t-j)
def px(x): return format(x,".12f")
def money(x): return str(x.quantize(D(".01"),rounding=ROUND_HALF_UP))
def case(pct):
    v=D(pct)/100+1
    return {"return_pct":pct,"price_usdt_per_bttc":px(p*v),"value_approx_usd":money(cash*v)}
qs=[{"quantile":k,"historical_365d_return_pct":money(100*m),"price_if_repeated_usdt":px(p*(1+m)),"value_if_repeated_usd":money(cash*(1+m))} for k in (".10",".50",".90") for m in [quant(daily,k)]]
out={"schema":"janus.g3.bttc.annual.scenarios.v1","symbol":"BTTCUSDT","venue":"Binance Spot",
     "anchor_utc":anchor.isoformat(),"target_utc":(anchor+timedelta(days=365)).isoformat(),"anchor_price_usdt":px(p),"position_usd":"150.00","token_count_approx":str(tokens),
     "assumptions":["USDT approximately 1 USD","no fees, taxes, spread, yield or new purchases","held token count unchanged"],
     "days_in_history":len(closes),"daily_overlapping_365d_windows":len(daily),"nonoverlapping_365d_windows":len(nonover),"nonoverlapping_365d_returns_pct_latest_first":[money(100*x) for x in nonover],
     "historical_quantiles_descriptive_only":qs,"recent_365d_price_return_pct":money(100*(closes[-1]/closes[-366]-1)),
     "mechanical_scenarios":[case(i) for i in (-90,-50,0,50,100)],
     "base_case_no_change_usd":money(cash),"annual_point_forecast_status":"INSUFFICIENT_TO_JUSTIFY_PREDICTIVE_POINT",
     "warning":"Historical samples overlap and are not credible calibrated future probabilities; loss up to 100% remains possible."}
dump("annual-scenarios.json",out);dump("source-receipts.json",receipts);dump("daily-closes.json",{"open_dates_utc":dates,"closes_usdt":rows});
print("JANUS_BTTC_ANNUAL",json.dumps(out),flush=True)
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



ask=("Запрос владельца: оценить, сколько через год может стоить гипотетическая позиция BTTC на 150 долларов. "
     "Ты JANUS G3. На основе JSON объясни, почему точной годовой цены нет, и назови четыре суммы из механических сценариев: падение на 90%, падение на 50%, без изменения, удвоение. "
     "Не называй прошлые частоты будущими вероятностями. Не предлагай покупать или продавать. Ответь по-русски без добавления собственных чисел.\n"+json.dumps(out,ensure_ascii=False))
ans=query_model(ask,200);dump("janus-g3-answer.json",{"base":BASE,"revision":REV,"weights":WEIGHTS,**ans});print("JANUS_BTTC_ANNUAL_G3",json.dumps({"raw":ans["raw"],"sha256":ans["raw_sha256"]},ensure_ascii=False),flush=True)
