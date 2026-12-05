"""R2.3 bounded local knowledge metabolism. Deterministic planner, not neural autonomy.
One new research lookup at most; exact memory reuse; no arbitrary tools, no retries.
Account quota snapshots are not atomic reservations across other clients."""
import json,os,time,sys,msvcrt,tempfile,zipfile,io,hashlib,re
from pathlib import Path
from datetime import datetime,timezone
import ai_lounge_core as c
import ai_lounge_session as s
import ai_lounge_acquisition as a
from janus_model import memory_cortex_growth as cortex

TTL=86400
GOALS={"I0_INFERENCE_COST":"inference cost decline","I0_EFFICIENCY":"inference efficiency"}
TOOL="research_reports"
def need(ok,msg):
    if not ok:raise c.Hold(msg)
def verify_receipt(p):
    r=json.loads(p.read_bytes());need(c.digest({k:v for k,v in r.items() if k!="receipt_sha256"})==r["receipt_sha256"],"RECEIPT_HASH");return r
def plan(goal):
    need(goal in GOALS,"GOAL_NOT_ALLOWLISTED")
    return {"tool":TOOL,"arguments":{"q":GOALS[goal],"limit":1},"goal":goal}
def utc():return datetime.now(timezone.utc).isoformat()
def validate(raw,sha):
    need(hashlib.sha256(raw).hexdigest()==sha,"OBJECT_HASH")
    b=json.loads(raw)
    need(b.get("schema")=="janus.mcp.observation.v1" and b.get("source")==c.RESOURCE and b.get("tool")==TOOL and b.get("input_schema_sha256")==a.RESEARCH and b.get("truth_verified") is False and b.get("training_admitted") is False,"SOURCE_BINDING")
    hits=a.unwrap(b["result"]).get("hits")
    need(isinstance(hits,list) and len(hits)<=1 and all(isinstance(x,dict) for x in hits),"RESULT_BOUND")
    return b,hits
def read_cache(mem,state,p):
    q=p["arguments"]["q"]
    found=cortex.query(mem,q,limit=8)
    for hit in found["citations"]:
        h=hit["sha256"];raw=cortex.read_object(mem,h,state["records"][h]["size"]);b,hits=validate(raw,h)
        age=(datetime.now(timezone.utc)-datetime.fromisoformat(b["observed_utc"])).total_seconds()
        if b["arguments"]==p["arguments"] and 0<=age<=TTL and hits:return h,hits
    return None
def call(m,name,args,seq):
    expected={"my_profile":{},"research_reports":{"q":GOALS["I0_EFFICIENCY"],"limit":1}}
    need(name in expected and args==expected[name],"TOOL_OR_ARGUMENT_DENIED")
    h={"Authorization":"Bearer "+m.token,"Content-Type":"application/json","Accept":"application/json, text/event-stream","MCP-Protocol-Version":m.version}
    if m.session:h["Mcp-Session-Id"]=m.session
    status,_,p=c.request(c.RESOURCE,"POST",c.canonical({"jsonrpc":"2.0","id":seq,"method":"tools/call","params":{"name":name,"arguments":args}}),h,seq)
    need(status==200 and isinstance(p,dict) and p.get("jsonrpc")=="2.0" and p.get("id")==seq and "error" not in p,"RPC_HOLD_NO_RETRY")
    r=p.get("result");need(isinstance(r,dict) and r.get("isError") is not True,"TOOL_HOLD_NO_RETRY");return r
def unpack(packed,mem):
    need(len(packed)<60000,"ARCHIVE_LIMIT")
    with zipfile.ZipFile(io.BytesIO(packed)) as z:
        names=z.namelist();need(len(names)==len(set(names)) and len(names)<=32,"ARCHIVE_ENTRIES")
        need(sum(i.file_size for i in z.infolist())<=2_000_000,"ARCHIVE_EXPANSION")
        for name in names:
            need(bool(re.fullmatch(r"(STATE\.json|CURRENT\.json|generations/[0-9]{6}\.json|objects/[0-9a-f]{2}/[0-9a-f]{62}\.txt)",name)),"ZIP_PATH")
            p=mem/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(z.read(name))
