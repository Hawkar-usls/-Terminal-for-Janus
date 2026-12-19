"""R2.2 offline retrieval from the isolated encrypted acquisition object.
Exercise pinned original Cortex CAS/FTS on a local temporary index, then encrypt
the isolated generation and verify a second reconstruction. No network calls.
No active Cortex write, no source truth admission, no credentials in archive."""
import json,os,sys,tempfile,hashlib,zipfile,io
from pathlib import Path
import ai_lounge_core as c
import ai_lounge_session as s
from janus_model import memory_cortex_growth as cortex

def need(x,msg):
    if not x:raise c.Hold(msg)
def main():
    root=s.location()/"r22"
    receipt=json.loads((root/"receipt.json").read_bytes())
    need(c.digest({k:v for k,v in receipt.items() if k!="receipt_sha256"})==receipt["receipt_sha256"],"RECEIPT_HASH")
    sha=receipt["object_sha256"]
    raw=s.dpapi((root/(sha+".dpapi")).read_bytes(),False)
    body=json.loads(raw);need(hashlib.sha256(raw).hexdigest()==sha and c.digest(body)==sha,"OBJECT_HASH")
    # The original Cortex expects POSIX relative separators; normalize only the
    # internally generated relative Windows paths, keeping its path safety checks.
    original=cortex.raw_from_tree
    cortex.raw_from_tree=lambda root,path,n:original(root,Path(path).as_posix(),n)
    from ai_lounge_acquisition import unwrap
    data=unwrap(body["result"]);hits=data.get("hits")
    need(isinstance(hits,list) and len(hits)==1,"EXPECTED_ONE_HIT")
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        mem=Path(tmp);state=cortex.new_state()
        need(cortex.add_text(mem,state,raw,{"repository":"AI Lounge","path":"research_reports","source":body["source"],"observed_utc":body["observed_utc"],"status":"UNVERIFIED_EXTERNAL_OBSERVATION"}),"CAS_ADD")
        manifest=cortex.publish(mem,state,"R2.2 isolated AI Lounge acquisition")
        cortex.write_json(mem/"STATE.json",cortex.sealed(state))
        state=cortex.load_state(mem)
        need(state["active"]==[sha] and cortex.read_object(mem,sha,len(raw))==raw,"CORTEX_READBACK")
        q=cortex.query(mem,"inference cost decline",limit=1)
        need(len(q["citations"])==1 and q["citations"][0]["sha256"]==sha,"FTS_HOLD")
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w",zipfile.ZIP_DEFLATED) as z:
            for p in sorted(mem.rglob("*")):
                if p.is_file():z.writestr(p.relative_to(mem).as_posix(),p.read_bytes())
        packed=buf.getvalue();need(len(packed)<60000,"ARCHIVE_LIMIT")
        s.atomic(root/"cortex-generation.dpapi",s.dpapi(packed,True))
    # Verify encrypted archive and reconstruct actual Cortex without MCP access.
    restored=s.dpapi((root/"cortex-generation.dpapi").read_bytes(),False);need(restored==packed,"VAULT_RESTORE")
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        mem=Path(tmp)
        with zipfile.ZipFile(io.BytesIO(restored)) as z:
            for name in z.namelist():
                need(name in ("STATE.json","CURRENT.json","generations/000000.json","objects/"+sha[:2]+"/"+sha[2:]+".txt"),"ZIP_PATH")
                p=mem/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(z.read(name))
        state=cortex.load_state(mem);q2=cortex.query(mem,"inference cost decline",limit=1)
        need(state["active"]==[sha] and cortex.read_object(mem,sha,len(raw))==raw and q2["citations"][0]["sha256"]==sha,"OFFLINE_RESTORE")
    report={"schema":"janus.mcp.r22.cortex.receipt.v1","object_sha256":sha,"source_hit_count":len(hits),"generation":manifest["generation"],"indexed_documents":manifest["indexed_documents"],"verified_bytes":manifest["verified_unique_source_bytes"],"manifest_sha256":manifest["receipt_sha256"],"encrypted_generation_sha256":hashlib.sha256(packed).hexdigest(),"offline_retrieval":True,"mcp_calls":0,"llm_calls":0,"active_cortex_write":False,"source_truth_verified":False,"scope":"isolated Cortex; temporary plaintext files under local user directory, removed at normal exit"}
    report["receipt_sha256"]=c.digest(report);s.atomic(root/"cortex-receipt.json",c.canonical(report));print(json.dumps(report,ensure_ascii=True))
if __name__=="__main__":
    try:main()
    except (c.Hold,OSError,ValueError,KeyError,TypeError) as e:
        print(json.dumps({"status":"HOLD","reason":str(e) if isinstance(e,c.Hold) else "CORTEX_LOCAL_HOLD"}));raise SystemExit(2)
