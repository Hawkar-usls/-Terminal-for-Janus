"""Cross-instrument coarse timing control; no artificial-origin inference."""
import csv, hashlib, io, json, math, re
from pathlib import Path
from html import unescape
from urllib.request import Request, urlopen

OUT=Path("spacetime-output"); OUT.mkdir(exist_ok=True)
URL="https://assets.chime-frb.ca/catalogs/catalog2/releases/20251231/data/chimefrbcat2.csv"
CAT="https://chime-frb.ca/catalogs/catalog2"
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
    v["bonsai_dm"]=num(r,"bonsai_dm")
    v.update(event_id=eid,tns_name=r["tns_name"],repeater=(r["repeater_name"] or "").strip(),sub_num=num(r,"sub_num") or 0)
    if v["repeater"].lower() in ("none","nan","null","-","--"): v["repeater"]=""
    if eid not in best or (v["sub_num"],v["mjd_inf"])<(best[eid]["sub_num"],best[eid]["mjd_inf"]): best[eid]=v
rows=sorted(best.values(),key=lambda v:v["mjd_inf"])
DSA="https://code.deepsynoptic.org/dsa110-archive/"
PAPER="https://arxiv.org/html/2611.28250v1#S2.T1"
with urlopen(Request(DSA,headers={"User-Agent":"JANUS-COSMOS/1.0 public-research"}),timeout=45) as req:
    dsa_raw=req.read(12000001)
assert 0<len(dsa_raw)<=12000000
widgets=re.findall(r'<script type="application/json" data-for="[^"]+">([\s\S]*?)</script>',dsa_raw.decode("utf-8"))
tables=[]
for w in widgets:
    x=json.loads(w).get("x",{})
    if isinstance(x,dict) and all(k in x.get("container","") for k in ("Internal Name","MJD","PosErr","First Publication")):
        tables.append(x)
assert len(tables)==1
cols=tables[0]["data"]
assert len(cols)==13 and len({len(c) for c in cols})==1 and len(cols[0])>20
# Author labels (CHIME then DSA) are consulted only after blind ranking.
pairs=["20220207A/C","20220310A/F","20220506A/D","20221113E/A","20221203B/A",
       "20230307C/A","20230325A/C","20230814C/B","20230913F/G","20240122A/E",
       "20240203A/D","20240229E/A","20220726B/A","20230712H/A"]
published={"FRB"+p[:8]+p[-1]:"FRB"+p[:9] for p in pairs}
published["FRB20220319D"]=None  # not reported to TNS by CHIME
def norm(s):
    return re.sub(r"\s+","",s or "").upper()
dsa=[]
for _,internal,mjd,dm,width,snr,ra,dec,err,notes,version,doi,_ref in zip(*cols):
    names=re.findall(r"FRB\s*(\d{8}[A-Z]+)\b",str(notes),flags=re.I)
    if not names or any(not isinstance(v,(int,float)) or not math.isfinite(v)
                        for v in (mjd,dm,width,snr,ra,dec,err)):
        continue
    if not (mjd>50000 and dm>0 and 0<=ra<360 and abs(dec)<=90 and err>0):
        continue
    link=re.search(r"https://doi\.org/[^ >\"']+",unescape(doi or ""))
    dsa.append(dict(name="FRB"+names[0].upper(),internal=internal,mjd=mjd,dm=dm,width_ms=width,
                    ra=ra,dec=dec,err_arcsec=err,doi=link.group(0) if link else None))
assert len({x["internal"] for x in dsa})==len(dsa)>20
# Convert DSA's 1530 MHz topocentric times to infinite frequency. CHIME mjd_inf
# is also topocentric, but at another station. Do not equate station frames:
# 43 ms covers the full Earth diameter light time. Within our 150 ms screening
# window, the remainder allows catalog reporting / burst-peak differences.
# This intentionally does not correct station clocks, perform a barycentric
# reduction, or reproduce the paper's narrow co-detection criterion.
def correction(dm):
    return 0.004148808*dm/(1.53**2)
