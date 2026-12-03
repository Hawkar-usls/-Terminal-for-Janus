"""R2.5 scheduled local worker. One lifetime live research pilot; subsequent ticks offline.
Current-user DPAPI, authenticated append-only SQLite journal, reservation before network.
No LLM, payment, external mutation, auto-retry, automatic upgrade or active Cortex write.
The journal detects edits, not coordinated rollback of the whole local directory."""
import argparse,hashlib,hmac,json,os,re,sqlite3,time,tempfile,msvcrt,secrets
from pathlib import Path
from datetime import datetime,timezone
import ai_lounge_core as c
import ai_lounge_session as s
import ai_lounge_acquisition as a
import ai_lounge_metabolism as m
import ai_lounge_resource_intelligence as r
from janus_model import memory_cortex_growth as cortex

GOAL="I0_ENERGY"
QUERY={"q":"inference energy consumption","limit":1}
MAX_EVENTS=2048
ZERO="0"*64
def need(x,msg):
    if not x:raise c.Hold(msg)
def tag(key,seq,previous,body):
    return hmac.new(key,c.canonical({"seq":seq,"previous":previous,"body":body}),hashlib.sha256).hexdigest()
class Ledger:
    def __init__(self,root):
        self.root=root
        key=root/"journal-key.dpapi";db=root/"journal.sqlite"
        if not key.exists():
            need(not db.exists(),"JOURNAL_KEY_LOST")
            s.atomic(key,s.dpapi(secrets.token_bytes(32),True))
        self.key=s.dpapi(key.read_bytes(),False);need(len(self.key)==32,"KEY_INVALID")
        self.db=sqlite3.connect(db,timeout=3)
        self.db.execute("PRAGMA journal_mode=WAL");self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY,body TEXT NOT NULL,previous TEXT NOT NULL,mac TEXT NOT NULL);
          CREATE TRIGGER IF NOT EXISTS no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'append only'); END;
          CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'append only'); END;""")
        self.verify()
    def verify(self):
        rows=self.db.execute("SELECT seq,body,previous,mac FROM events ORDER BY seq LIMIT ?",(MAX_EVENTS+1,)).fetchall()
        need(len(rows)<=MAX_EVENTS,"JOURNAL_LIMIT")
        prev=ZERO;out=[]
        for i,(seq,b,p,mac) in enumerate(rows,1):
            body=json.loads(b)
            need(seq==i and p==prev and hmac.compare_digest(tag(self.key,i,prev,body),mac),"JOURNAL_CHAIN_HOLD")
            prev=mac;out.append(body)
        self.last=prev;self.rows=out
        return out
    def append(self,event,**kw):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self.verify();seq=len(self.rows)+1;need(seq<=MAX_EVENTS,"JOURNAL_LIMIT")
            b={"utc":m.utc(),"event":event,**kw};mac=tag(self.key,seq,self.last,b)
            self.db.execute("INSERT INTO events VALUES(?,?,?,?)",(seq,c.canonical(b).decode(),self.last,mac));self.db.commit()
        except Exception:self.db.rollback();raise
        self.verify();return b
    def close(self):self.db.close()
def stopped(root):return (root/"STOP").exists()
def budget(rows,history):
    # No budget transfer on sparse evidence. Effective demand decreases to zero
    # for already cached, deferred or reserved goals. Preserve reserve.
    observed=[x for x in rows if x["event"]=="LIVE_OBSERVED"]
    n=history["historical_nonempty_n"]+len(observed)
    positive=history["historical_nonempty_positive"]+sum(x["hits"]>0 for x in observed)
    reserved=any(x["event"]=="RESERVE" for x in rows)
    return {"nonempty_n":n,"positive":positive,"posterior_mean":(1+positive)/(2+n),
            "organ_caps":r.BUDGET,"pilot_remaining":0 if reserved else 1,
            "transfer":"HOLD_LOW_SAMPLE","calibrated_utility":False}
def request_tool(session,name,args,seq):
    allowed={"my_profile":{},"research_reports":QUERY}
    need(name in allowed and args==allowed[name],"TOOL_DENIED")
    h={"Authorization":"Bearer "+session.token,"Content-Type":"application/json","Accept":"application/json, text/event-stream","MCP-Protocol-Version":session.version}
    if session.session:h["Mcp-Session-Id"]=session.session
    status,_,p=c.request(c.RESOURCE,"POST",c.canonical({"jsonrpc":"2.0","id":seq,"method":"tools/call","params":{"name":name,"arguments":args}}),h,seq)
    need(status==200 and isinstance(p,dict) and p.get("jsonrpc")=="2.0" and p.get("id")==seq and "error" not in p,"RPC_HOLD_NO_RETRY")
    data=p.get("result");need(isinstance(data,dict) and data.get("isError") is not True,"TOOL_HOLD_NO_RETRY");return data
def cache(mem,state):
    return sum(m.read_cache(mem,state,m.plan(g)) is not None for g in m.GOALS)
def run(mode):
    root=s.location();out=root/"r25";out.mkdir(exist_ok=True)
    if stopped(out):
        print(json.dumps({"status":"STOPPED","network_calls":0}));return
    with open(root/"session.lock","r+b") as lock:
        lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        j=Ledger(out)
        try:
            history=m.verify_receipt(root/"r24"/"receipt.json");parent=m.verify_receipt(root/"r23"/"receipt.json")
            orig=cortex.raw_from_tree;cortex.raw_from_tree=lambda root,path,n:orig(root,Path(path).as_posix(),n)
            policy=budget(j.rows,history);tick=secrets.token_hex(8);cpu=time.process_time();wall=time.perf_counter()
            j.append("TICK",tick=tick,mode=mode)
            prior=(root/"r23"/"cortex-generation.dpapi")
            expected=parent["archive_sha256"]
            commits=[x for x in j.rows if x["event"]=="CORTEX_COMMIT"]
            if commits:prior=out/"cortex-generation.dpapi";expected=commits[-1]["archive_sha256"]
            raw=s.dpapi(prior.read_bytes(),False);need(hashlib.sha256(raw).hexdigest()==expected,"ARCHIVE_BINDING")
            with tempfile.TemporaryDirectory(dir=out) as tmp:
                mem=Path(tmp);m.unpack(raw,mem);state=cortex.load_state(mem);hits=cache(mem,state)
                j.append("MEMORY",tick=tick,known_goal_hits=hits,generation=state["generation"])
                # Never refresh known cache misses automatically. Only one fixed
                # new research goal for this pilot, even after ambiguous failure.
                action="OFFLINE_EXAM" if mode=="exam" else "DEFER_PILOT_SPENT"
                tool_calls=0;new_hits=0;novel=0
                if mode=="tick" and policy["pilot_remaining"]==1 and not stopped(out):
                    # One attempt reserved before discovery/profile/refresh; no replay.
                    j.append("RESERVE",tick=tick,goal=GOAL,max_tool_calls=3,max_results=3,forecast_nonempty=policy["posterior_mean"],forecast_scope="two historical nonempty observations")
                    action="HOLD"
                    try:
                        rec=s.read(root)
                        if rec["expires_at"] is None or rec["expires_at"]<=time.time()+60:
                            need(not stopped(out),"STOPPED")
                            rec=s.refresh(root,rec)
                        session=a.connect(rec)
                        need(not stopped(out),"STOPPED")
                        tool_calls+=1;before=a.quota(request_tool(session,"my_profile",{},4))
                        need(r.allocation(before,"I0",0,1)==1,"FREE_BUDGET_HOLD")
                        j.append("QUOTA",tick=tick,before=before)
                        need(not stopped(out),"STOPPED")
                        tool_calls+=1;data=request_tool(session,"research_reports",QUERY,5)
                        b={"schema":"janus.mcp.observation.v1","source":c.RESOURCE,"tool":"research_reports","input_schema_sha256":a.RESEARCH,"arguments":QUERY,"observed_utc":m.utc(),"result":data,"truth_verified":False,"training_admitted":False}
                        rb=c.canonical(b);need(len(rb)<=60000,"OBJECT_BOUND")
                        sha=hashlib.sha256(rb).hexdigest();s.atomic(out/(sha+".dpapi"),s.dpapi(rb,True));need(s.dpapi((out/(sha+".dpapi")).read_bytes(),False)==rb,"OBJECT_READBACK")
                        _,found=m.validate(rb,sha);new_hits=len(found)
                        old=set()
                        for h in state["active"]:
                            _,hh=m.validate(cortex.read_object(mem,h,state["records"][h]["size"]),h);old.update(c.digest(x) for x in hh)
                        novel=sum(c.digest(x) not in old for x in found)
                        j.append("LIVE_OBSERVED",tick=tick,object_sha256=sha,hits=new_hits,distinct_hits=novel)
                        need(not stopped(out),"STOPPED")
                        tool_calls+=1;after=a.quota(request_tool(session,"my_profile",{},6))
                        j.append("QUOTA_AFTER",tick=tick,after=after)
                        need(after["calls_today"]>=before["calls_today"] and after["results_this_month"]>=before["results_this_month"],"COUNTER_RESET")
                        need(cortex.add_text(mem,state,rb,{"repository":"AI Lounge","path":"research_reports","source":c.RESOURCE,"status":"UNVERIFIED_EXTERNAL_OBSERVATION"}),"CAS_ADD")
                        manifest=cortex.publish(mem,state,"R2.5 resident pilot");cortex.write_json(mem/"STATE.json",cortex.sealed(state));state=cortex.load_state(mem)
                        need(cortex.read_object(mem,sha,len(rb))==rb,"CORTEX_READBACK")
                        packed=m.pack(mem);s.atomic(out/"cortex-generation.dpapi",s.dpapi(packed,True));need(s.dpapi((out/"cortex-generation.dpapi").read_bytes(),False)==packed,"ARCHIVE_READBACK")
                        j.append("CORTEX_COMMIT",tick=tick,archive_sha256=hashlib.sha256(packed).hexdigest(),generation=state["generation"],documents=len(state["active"]),manifest_sha256=manifest["receipt_sha256"])
                        action="LIVE_ACQUISITION"
                    except (c.Hold,ValueError,OSError,TypeError,KeyError) as e:
                        j.append("LIVE_HOLD",tick=tick,reason=str(e) if isinstance(e,c.Hold) else "LOCAL_HOLD")
                j.append("COMPLETE",tick=tick,action=action,tool_calls=tool_calls,known_cache_hits=hits,new_hits=new_hits,distinct_hits=novel,generation=state["generation"],cpu_s=time.process_time()-cpu,wall_s=time.perf_counter()-wall)
            # Reopen journal from disk; compare authenticated head.
            head=j.last;j.close();j=Ledger(out);need(j.last==head,"JOURNAL_REOPEN")
            report={"schema":"janus.mcp.r25.v1","latest":j.rows[-1],"events":len(j.rows),"journal_hmac_verified":True,"head":j.last,"policy":budget(j.rows,history),"lifetime_reservations":sum(x["event"]=="RESERVE" for x in j.rows),"live_observations":sum(x["event"]=="LIVE_OBSERVED" for x in j.rows),"total_completed_tool_calls":sum(x.get("tool_calls",0) for x in j.rows if x["event"]=="COMPLETE"),"account_atomic_reservation":False,"llm_calls":0,"external_mutations":0,"active_cortex_write":False,"independent_snap":False}
            report["receipt_sha256"]=c.digest(report);s.atomic(out/"receipt.json",c.canonical(report));print(json.dumps(report,ensure_ascii=True),flush=True)
        finally:j.close()
def main():
    p=argparse.ArgumentParser();p.add_argument("mode",choices=("exam","tick"));args=p.parse_args()
    try:run(args.mode)
    except (c.Hold,ValueError,OSError,TypeError,KeyError,sqlite3.Error) as e:
        print(json.dumps({"status":"HOLD","reason":str(e) if isinstance(e,c.Hold) else "LOCAL_RESIDENT_HOLD"}));raise SystemExit(2)
if __name__=="__main__":main()
