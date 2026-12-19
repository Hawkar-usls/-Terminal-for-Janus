"""R2.4: offline semantic routing and conservative budgets on actual G1 objects.
No network by default. Explicit finite resident exam; no recurring spending.
Semantic equivalences are reviewed aliases, not learned general semantics."""
import hashlib,json,os,re,time,tempfile,unicodedata
from datetime import datetime,timezone
from pathlib import Path
import ai_lounge_core as c
import ai_lounge_session as s
import ai_lounge_metabolism as m
from janus_model import memory_cortex_growth as cortex

ALIASES={
 "I0_INFERENCE_COST":("inference cost decline","declining inference costs","снижение стоимости инференса","снижение стоимости нейросетевого вывода"),
 "I0_EFFICIENCY":("inference efficiency","efficiency of inference","эффективность инференса","эффективность нейросетевого вывода")}
# Proposed caps, not provider reservations or entitlements; includes quota overhead.
BUDGET={"I0":1200,"RUBICON":1000,"BEETLE":1000,"TACHYON":800,"AUTODIDACT":500,"RESERVE":500}
PRIMARY={
 "Goldman Sachs":"https://www.goldmansachs.com/insights/top-of-mind/an-ai-job-apocalypse",
 "JLL Research":"https://www.jll.com/en-us/insights/market-outlook/global-data-centers"}
def need(x,msg):
    if not x:raise c.Hold(msg)
def norm(q):
    need(isinstance(q,str) and 0<len(q)<=160,"QUERY_BOUND")
    return " ".join(unicodedata.normalize("NFKC",q).casefold().strip().rstrip("?.").split())
def build(q):
    key=norm(q)
    matched=[g for g,aliases in ALIASES.items() if key in aliases]
    if len(matched)!=1:return None
    return m.plan(matched[0])
def allocation(snapshot,organ,local_used,requested=1):
    # Snapshots never authorize simultaneous clients; only calculate a ceiling.
    if snapshot.get("plan")!="Free" or organ not in BUDGET or organ=="RESERVE":return 0
    if type(requested)is not int or not 1<=requested<=25 or type(local_used)is not int or local_used<0:return 0
    if (snapshot.get("calls_per_day"),snapshot.get("results_per_month"),snapshot.get("results_per_call"))!=(100,5000,25):return 0
    day=snapshot.get("calls_today");month=snapshot.get("results_this_month")
    if type(day)is not int or type(month)is not int or not 0<=day<=100 or not 0<=month<=5000:return 0
    # Two profile calls may each count as one result. Leave five calls and 25 results free.
    if day+3>95 or month+requested+2>4975:return 0
    return max(0,min(requested,BUDGET[organ]-local_used-2))
