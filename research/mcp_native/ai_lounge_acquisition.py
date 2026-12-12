"""R2.2 one bounded read-only research result, quota before/after, local encrypted CAS.
No broad tools/call entry point, no contact credits, no auto-retry, no LLM.
Provider account quota is a snapshot, not an atomic reservation across clients."""
import json,os,time,sys,msvcrt
from datetime import datetime,timezone
from pathlib import Path
import ai_lounge_core as c
import ai_lounge_session as s

PROFILE="efddc7bd8bbcef73a14eb1ace1ffdaec81e518ef1e13c1e9271d0b8acb694a49"
RESEARCH="3fc2e8f673879c0fad3f058de6506df239683028e319997e17a3bffdd2384b34"
QUERY={"q":"inference cost decline","limit":1}
TOOLS={"my_profile":(PROFILE,{}),"research_reports":(RESEARCH,QUERY)}
def need(ok,reason):
    if not ok:raise c.Hold(reason)
def unwrap(data):
    if isinstance(data.get("structuredContent"),dict):return data["structuredContent"]
    items=data.get("content")
    need(isinstance(items,list) and len(items)==1 and items[0].get("type")=="text","UNEXPECTED_CONTENT")
    obj=json.loads(items[0]["text"]);need(isinstance(obj,dict),"UNEXPECTED_CONTENT")
    return obj
def quota(data):
    obj=unwrap(data);obj=obj.get("result",obj);u=obj.get("ai_tool_usage",{})
    keys=("calls_today","calls_per_day","results_this_month","results_per_month","results_per_call")
    need(obj.get("plan")=="Free" and all(type(u.get(k)) is int and u[k]>=0 for k in keys),"FREE_QUOTA_UNKNOWN")
    need((u["calls_per_day"],u["results_per_month"],u["results_per_call"])==(100,5000,25),"LIMIT_DRIFT")
    return {"plan":"Free",**{k:u[k] for k in keys}}
def connect(r):
    need(r["expires_at"] is not None and r["expires_at"]>time.time()+60,"EXPIRY_HOLD")
    m=c.MCP(r["access_token"])
    m.rpc("initialize",{"protocolVersion":c.VERSION,"capabilities":{},"clientInfo":{"name":"JANUS MCP CORE","version":"2.2"}})
    m.rpc("notifications/initialized")
    p=m.rpc("tools/list",{});need(not p.get("nextCursor"),"CATALOG_PAGINATION_HOLD")
    tools={t["name"]:t for t in p["tools"]}
    for name,(digest,_) in TOOLS.items():
        t=tools.get(name,{})
        need(isinstance(t.get("inputSchema"),dict) and c.digest(t["inputSchema"])==digest and t.get("annotations",{}).get("readOnlyHint") is True,"SCHEMA_DRIFT")
    return m
def call(m,name,seq):
    need(name in TOOLS,"TOOL_DENIED")
    h={"Authorization":"Bearer "+m.token,"Content-Type":"application/json","Accept":"application/json, text/event-stream","MCP-Protocol-Version":m.version}
    if m.session:h["Mcp-Session-Id"]=m.session
    status,_,p=c.request(c.RESOURCE,"POST",c.canonical({"jsonrpc":"2.0","id":seq,"method":"tools/call","params":{"name":name,"arguments":TOOLS[name][1]}}),h,seq)
    need(status==200 and isinstance(p,dict) and p.get("jsonrpc")=="2.0" and p.get("id")==seq and "error" not in p,"RPC_HOLD_NO_RETRY")
    r=p.get("result");need(isinstance(r,dict) and r.get("isError") is not True,"TOOL_HOLD_NO_RETRY");return r
def main():
    root=s.location()
    archive=root/"r22";archive.mkdir(exist_ok=True)
    # one attempt across restarts, even after ambiguous transport failure.
    with open(root/"session.lock","r+b") as lock:
        lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        need(not (archive/"attempt.json").exists(),"ALREADY_ATTEMPTED_NO_RETRY")
        r=s.read(root);m=connect(r)
        before=quota(call(m,"my_profile",4))
        need(before["calls_today"]<=97 and before["results_this_month"]<=4974,"FREE_BUDGET_INSUFFICIENT")
        # A local cap cannot reserve quota for another client. Never retry, buy or upgrade.
        stamp=datetime.now(timezone.utc).isoformat()
        s.atomic(archive/"attempt.json",c.canonical({"utc":stamp,"tool":"research_reports","args":QUERY,"before":before,"max_data_calls":1}))
        data=call(m,"research_reports",5)
        body={"schema":"janus.mcp.observation.v1","source":c.RESOURCE,"tool":"research_reports","input_schema_sha256":RESEARCH,"arguments":QUERY,"observed_utc":stamp,"result":data,"truth_verified":False,"training_admitted":False}
        raw=c.canonical(body);need(len(raw)<=1_000_000,"ARCHIVE_BOUND")
        digest=c.digest(body)
        path=archive/(digest+".dpapi");s.atomic(path,s.dpapi(raw,True))
        reread=s.dpapi(path.read_bytes(),False);need(reread==raw and c.digest(json.loads(reread))==digest,"READBACK_HOLD")
        # Verify receipt after the paid-free research lookup; unknown after state does not erase source.
        after=None;after_hold=None
        try:after=quota(call(m,"my_profile",6))
        except (c.Hold,ValueError,KeyError,TypeError) as e:after_hold=str(e) if isinstance(e,c.Hold) else "AFTER_SCHEMA_HOLD"
        report={"schema":"janus.mcp.r22.receipt.v1","before":before,"after":after,"after_hold":after_hold,"data_tool":"research_reports","query":QUERY,"source":c.RESOURCE,"object_sha256":digest,"object_bytes":len(raw),"encrypted_readback":True,"quota_account_snapshot":True,"account_atomic_reservation":False,"llm_calls":0,"paid_provider_calls":0,"data_tool_calls":1,"quota_tool_calls":2,"external_mutations":0,"active_cortex_write":False,"archive_type":"local encrypted content-addressed candidate","independent_snap":False}
        report["receipt_sha256"]=c.digest(report);s.atomic(archive/"receipt.json",c.canonical(report))
        print(json.dumps(report,ensure_ascii=True),flush=True)
if __name__=="__main__":
    try:main()
    except (c.Hold,OSError,ValueError,KeyError,TypeError) as e:
        print(json.dumps({"status":"HOLD","reason":str(e) if isinstance(e,c.Hold) else "LOCAL_ACQUISITION_ERROR"}),flush=True);raise SystemExit(2)