def pack(mem):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",zipfile.ZIP_DEFLATED) as z:
        for p in sorted(mem.rglob("*")):
            if p.is_file():z.writestr(p.relative_to(mem).as_posix(),p.read_bytes())
    raw=buf.getvalue();need(len(raw)<60000,"ARCHIVE_LIMIT");return raw
def main():
    start=time.perf_counter();cpu=time.process_time()
    root=s.location();old=root/"r22";out=root/"r23";out.mkdir(exist_ok=True)
    original=cortex.raw_from_tree;cortex.raw_from_tree=lambda root,path,n:original(root,Path(path).as_posix(),n)
    with open(root/"session.lock","r+b") as lock:
        lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        need(not (out/"attempt.json").exists() and not (out/"receipt.json").exists(),"ALREADY_ATTEMPTED_NO_RETRY")
        r22=verify_receipt(old/"receipt.json");cr=verify_receipt(old/"cortex-receipt.json")
        packed=s.dpapi((old/"cortex-generation.dpapi").read_bytes(),False)
        need(hashlib.sha256(packed).hexdigest()==cr["encrypted_generation_sha256"],"PARENT_ARCHIVE_HASH")
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            mem=Path(tmp);unpack(packed,mem);state=cortex.load_state(mem)
            ptr=cortex.checked(json.loads((mem/"CURRENT.json").read_bytes()))
            need(ptr["manifest_sha256"]==cr["manifest_sha256"] and state["generation"]==0,"PARENT_MANIFEST")
            oldhit=read_cache(mem,state,plan("I0_INFERENCE_COST"))
            need(oldhit is not None and oldhit[0]==r22["object_sha256"],"INITIAL_CACHE_HOLD")
            p=plan("I0_EFFICIENCY")
            cached=read_cache(mem,state,p)
            need(cached is None,"NEW_QUERY_ALREADY_CACHED")
            forecast={"schema":"janus.mcp.utility.forecast.v1","utc":utc(),"goal":p["goal"],"query":p["arguments"],"parent_manifest":ptr["manifest_sha256"],"cache_hit":False,"predicted_nonempty_novel_hit":True,"method":"heuristic: distinct query and prior successful source; uncalibrated","not_fact":True}
            forecast["receipt_sha256"]=c.digest(forecast);s.atomic(out/"forecast.json",c.canonical(forecast))
            # Persist attempt before any network call; conservative three-tool cap,
            # ample provider headroom, exclusive local lock; no retry across restarts.
            s.atomic(out/"attempt.json",c.canonical({"utc":utc(),"max_tool_calls":3,"max_data_calls":1,"plan":p,"forecast":forecast["receipt_sha256"],"rate_policy":"one bounded session, no retry; no provider-wide atomic guarantee"}))
            r=s.read(root)
            m=a.connect(r)
            before=a.quota(call(m,"my_profile",{},4))
            need(before["calls_today"]<=95 and before["results_this_month"]<=4949,"FREE_BUDGET_INSUFFICIENT")
            need((datetime.now(timezone.utc)-datetime.fromisoformat(forecast["utc"])).total_seconds()<60,"FORECAST_STALE")
            data=call(m,TOOL,p["arguments"],5)
            body={"schema":"janus.mcp.observation.v1","source":c.RESOURCE,"tool":TOOL,"input_schema_sha256":a.RESEARCH,"arguments":p["arguments"],"observed_utc":utc(),"result":data,"truth_verified":False,"training_admitted":False}
            raw=c.canonical(body);need(len(raw)<=60000,"OBJECT_BOUND");sha=hashlib.sha256(raw).hexdigest()
            s.atomic(out/(sha+".dpapi"),s.dpapi(raw,True))
            need(s.dpapi((out/(sha+".dpapi")).read_bytes(),False)==raw,"ENCRYPTED_READBACK")
            _,hits=validate(raw,sha)
            old_hashes={c.digest(x) for x in oldhit[1]};novel=sum(c.digest(x) not in old_hashes for x in hits)
            after=a.quota(call(m,"my_profile",{},6))
            need(after["calls_today"]>=before["calls_today"] and after["results_this_month"]>=before["results_this_month"],"COUNTER_RESET_HOLD")
            need(cortex.add_text(mem,state,raw,{"repository":"AI Lounge","path":TOOL,"source":c.RESOURCE,"observed_utc":body["observed_utc"],"status":"UNVERIFIED_EXTERNAL_OBSERVATION"}),"CAS_ADD")
            manifest=cortex.publish(mem,state,"R2.3 bounded external observation")
            cortex.write_json(mem/"STATE.json",cortex.sealed(state));state=cortex.load_state(mem)
            need(state["generation"]==1 and len(state["active"])==2 and cortex.read_object(mem,sha,len(raw))==raw,"CORTEX_APPEND")
            need(manifest["parent_manifest_sha256"]==cr["manifest_sha256"],"LINEAGE_HOLD")
            newpack=pack(mem);s.atomic(out/"cortex-generation.dpapi",s.dpapi(newpack,True))
        # Fresh disk restore and exact query lookup. No MCP access in this scope.
        restored=s.dpapi((out/"cortex-generation.dpapi").read_bytes(),False);need(restored==newpack,"VAULT_RESTORE")
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            mem=Path(tmp);unpack(restored,mem);state=cortex.load_state(mem)
            one=read_cache(mem,state,plan("I0_INFERENCE_COST"));two=read_cache(mem,state,p)
            need(one is not None and one[0]==oldhit[0],"OLD_MEMORY_REGRESSION")
            need(cortex.read_object(mem,sha,len(raw))==raw,"NEW_MEMORY_READBACK")
            repeat_hit=two is not None and two[0]==sha
        report={"schema":"janus.mcp.r23.receipt.v1","before":before,"after":after,"goal_plans":2,"old_cache_hit":True,"new_cache_miss":True,"new_repeat_cache_hit":repeat_hit,"cache_ttl_seconds":TTL,"forecast_sha256":forecast["receipt_sha256"],"forecast_novel_hit":True,"observed_hits":len(hits),"distinct_hit_hashes_vs_prior":novel,"forecast_hit":novel>0,"prediction_method":"uncalibrated heuristic, single observation","generation":manifest["generation"],"documents":manifest["indexed_documents"],"verified_bytes":manifest["verified_unique_source_bytes"],"parent_manifest_sha256":cr["manifest_sha256"],"manifest_sha256":manifest["receipt_sha256"],"object_sha256":sha,"archive_sha256":hashlib.sha256(newpack).hexdigest(),"data_tool_calls":1,"quota_tool_calls":2,"discovery_rpc_calls":3,"offline_replay_mcp_calls":0,"llm_calls":0,"external_mutations":0,"source_truth_verified":False,"active_cortex_write":False,"account_atomic_reservation":False,"resident_autonomy":False,"independent_snap":False,"cpu_s":time.process_time()-cpu,"wall_s":time.perf_counter()-start}
        report["receipt_sha256"]=c.digest(report);s.atomic(out/"receipt.json",c.canonical(report));print(json.dumps(report,ensure_ascii=True),flush=True)
if __name__=="__main__":
    try:main()
    except (c.Hold,OSError,ValueError,KeyError,TypeError) as e:
        print(json.dumps({"status":"HOLD","reason":str(e) if isinstance(e,c.Hold) else "LOCAL_METABOLISM_HOLD"}),flush=True);raise SystemExit(2)
