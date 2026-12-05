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
cols="designation,ra,dec,w1mpro,w2mpro,w3mpro,w4mpro,w2snr,w3snr,w4snr,cc_flags,ext_flg,nb,na,w4nm,w4m"
CONTROL={"designation":"J210433.59+475337.4","gaia_dr3":"2165426750054773888","nb":3,"na":1,"w4nm":1,"w4m":33,"published_yso_score":0.9726,
         "report":"https://github.com/Hawkar-usls/Janus-Cosmos/blob/fc8baf905840b4d6fb65a50988a35f6cf62cd68c/research/J210433.59%2B475337.4/REPORT.md"}
def screen_frame_fit(r):
    return (r["nb"]==1 and r["na"]==0 and r["w4nm"]>=3 and r["w4m"]>0 and r["w4nm"]/r["w4m"]>=0.10)
assert not screen_frame_fit(CONTROL)
assert screen_frame_fit({"nb":1,"na":0,"w4nm":5,"w4m":20})
assert not screen_frame_fit({"nb":1,"na":0,"w4nm":2,"w4m":20})
def gal_lat(ra,dec):
    a,d,a0,d0=map(math.radians,(ra,dec,192.85948,27.12825))
    q=math.sin(d)*math.sin(d0)+math.cos(d)*math.cos(d0)*math.cos(a-a0)
    return math.degrees(math.asin(max(-1.0,min(1.0,q))))
assert abs(gal_lat(316.1399779,47.8937395)-0.621)<0.01
POLICY={"version":"post-YSO-control-v2","min_abs_glat_deg":15,"min_w4_frame_detections":3,"min_w4_frame_fraction":0.10,
        "instrument_gate":"nb=1, na=0 plus W4 minimum repeatability; prioritization only, not a physical rejection of faint coadds",
        "published_natural_class_gate":"exact AllWISE ID in Marton II/360; strongest natural class probability >=0.9; model estimate, not spectrum",
        "reference_control":CONTROL}
def region(entry):
    i,(ra,dec)=entry
    params={"catalog":"allwise_p3as_psd","spatial":"Cone","objstr":f"{ra} {dec:+d}","radius":"900","radunits":"arcsec","outfmt":"1","outrows":"15000","selcols":cols}
    url="https://irsa.ipac.caltech.edu/cgi-bin/Gator/nph-query?"+urlencode(params)
    try:
        b=get(url,4200000)
        (OUT/f"allwise-region-{i}.tbl").write_bytes(b)
        t=tbl(b)
        assert {"designation","ra","dec","w2mpro","w3mpro","w4mpro","cc_flags","ext_flg","nb","na","w4nm","w4m"}<=set(t.colnames),t.colnames
        results=[]
        rejected={"baseline":0,"known_control":0,"crowding_prior":0,"blend_or_w4":0}
        for r in t:
            v={k:rowval(r,k) for k in ("ra","dec","w2mpro","w3mpro","w4mpro","w2snr","w3snr","w4snr","ext_flg","nb","na","w4nm","w4m")}
            if any(x is None for x in v.values()) or min(v["w2snr"],v["w3snr"],v["w4snr"])<5:
                rejected["baseline"]+=1; continue
            if str(r["cc_flags"]).strip()!="0000" or v["ext_flg"]!=0:
                rejected["baseline"]+=1; continue
            if str(r["designation"]).strip()==CONTROL["designation"]:
                rejected["known_control"]+=1; continue
            v["gal_b_deg"]=gal_lat(v["ra"],v["dec"])
            if abs(v["gal_b_deg"])<15:
                rejected["crowding_prior"]+=1; continue
            if not screen_frame_fit(v):
                rejected["blend_or_w4"]+=1; continue
            c3=v["w2mpro"]-v["w3mpro"]; c4=v["w2mpro"]-v["w4mpro"]
            results.append({**v,"designation":str(r["designation"]).strip(),"w2_minus_w3":c3,"w2_minus_w4":c4,
                            "rank_score":modes[chosen]["w"][0]*c3+modes[chosen]["w"][1]*c4,"region":i})
        return {"region":i,"url":url,"rows":len(t),"quality_pass":len(results),"rejected":rejected,"sha256":sha(b),"status":"PASS"},results
    except Exception as e:
        return {"region":i,"url":url,"status":"HOLD","error":str(e)},[]