def main():
    start=time.perf_counter();cpu=time.process_time()
    root=s.location();out=root/"r24";out.mkdir(exist_ok=True)
    parent=m.verify_receipt(root/"r23"/"receipt.json")
    raw=s.dpapi((root/"r23"/"cortex-generation.dpapi").read_bytes(),False)
    need(hashlib.sha256(raw).hexdigest()==parent["archive_sha256"],"PARENT_HASH")
    orig=cortex.raw_from_tree;cortex.raw_from_tree=lambda root,path,n:orig(root,Path(path).as_posix(),n)
    # Offline worker uses only approved alias table. No MCP or token access.
    cases=[("declining inference costs","I0_INFERENCE_COST"),("Снижение стоимости инференса","I0_INFERENCE_COST"),
           ("снижение стоимости нейросетевого вывода","I0_INFERENCE_COST"),("efficiency of inference","I0_EFFICIENCY"),
           ("Эффективность инференса","I0_EFFICIENCY"),("эффективность нейросетевого вывода","I0_EFFICIENCY"),
           ("training cost decline",None),("inference cost increase",None),("inference latency",None),
           ("inference efficiency in 2030",None),("стоимость обучения",None),("не снижение стоимости инференса",None)]
    rows=[];sources=[];learned={}
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        mem=Path(tmp);m.unpack(raw,mem);state=cortex.load_state(mem)
        need(state["generation"]==1 and len(state["active"])==2,"PARENT_STATE")
        for h in state["active"]:
            b,hits=m.validate(cortex.read_object(mem,h,state["records"][h]["size"]),h)
            for hit in hits:
                publisher=hit.get("publisher")
                sources.append({"object_sha256":h,"publisher":publisher,"official_landing":PRIMARY.get(publisher),"catalog_page":hit.get("page"),"verification":"publisher landing identified by operator; passage not independently matched","truth_verified":False})
            for g in ALIASES:
                if b["arguments"]==m.plan(g)["arguments"] and hits:learned[g]={"object_sha256":h,"arguments":b["arguments"],"observation":b["observed_utc"]}
        need(len(learned)==2,"EXPERIENCE_BINDING")
        # Bounded worker: 12 requests, no external calls, checks stop file.
        for q,gold in cases:
            if (out/"STOP").exists():raise c.Hold("STOPPED_BY_OPERATOR")
            p=build(q);selected=p["goal"] if p else None
            hit=m.read_cache(mem,state,p) if p else None
            ok=selected==gold and ((hit is not None and hit[0]==learned[gold]["object_sha256"]) if gold else hit is None)
            rows.append({"query":q,"expected":gold,"selected":selected,"cache_hit":hit is not None,"correct":ok})
        need(cortex.load_state(mem)["generation"]==1,"MEMORY_MUTATED")
    # Actual historical R23 novelty forecast only, plus R22 nonempty receipt;
    # no invented trial, no claim of calibrated utility. Beta(1,1) smoothing.
    previous=m.verify_receipt(root/"r22"/"receipt.json")
    positives=int(previous["data_tool_calls"]==1 and previous["encrypted_readback"])+int(parent["observed_hits"]>0)
    posterior=(1+positives)/(2+2)
    snapshot=parent["after"]
    controls={
      "free_cap_sum":sum(BUDGET.values())==5000,
      "one_i0":allocation(snapshot,"I0",0)==1,
      "exhausted_organ":allocation(snapshot,"I0",1200)==0,
      "wrong_plan":allocation({**snapshot,"plan":"Pro"},"I0",0)==0,
      "daily_headroom":allocation({**snapshot,"calls_today":94},"I0",0)==0,
      "monthly_headroom":allocation({**snapshot,"results_this_month":4974},"I0",0)==0,
      "unknown_quota":allocation({},"I0",0)==0,
      "per_call_limit":allocation(snapshot,"I0",0,26)==0,
      "reserve_not_spendable":allocation(snapshot,"RESERVE",0)==0}
    need(all(controls.values()),"BUDGET_CONTROL_FAILURE")
    # Store only structural receipts, no retrieved passage or OAuth credential.
    report={"schema":"janus.mcp.r24.v1","parent_manifest":parent["manifest_sha256"],"semantic_correct":sum(r["correct"] for r in rows),"semantic_n":len(rows),"cache_hits":sum(r["cache_hit"] for r in rows),"unknown_deferred":sum(r["selected"] is None for r in rows),"rows":rows,"alias_scope":"manually reviewed phrase map; fresh authored controls not independent","experience_map":learned,"source_candidates":sources,"budget_policy":BUDGET,"budget_controls":controls,"quota_snapshot":snapshot,"quota_fresh":False,"network_authorized":False,"historical_nonempty_n":2,"historical_nonempty_positive":positives,"beta_smoothed_nonempty_probability":posterior,"forecast_utility_calibrated":False,"mcp_calls":0,"llm_calls":0,"resident_mode":"finite offline batch only; STOP file checked before each job","active_cortex_write":False,"independent_snap":False,"cpu_s":time.process_time()-cpu,"wall_s":time.perf_counter()-start}
    report["receipt_sha256"]=c.digest(report);s.atomic(out/"receipt.json",c.canonical(report));print(json.dumps(report,ensure_ascii=True),flush=True)
if __name__=="__main__":
    try:main()
    except (c.Hold,OSError,ValueError,KeyError,TypeError) as e:
        print(json.dumps({"status":"HOLD","reason":str(e) if isinstance(e,c.Hold) else "LOCAL_R24_HOLD"}));raise SystemExit(2)
