#!/usr/bin/env python3
"""R4.4 research checkpoint custody, derived from DADDY and ORIGIN PRIME.
Only known pinned artifacts. No model loading, training or production admission.
Persist rejected adapters and independent evidence history alongside original G3."""
import argparse, hashlib, json, math, re, struct, zipfile, unittest, tempfile
from pathlib import Path
from janus_autodidact_method_memory import strict,canon,verify_chain
PARENT="55382c144fea189c84725022caf85d09b7ec8f80938dfc5a58bb6e625734389d"
JOURNAL="0653180fe9b997e0a5fdc7e98a246ba8c08bc957d146560f05848d1a41c9ab19"
ARCHIVES={
 "journal":("48485ac7a210b0db86f06c86adb5bdb0217ae3e35fda9d35b5773eaf67eb2758",15874240199),
 "r1":("241bf2dbcdbc3c6ffc582db7bd413963d9160ece7de9372d75a38dccabfbe434",15863999010),
 "r3":("34f6439e883abac3133d467036c37b8cfefd3b6ff286dc7fc0ebf8381a761184",15870575410)}
CHILDREN={
 "r1":("4a877a2b95f9e7cb0e0c375b480458adc192f653f7205724183d16a3e38b1ff7","candidate/json_r1/",47377341109,"SEMANTIC_LOOKUP_FAIL"),
 "r3":("ee019cca75a1cd46bc44910f28b01d867ca9df4ee4c258666ce3be52d3ef39e0","candidate/r3/",47383879195,"OLD_FORMAT_REGRESSION")}
def sha(b):return hashlib.sha256(b).hexdigest()
def require(ok,msg):
    if not ok:raise ValueError(msg)
def safetensors(b,expected):
    require(re.fullmatch(r"[0-9a-f]{64}",expected) is not None,"HASH_FORMAT")
    require(8<len(b)<=8_000_000 and sha(b)==expected,"HASH_OR_SIZE")
    n=struct.unpack("<Q",b[:8])[0]
    require(2<=n<=100_000 and 8+n<len(b),"HEADER_SIZE")
    header=strict(b[8:8+n]);require(isinstance(header,dict),"HEADER_TYPE")
    payload=memoryview(b)[8+n:];spec={};intervals=[];parameters=0
    for k,v in header.items():
        if k=="__metadata__":
            require(isinstance(v,dict) and all(isinstance(x,str) for x in v.values()),"METADATA")
            continue
        require(isinstance(v,dict) and set(v)=={"dtype","shape","data_offsets"},"TENSOR_SCHEMA")
        require(v["dtype"]=="F32","DTYPE")
        shape=v["shape"];off=v["data_offsets"]
        require(isinstance(shape,list) and len(shape)==2 and all(type(x) is int and 0<x<=8192 for x in shape),"SHAPE")
        require(isinstance(off,list) and len(off)==2 and all(type(x) is int for x in off),"OFFSET_TYPE")
        a,z=off;count=math.prod(shape)
        require(0<=a<z<=len(payload) and z-a==4*count,"OFFSET_BOUNDS")
        require(all(math.isfinite(x[0]) for x in struct.iter_unpack("<f",payload[a:z])),"NONFINITE")
        intervals.append((a,z));spec[k]={"dtype":v["dtype"],"shape":shape};parameters+=count
    require(0<len(spec)<=512,"TENSOR_COUNT")
    cursor=0
    for a,z in sorted(intervals):
        require(a==cursor,"OVERLAP_OR_GAP");cursor=z
    require(cursor==len(payload),"TRAILING_DATA")
    return spec,parameters
def config(b):
    d=strict(b);require(isinstance(d,dict),"CONFIG_TYPE")
    require(d.get("base_model_name_or_path")=="Qwen/Qwen2.5-1.5B-Instruct" and d.get("peft_type")=="LORA" and d.get("r")==8 and d.get("lora_alpha")==16 and set(d.get("target_modules",[]))=={"q_proj","v_proj"},"INCOMPATIBLE_CONFIG")
    require(d.get("auto_mapping") is None and d.get("modules_to_save") is None and d.get("use_dora") is False,"UNSUPPORTED_CONFIG")
    return d
def same_config(a,b):
    a=config(a);b=config(b)
    # Order of targets is immaterial, all other config fields remain identical.
    for d in (a,b):d["target_modules"]=sorted(d["target_modules"])
    require(a==b,"CONFIG_DRIFT")
def archive(path,key):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size<=12_000_000,"ARCHIVE_SIZE")
    require(sha(path.read_bytes())==ARCHIVES[key][0],"ARCHIVE_HASH")
    return zipfile.ZipFile(path)
def read_member(z,s,cap):
    names=[n for n in z.namelist() if n==s or n.endswith("/"+s)]
    require(len(names)==1,"MEMBER_AMBIGUITY")
    info=z.getinfo(names[0]);require(info.file_size<=cap,"MEMBER_SIZE")
    return z.read(info)
def persist(path,b):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():require(path.read_bytes()==b,"IMMUTABLE_CONFLICT")
    else:path.write_bytes(b)
def fixture(shape=(1,1),offsets=(0,4),value=1.):
    h=canon({"lora":{"dtype":"F32","shape":list(shape),"data_offsets":list(offsets)}}).encode()
    return struct.pack("<Q",len(h))+h+struct.pack("<f",value)
