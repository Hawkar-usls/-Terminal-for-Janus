#!/usr/bin/env python3
"""No input targets. G3 selects a predeclared search mode; tools query IRSA and rank."""
import concurrent.futures as cf, hashlib, io, json, math, subprocess, sys
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
from astropy.io import ascii, fits
from astropy.wcs import WCS
import numpy as np
import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer
from janus_g3_two_turn_staging import BASE, REV, WEIGHTS, CONFIG, SOURCE

OUT=Path("blind-technosignature-output")
OUT.mkdir(exist_ok=True)
batch=json.loads(Path("research/technosignature/current-batch.json").read_text())
assert set(batch)=={"schema","round","date_utc"}
assert batch["schema"]=="janus.technosignature.batch.v1"
assert type(batch["round"]) is int and 1 <= batch["round"] <= 4096
import datetime
assert datetime.date.fromisoformat(batch["date_utc"]).isoformat()==batch["date_utc"]
(OUT/"batch.json").write_text(json.dumps(batch,indent=2)+"\n")
def sha(data): return hashlib.sha256(data).hexdigest()
def dump(name,data): (OUT/name).write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n")
def get(url, cap):
    with urlopen(url,timeout=18) as r: b=r.read(cap+1)
    if not b or len(b)>cap: raise ValueError("archive response empty or beyond byte cap")
    return b
def tbl(b):
    s=b.decode()
    if "<VOTABLE" in s or "<html" in s.lower(): raise ValueError(s[:550])
    return ascii.read(s.splitlines(),format="ipac",guess=False)
def rowval(r,k):
    try:
        x=float(r[k])
        return x if math.isfinite(x) else None
    except (ValueError,TypeError,KeyError): return None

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
    return tk.apply_chat_template([{"role":"system","content":"You are JANUS. Report evidence and distinguish anomalies from genuine artificial origin."},{"role":"user","content":text}],tokenize=True,add_generation_prompt=True,return_tensors="pt")
def query_model(text,max_new_tokens):
    ids=enc(text)
    assert ids.shape[1]<4096
    with torch.inference_mode():
        seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=max_new_tokens,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
    tokens=seq[0,ids.shape[1]:].tolist()
    raw=tk.decode(tokens,skip_special_tokens=True,clean_up_tokenization_spaces=False)
    return {"prompt":text,"raw":raw,"raw_sha256":sha(raw.encode()),"tokens":tokens}
modes={
 "A": {"description":"seek red W2-W3 and W2-W4 jointly, equal weight","w":[0.5,0.5]},
 "B": {"description":"prioritize the red W2-W4 color, potentially cooler excess","w":[0.25,0.75]},
 "C": {"description":"prioritize the red W2-W3 color, potentially warmer excess","w":[0.75,0.25]}}
plan="Direct research task: search for possible engineered structures in open astronomical data, without supplied candidate positions. Choose the AllWISE mid-infrared search strategy before seeing any results. A equal weight W2-W3 and W2-W4; B prioritize W2-W4; C prioritize W2-W3. Answer with one letter."
ids=enc(plan)
token_ids={k:tk.encode(k,add_special_tokens=False) for k in modes}
assert all(len(v)==1 for v in token_ids.values())
with torch.inference_mode(): logits=model(ids,attention_mask=torch.ones_like(ids)).logits[0,-1]
scores={k:float(logits[v[0]]) for k,v in token_ids.items()}
assert all(math.isfinite(v) for v in scores.values())
chosen=max(scores,key=scores.get)
dump("model-search-choice.json",{"prompt":plan,"mode_logits":scores,"chosen":chosen,"modes":modes,"decision_method":"constrained single-token argmax before archive access","known_candidate_coordinates_supplied":False})