with cf.ThreadPoolExecutor(max_workers=3) as ex:
    results=list(ex.map(region,enumerate(cones)))
regions=[x[0] for x in results]
ranked=sorted({r["designation"]:r for _,rr in results for r in rr}.values(),key=lambda r:(-r["rank_score"],r["designation"]))
def natural_catalog(r):
    p={"-source":"II/360/catalog","-c":f"{r['ra']} {r['dec']:+}","-c.rs":"10","-out":"AllWISE,Source,LY,SY,LE,LEG"}
    url="https://vizier.cfa.harvard.edu/viz-bin/asu-tsv?"+urlencode(p)
    try:
        raw=get(url,100000)
        assert b"I/360" in raw and b"Marton" in raw, "unexpected VizieR response"
        lines=[x.split("\t") for x in raw.decode().splitlines() if x.lstrip().startswith("J")]
        matches=[x for x in lines if len(x)>=6 and x[0].strip()==r["designation"]]
        if len(matches)>1: return {"status":"AMBIGUOUS_MATCH","url":url,"sha256":sha(raw)}
        if not matches: return {"status":"NO_EXACT_MATCH_NOT_NOVELTY","url":url,"sha256":sha(raw)}
        m=matches[0]
        probabilities={}
        for label,val in zip(("LY","SY","LE","LEG"),m[2:]):
            try:
                p=float(val)
                if 0<=p<=1: probabilities[label]=p
            except ValueError: pass
        status="CATALOG_NATURAL_CLASS_DEPRIORITIZED" if max(probabilities.values(),default=-1)>=0.9 else "MATCH_UNRESOLVED"
        return {"status":status,"url":url,"sha256":sha(raw),"probabilities":probabilities,"gaia_dr2":m[1].strip()}
    except Exception as e:
        return {"status":"CATALOG_CHECK_UNAVAILABLE","url":url,"reason":str(e)}
with cf.ThreadPoolExecutor(max_workers=3) as ex:
    checks=list(ex.map(natural_catalog,ranked[:8]))
crosschecked=[{**r,"natural_catalog":check} for r,check in zip(ranked,checks)]
shortlist=[r for r in crosschecked if r["natural_catalog"]["status"] in {"NO_EXACT_MATCH_NOT_NOVELTY","MATCH_UNRESOLVED"}][:5]
dump("catalog-veto.json",{"policy":POLICY,"checked":crosschecked,"shortlist":shortlist})
print("JANUS_FILTER_V2 "+json.dumps({"round":batch["round"],"instrument_quality_pass":len(ranked),"catalog_checked":len(checks),
 "catalog_deprioritized":sum(x["status"]=="CATALOG_NATURAL_CLASS_DEPRIORITIZED" for x in checks),"catalog_unavailable":sum(x["status"]=="CATALOG_CHECK_UNAVAILABLE" for x in checks)},ensure_ascii=False),flush=True)
dump("archive-search.json",{"regions":regions,"chosen_mode":chosen,"quality_gate":"W2,W3,W4 SNR>=5; cc_flags=0000; ext_flg=0","followup_policy":POLICY,"shortlist":shortlist,"matched_objects":len(ranked),"confirmed_artificial":False,"batch":batch})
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
dump("janus-search-answer.json",{"model":BASE,"revision":REV,"weights":WEIGHTS,"checkpoint":"JANUS G3 experimental","search_strategy_selected_by_g3":chosen,"query_origins":"public IRSA AllWISE; no user-selected targets","coordinate_frame":"AllWISE Eq J2000","independent_artificial_origin_confirmed":False,"screening_policy_version":POLICY["version"],**result})
print("JANUS_BLIND_ANSWER "+json.dumps({"raw":result["raw"],"sha256":result["raw_sha256"],"selected":len(shortlist),"verified_fits":sum(y.get("status")=="FITS_WCS_PASS" for x in evidence for y in x["images"])},ensure_ascii=False),flush=True)