class GuardTests(unittest.TestCase):
    def test_valid(self):
        b=fixture();self.assertEqual(safetensors(b,sha(b))[1],1)
    def test_wrong_hash(self):
        with self.assertRaises(ValueError):safetensors(fixture(),"0"*64)
    def test_bad_offset(self):
        b=fixture(offsets=(0,8))
        with self.assertRaises(ValueError):safetensors(b,sha(b))
    def test_bad_shape(self):
        b=fixture(shape=(2,2))
        with self.assertRaises(ValueError):safetensors(b,sha(b))
    def test_nan(self):
        b=fixture(value=float("nan"))
        with self.assertRaises(ValueError):safetensors(b,sha(b))
    def test_trailing(self):
        b=fixture()+b"x"
        with self.assertRaises(ValueError):safetensors(b,sha(b))
    def test_immutable(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"test";persist(p,b"a");persist(p,b"a")
            with self.assertRaises(ValueError):persist(p,b"b")
    def test_header_bound(self):
        b=struct.pack("<Q",100001)+b"{}"+b"123456"
        with self.assertRaises(ValueError):safetensors(b,sha(b))
def main():
    p=argparse.ArgumentParser()
    for k in ("parent","journal","r1","r3","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    pb=(a.parent/"adapter_model.safetensors").read_bytes();pc=(a.parent/"adapter_config.json").read_bytes()
    parent_spec,count=safetensors(pb,PARENT);config(pc);require(count==1089536,"PARENT_PARAMETER_COUNT")
    lineage=strict((a.parent/"lineage.json").read_bytes());require(lineage["adapter_sha256"]==PARENT and lineage["production_admission"] is False,"PARENT_LINEAGE")
    with archive(a.journal,"journal") as z:
        jb=read_member(z,"journal.jsonl",1_000_000);sb=read_member(z,"summary.json",100_000)
    rows=[strict(l) for l in jb.splitlines()]
    require(len(rows)==15 and verify_chain(rows)==JOURNAL,"JOURNAL_PIN")
    summary=strict(sb);require(summary["head_sha256"]==JOURNAL and summary["events"]==15,"SUMMARY_PIN")
    persist(a.out/"journal.jsonl",jb);persist(a.out/"summary.json",sb)
    candidates=[]
    for key,(expected,prefix,run,reason) in CHILDREN.items():
        with archive(getattr(a,key),key) as z:
            b=read_member(z,prefix+"adapter_model.safetensors",8_000_000)
            c=read_member(z,prefix+"adapter_config.json",100_000)
            r=strict(read_member(z,"report.json",2_000_000))
        spec,n=safetensors(b,expected);same_config(pc,c)
        require(spec==parent_spec and n==count,"TENSOR_LAYOUT_DRIFT")
        require(r["parent_sha256"]==PARENT and r["child_sha256"]==expected and r["production_admission"] is False and r["base_hash_unchanged"] is True and r["parent_hash_unchanged"] is True,"SOURCE_LINEAGE")
        if key=="r1":require(r["metrics"]["candidate"]["typed_lookup"]["correct"]==0,"R1_RECEIPT")
        else:require(r["semantic_research_gate"] is False,"R3_RECEIPT")
        dst=a.out/"rejected"/expected
        persist(dst/"adapter_model.safetensors",b);persist(dst/"adapter_config.json",c)
        rec={"generation":key,"source_run":run,"source_artifact":ARCHIVES[key][1],"parent_sha256":PARENT,"adapter_sha256":expected,
             "config_sha256":sha(c),"parameters":n,"decision":"REJECTED_RESEARCH","reason":reason,"production_admission":False}
        persist(dst/"lineage.json",(canon(rec)+"\n").encode());candidates.append(rec)
    # Cursor is evidence-level, not a fabricated per-document mastery index.
    cursor={"schema":"janus.autodidact.receipt_cursor.v1","journal_head_sha256":JOURNAL,"journal_file_sha256":sha(jb),
      "observed_events":[x["event_key"] for x in rows],"observed_runs":sorted({x["run"] for x in rows}),
      "model_parent_sha256":PARENT,"mastered_document_ids":[],"approved_new_parent":None,
      "scope":"Receipt consumption only; no per-lesson trained/mastered cursor or runtime scheduler."}
    persist(a.out/"receipt_cursor.json",(canon(cursor)+"\n").encode())
    state={"schema":"janus.autodidact.hereditary_custody.v1","original_research_parent":PARENT,
      "parent_parameters":count,"journal_events":len(rows),"journal_head_sha256":JOURNAL,"journal_file_sha256":sha(jb),
      "rejected_candidates":candidates,"receipt_cursor_sha256":sha((a.out/"receipt_cursor.json").read_bytes()),
      "new_parent_admitted":False,"production_admission":False,"authority_delta":0,
      "limitations":["Hash-linked history is not external freshness proof. No actual model reload or optimizer/RNG resume tested.","DADDY PyTorch checkpoint guard is not directly called; compatible safeguards adapted to Safetensors.","Snapshot of known historic receipts, not automatic active memory or lesson mastery."] }
    persist(a.out/"custody.json",(json.dumps(state,indent=2,ensure_ascii=False)+"\n").encode())
    print("JANUS_HEREDITARY_CUSTODY_REPORT "+canon(state),flush=True)
if __name__=="__main__":main()