# Fixed search footprint, not target selection; no Hephaistos directions.
legacy={(25,45),(85,35),(145,48),(205,42),(265,-45),(325,-48)}
def make_fields():
    assert math.gcd(7919,43560)==1
    for k in range(43560):
        key=(7919*k+15439)%43560
        p=(key%360,key//360-60)
        if p not in legacy: yield p
first=(batch["round"]-1)*6
import itertools
cones=list(itertools.islice(make_fields(),first,first+6))
assert len(cones)==6
print("JANUS_SEARCH_BATCH "+json.dumps({**batch,"fields_deg":cones,"radius_arcsec":900}),flush=True)
cols="designation,ra,dec,w1mpro,w2mpro,w3mpro,w4mpro,w2snr,w3snr,w4snr,cc_flags,ext_flg"
def region(entry):
    i,(ra,dec)=entry
    params={"catalog":"allwise_p3as_psd","spatial":"Cone","objstr":f"{ra} {dec:+d}","radius":"900","radunits":"arcsec","outfmt":"1","outrows":"15000","selcols":cols}
    url="https://irsa.ipac.caltech.edu/cgi-bin/Gator/nph-query?"+urlencode(params)
    try:
        b=get(url,4200000)
        (OUT/f"allwise-region-{i}.tbl").write_bytes(b)
        t=tbl(b)
        assert {"designation","ra","dec","w2mpro","w3mpro","w4mpro","cc_flags","ext_flg"}<=set(t.colnames),t.colnames
        results=[]
        for r in t:
            v={k:rowval(r,k) for k in ("ra","dec","w2mpro","w3mpro","w4mpro","w2snr","w3snr","w4snr","ext_flg")}
            if any(x is None for x in v.values()) or min(v["w2snr"],v["w3snr"],v["w4snr"])<5: continue
            if str(r["cc_flags"]).strip()!="0000" or v["ext_flg"]!=0: continue
            c3=v["w2mpro"]-v["w3mpro"]; c4=v["w2mpro"]-v["w4mpro"]
            results.append({**v,"designation":str(r["designation"]).strip(),"w2_minus_w3":c3,"w2_minus_w4":c4,
                            "rank_score":modes[chosen]["w"][0]*c3+modes[chosen]["w"][1]*c4,"region":i})
        return {"region":i,"url":url,"rows":len(t),"quality_pass":len(results),"sha256":sha(b),"status":"PASS"},results
    except Exception as e:
        return {"region":i,"url":url,"status":"HOLD","error":str(e)},[]
with cf.ThreadPoolExecutor(max_workers=3) as ex:
    results=list(ex.map(region,enumerate(cones)))
regions=[x[0] for x in results]
ranked=sorted({r["designation"]:r for _,rr in results for r in rr}.values(),key=lambda r:(-r["rank_score"],r["designation"]))
shortlist=ranked[:5]
dump("archive-search.json",{"regions":regions,"chosen_mode":chosen,"quality_gate":"W2,W3,W4 SNR>=5; cc_flags=0000; ext_flg=0","shortlist":shortlist,"matched_objects":len(ranked),"confirmed_artificial":False,"batch":batch})
print("JANUS_BLIND_SEARCH "+json.dumps({"chosen_mode":chosen,"rows":sum(r.get("rows",0) for r in regions),"regions":regions,"shortlist":shortlist},ensure_ascii=False),flush=True)
def inspect_target(r):
    p=f"{r['ra']},{r['dec']}"
    record={"designation":r["designation"],"ra":r["ra"],"dec":r["dec"],"images":[]}
    try:
        gp={"-source":"I/355/gaiadr3","-c":f"{r['ra']} {r['dec']:+}","-c.rs":"3","-out":"Source,RA_ICRS,DE_ICRS,Plx,e_Plx"}
        gu="https://vizier.cfa.harvard.edu/viz-bin/asu-tsv?"+urlencode(gp)
        gb=get(gu,100000)
        record["gaia_query"]=gu
        record["gaia_response_sha256"]=sha(gb)
        record["gaia_rows"]= [x.split("\t") for x in gb.decode().splitlines() if x.strip().split("\t")[0].strip().isdigit()][:8]
    except Exception as e: record["gaia_hold"]=str(e)
    base_url="https://irsa.ipac.caltech.edu/ibe"
    try:
        meta=tbl(get(base_url+"/search/wise/allwise/p3am_cdd?"+urlencode({"POS":p}),500000))
        tiles={int(x["band"]):str(x["coadd_id"]).strip() for x in meta}
        import gzip,re
        for band in (3,4):
            c=tiles.get(band,"")
            if not re.fullmatch(r"[0-9]{4}[pm][0-9]{3}_[a-z0-9]+",c): continue
            url=f"{base_url}/data/wise/allwise/p3am_cdd/{c[:2]}/{c[:4]}/{c}/{c}-w{band}-int-3.fits?center={p}&size=60pix"
            item={"band":band,"url":url}
            try:
                b=get(url,2000000)
                if b[:2]==bytes([31,139]):
                    with gzip.GzipFile(fileobj=io.BytesIO(b)) as f: b=f.read(2000001)
                assert len(b)<=2000000 and b[:6]==b"SIMPLE",repr(b[:180])
                with fits.open(io.BytesIO(b)) as h:
                    a=h[0].data
                    x,y=WCS(h[0].header).celestial.all_world2pix([[r["ra"],r["dec"]]],0)[0]
                    assert a.ndim==2 and 0<=x<a.shape[1] and 0<=y<a.shape[0] and np.isfinite(a).any()
                f=f"{r['designation']}-W{band}.fits".replace(" ","_")
                assert re.fullmatch(r"[A-Za-z0-9_+.\-]+",f)
                (OUT/f).write_bytes(b)
                item.update(status="FITS_WCS_PASS",sha256=sha(b),file=f)
            except Exception as ex: item.update(status="HOLD",error=str(ex))
            record["images"].append(item)
    except Exception as e: record["atlas_hold"]=str(e)
    return record
with cf.ThreadPoolExecutor(max_workers=3) as ex:
    evidence=list(ex.map(inspect_target,shortlist[:3]))
dump("followup-evidence.json",evidence)
ask="Янус, какой из найденных тобой источников стоит проверить как возможную техносигнатуру? Назови точный ID, координаты и наблюдаемый признак. Дай минимум два естественных объяснения и один способ отличить их от искусственного источника. Если ничего не найдено или есть только цветовой отбор, явно скажи, что искусственность не подтверждена. Не выдумывай источники. Данные: "+json.dumps({"ranked":shortlist[:3],"independent_checks":[{"id":x["designation"],"gaia_count":len(x["gaia_rows"]) if "gaia_rows" in x else None,"verified_images":[y["band"] for y in x["images"] if y.get("status")=="FITS_WCS_PASS"]} for x in evidence]},ensure_ascii=False,separators=(",",":"))
result=query_model(ask,190)
dump("janus-search-answer.json",{"model":BASE,"revision":REV,"weights":WEIGHTS,"checkpoint":"JANUS G3 experimental","search_strategy_selected_by_g3":chosen,"query_origins":"public IRSA AllWISE; no user-selected targets","coordinate_frame":"AllWISE Eq J2000","independent_artificial_origin_confirmed":False,**result})
print("JANUS_BLIND_ANSWER "+json.dumps({"raw":result["raw"],"sha256":result["raw_sha256"],"selected":len(shortlist),"verified_fits":sum(y.get("status")=="FITS_WCS_PASS" for x in evidence for y in x["images"])},ensure_ascii=False),flush=True)