assert 1.7<correction(1000)<1.9
def find(d,shift=0.0):
    ranked=[]
    for c in rows:
        dt=86400*(d["mjd"]+shift-c["mjd_inf"])-correction(d["dm"])
        if abs(dt)>0.150: continue
        search_dm=c["bonsai_dm"] if c["bonsai_dm"] is not None else c["dm_fitb"]
        dm=abs(d["dm"]-search_dm)
        if dm>2: continue
        angular=sep(c,d)
        radius=min(1.,max(.10,3*math.hypot(c["ra_err"],c["dec_err"],d["err_arcsec"]/3600)))
        if angular>radius: continue
        ranked.append(dict(chime_name=norm(c["tns_name"]),chime_id=c["event_id"],
                           dt_s=round(dt,6),delta_dm=round(dm,6),separation_deg=round(angular,6),
                           chime_ra=c["ra"],chime_dec=c["dec"],chime_dm=c["dm_fitb"],
                           chime_mjd_inf=c["mjd_inf"]))
    return sorted(ranked,key=lambda r:(abs(r["dt_s"]),r["separation_deg"]))
results=[{"dsa":d,"matches":find(d)} for d in dsa]
chime_names={norm(c["tns_name"]) for c in rows}; dsa_names={d["name"] for d in dsa}
labelled=[{"dsa":d,"chime":c,"has_dsa":d in dsa_names,"has_chime":c in chime_names}
          for d,c in published.items()]
in_scope=[a for a in labelled if a["has_dsa"] and a["has_chime"]]
assert in_scope,"No published controls are present in both public tables"
got={(r["dsa"]["name"],m["chime_name"]) for r in results for m in r["matches"]}
missing=[a for a in in_scope if (a["dsa"],a["chime"]) not in got]
# Post-selection audit: diagnose false negatives against two reference localizations.
# Table 1 values are reference measurements, never used to widen blind ranking.
reference={"FRB20230307A":(15*(11+51/60+7.52/3600),71+41/60+44.3/3600,610.577),
           "FRB20230814B":(15*(22+23/60+53.94/3600),73+1/60+33.26/3600,696.50)}
diagnostics=[]
for label in missing:
    for d in (r for r in dsa if r["name"]==label["dsa"]):
        for c in (r for r in rows if norm(r["tns_name"])==label["chime"]):
            dt=86400*(d["mjd"]-c["mjd_inf"])-correction(d["dm"])
            dm=abs(d["dm"]-(c["bonsai_dm"] if c["bonsai_dm"] is not None else c["dm_fitb"]))
            angular=sep(c,d)
            radius=min(1.,max(.10,3*math.hypot(c["ra_err"],c["dec_err"],d["err_arcsec"]/3600)))
            ref=reference.get(label["dsa"])
            item=dict(dsa=d["name"],chime=label["chime"],dsa_primary_data=d["doi"],chime_event_id=c["event_id"],
                      dt_topocentric_s=round(dt,6),search_dm_delta=round(dm,6),separation_deg=round(angular,6),
                      allowed_radius_deg=round(radius,6),failed_gates=[key for key,ok in
                          (("TIME",abs(dt)<=.150),("DM",dm<=2),("POSITION",angular<=radius)) if not ok])
            if ref:
                loc=dict(ra=ref[0],dec=ref[1])
                item.update(reference=loc|{"dm_fit":ref[2],"source":PAPER},
                            chime_offset_from_reference_deg=round(sep(c,loc),6),
                            dsa_offset_from_reference_deg=round(sep(d,loc),6))
            diagnostics.append(item)
out=dict(schema="janus.spacetime.chime_dsa.coarse.v1",sources={"chime":URL,"dsa":DSA,"labels":PAPER},
         hashes={"chime":sha(raw),"dsa":sha(dsa_raw)},chime_rows=len(rows),dsa_widget_rows=len(cols[0]),
         dsa_named_valid=len(dsa),coincidences=sum(map(lambda r:len(r["matches"]),results)),
         positive_control={"published":labelled,"public_in_scope":len(in_scope),
                           "recovered":len(in_scope)-len(missing),"misses":missing},
         sidereal_shift_negative_controls={str(k):sum(len(find(d,k*0.9972695663)) for d in dsa)
                                           for k in (-7,-2,-1,1,2,7)},
         false_negative_reference_diagnostics=diagnostics,
         unlabelled_coincidences=sorted([list(pair) for pair in got if published.get(pair[0])!=pair[1]]),
         matches=[r for r in results if r["matches"]],
         limitations=["Coarse 150 ms topocentric screen after dispersion correction, not common-frame precision timing.",
                      "Calendar shifts are coding negative controls only; no verified joint observing windows.",
                      "Preselected FRB catalog overlap cannot establish artificial origin and catalogue nonmatches are inconclusive.",
                      "No G3 inference, new model weights, or HOME changes."])
dump("chime-dsa-control.json",out)
print("JANUS_CHIME_DSA_CONTROL",json.dumps(out,ensure_ascii=False,allow_nan=False),flush=True)
