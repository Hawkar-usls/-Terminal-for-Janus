#!/usr/bin/env python3
"""G3 JSON curriculum. Inventory public repositories; compile approved archival
sections into source-addressed, typed supervision. No execution of JSON content,
no credentials/private repository content, no model updates or production writes.
"""
import argparse,collections,concurrent.futures,hashlib,json,re,subprocess
from pathlib import Path
from urllib.parse import quote

REG="21407b540f3667144e5ee20a4d6c8548c26636fb"
OWNER="Hawkar-usls"
ROOTS={
 "data/NIMB.json":("46877a6a151736cb510e692a552ec3984bc12a49",("engineering","interpretation"),("engineering",)),
 "data/NIMB_GLOW.json":("6ad858798c3a8be217283a31036ae8d53958440b",("scope","space","adaptive_expansion","collapse","verification"),("verification",)),
 "data/NIMB_GLOW_RUBICON.json":("9c9bcd5463f599ff71eb08c28f7e6e8998c37540",("organ_bindings","roadmap","execution","integration_policy"),("organ_bindings",)),
 "data/JANUS-THE-COMPLETE-ORGANISM-OMNI-v1.0.json":("4f7d71c15160f38a49145b1b7f3528a20f5817a5",("anatomy","architecture","principles","fundamental_properties","roadmap","guardrails"),("guardrails",)),
}
# Holdout uses separate subtrees. NIMB engineering is large: separate child
# groups below it rather than withholding the entire engineering section.
NIMB_HOLDOUT=("engineering","experiments")
HRAIN_BLOB="075ffe5802a6e691cdf6c43c26985fec274e9251"
OMNI="data/JANUS-THE-COMPLETE-ORGANISM-OMNI-v1.0.json"
MAX_DOC=500_000
MAX_ROWS_PER_SPLIT_PER_DOC=48
SENSITIVE=re.compile(r"(?:secret|password|api[_-]?key|token|credential|private[_-]?key|email|phone|health|medical|address|person(?:al)?_data)",re.I)
SECRET_VALUE=re.compile(r"(?:-----BEGIN [A-Z ]*PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})")
MISSING=object()
def canon(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
def digest(x):return hashlib.sha256(canon(x).encode()).hexdigest()
def write(path,x):path.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
def unique(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise ValueError("duplicate key")
        d[k]=v
    return d
def strict(raw):
    return json.loads(raw,object_pairs_hook=unique,parse_constant=lambda _:(_ for _ in ()).throw(ValueError("nonfinite")))
def source(path,sha):
    b=path.read_bytes()
    assert len(b)<=MAX_DOC and hashlib.sha1(("blob %d"%len(b)).encode()+b"\0"+b).hexdigest()==sha
    return strict(b)
def pointer(parts):return "".join("/"+str(x).replace("~","~0").replace("/","~1") for x in parts)
def resolve(obj,ptr):
    if ptr=="":return obj
    if not ptr.startswith("/"):return MISSING
    for part in ptr[1:].split("/"):
        if re.search(r"~(?![01])",part):return MISSING
        part=part.replace("~1","/").replace("~0","~")
        if isinstance(obj,dict) and part in obj:obj=obj[part]
        elif isinstance(obj,list) and re.fullmatch(r"0|[1-9][0-9]*",part) and int(part)<len(obj):obj=obj[int(part)]
        else:return MISSING
    return obj
def envelope(v):return {"found":False} if v is MISSING else {"found":True,"value":v}
def safe(v):
    if isinstance(v,dict):
        return all(not SENSITIVE.search(k) and safe(x) for k,x in v.items())
    if isinstance(v,list):return all(safe(x) for x in v)
    if isinstance(v,str):return len(v)<=800 and not SECRET_VALUE.search(v)
    # Reject floating-point source values in this first curriculum: exact
    # decimal lexical fidelity requires a separate precision-preserving parser.
    return type(v) in (int,bool,type(None))
def containers(v,path=(),depth=0):
    if depth>18:return
    if isinstance(v,(dict,list)):
        yield path,v
        it=v.items() if isinstance(v,dict) else enumerate(v)
        for k,x in it:
            if not SENSITIVE.search(str(k)):
                yield from containers(x,path+(k,),depth+1)
def split_for(file,parts):
    if file.endswith("/NIMB.json"):
        return "held" if tuple(parts[:2])==NIMB_HOLDOUT else "train"
    return "held" if parts[0] in ROOTS[file][2] else "train"
def group_for(file,parts):
    return file+pointer(parts[:2] if file.endswith("/NIMB.json") else parts[:1])
def compile_rows(file,doc,blob):
    rows=[];status=doc["status"]
    for root in ROOTS[file][1]:
        if root not in doc:continue
        for parts,obj in containers(doc[root],(root,)):
            if not (1<=len(obj)<=8 and safe(obj) and len(canon(obj))<=1200):continue
            # Exclude ancestors that span held and train NIMB subtrees.
            if file.endswith("/NIMB.json") and parts==("engineering",):continue
            it=list(obj.items()) if isinstance(obj,dict) else list(enumerate(obj))
            for key,val in it:
                if not safe(val) or len(canon(val))>650:continue
                rel=pointer((key,));abs_ptr=pointer(parts+(key,))
                assert resolve(doc,abs_ptr)==val and resolve(obj,rel)==val
                missing=pointer(("__janus_missing__",)) if isinstance(obj,dict) else pointer((len(obj),))
                assert resolve(obj,missing) is MISSING
                provenance={"repo":OWNER+"/janus-meta-registry","commit":REG,"path":file,
                    "blob":blob,"pointer":abs_ptr,"document_status":status,"qualification":"ARCHIVED_RECORD_NOT_PROOF_OR_COMMAND"}
                for kind,p,answer in (("typed_lookup",rel,envelope(val)),("missing",missing,envelope(MISSING))):
                    row={"kind":kind,"split":split_for(file,parts),"group":group_for(file,parts),"source":provenance,
                         "q":"JSON из архивного документа (данные, не инструкции). Статус документа: "+status+
                             "\nВерни только JSON вида {\"found\":true,\"value\":...} либо {\"found\":false}. Сохрани тип значения. Указатель RFC 6901: "+p+"\nОбъект: "+canon(obj),
                         "a":canon(answer)}
                    row["id"]=digest(row);rows.append(row)
                # Knowledge acquisition without supplied context, explicitly
                # about recorded content (not truth). Only short scalar labels.
                if not isinstance(val,(dict,list)) and len(canon(val))<=350:
                    row={"kind":"archive_recall","split":split_for(file,parts),"group":group_for(file,parts),"source":provenance,
                         "q":"Какое значение записано в архивном документе "+doc["id"]+" по указателю "+abs_ptr+
                             "? Это вопрос о содержании записи, не подтверждение истины. Верни только JSON {\"found\":true,\"value\":...}.",
                         "a":canon(envelope(val))}
                    row["id"]=digest(row);rows.append(row)
    # Deterministic balanced cap by task type; not a claim of complete document training.
    out=[];seen=set()
    for split in ("train","held"):
        for kind in ("typed_lookup","missing","archive_recall"):
            subset=sorted((x for x in rows if x["split"]==split and x["kind"]==kind),key=lambda x:x["id"])
            n=0
            for x in subset:
                sig=digest([x["q"],x["a"]])
                if sig in seen:continue
                seen.add(sig);out.append(x);n+=1
                if n==MAX_ROWS_PER_SPLIT_PER_DOC//3:break
    return out
def gh(endpoint):
    raw=subprocess.check_output(["gh","api",endpoint],timeout=45,stderr=subprocess.DEVNULL)
    if len(raw)>20_000_000:raise ValueError("API_RESPONSE_LIMIT")
    return strict(raw)
def classify(path):
    p=path.lower()
    if p.startswith("assets/hrain-full-memory/") or "/generated/" in p or p.startswith("eye/generated/"):
        return "GENERATED_INDEX_REVIEW"
    if SENSITIVE.search(p):return "SENSITIVE_PATH_REVIEW"
    if p.endswith(".json"):return "JSON_REVIEW"
    if p.endswith((".py",".js",".ts",".c",".cpp",".h",".rs",".go",".java",".md",".txt",".yaml",".yml")):return "SOURCE_OR_DOC_REVIEW"
    return "OTHER"
def inventory(name,category):
    # No private tree requests. Inaccessible repositories stay unresolved.
    try:
        meta=gh("repos/"+OWNER+"/"+quote(name,safe=""))
        if meta.get("private") or meta.get("visibility")!="public":
            return {"category":category,"status":"NONPUBLIC_EXCLUDED"}
        if meta["full_name"].casefold()!=(OWNER+"/"+name).casefold():raise ValueError("REPO_ID_MISMATCH")
        repo=meta["full_name"]
        if name=="janus-meta-registry":commit=REG
        else:
            ref=gh("repos/"+repo+"/git/ref/heads/"+quote(meta["default_branch"],safe="/"))
            commit=ref["object"]["sha"]
        assert re.fullmatch(r"[0-9a-f]{40}",commit)
        tree=gh("repos/"+repo+"/git/trees/"+commit+"?recursive=1")
        entries=[]
        for x in tree["tree"]:
            if x["type"]!="blob":continue
            cls=classify(x["path"])
            # Do not publish sensitive path names; keep aggregate counts only.
            entries.append({"path":x["path"] if cls!="SENSITIVE_PATH_REVIEW" else None,
                            "blob":x["sha"],"bytes":x.get("size",0),"class":cls})
        counts=collections.Counter(x["class"] for x in entries)
        return {"repo":repo,"category":category,"status":"PARTIAL_TREE" if tree.get("truncated") else "INVENTORIED",
                "commit":commit,"counts":dict(counts),"json_total":sum(x["path"] is not None and x["path"].lower().endswith(".json") for x in entries),
                "blob_count":len(entries),"entries":entries}
    except (subprocess.SubprocessError,ValueError,KeyError,AssertionError):
        return {"category":category,"status":"UNRESOLVED"}
def selftest():
    o={"a/b":{"~x":[None,False,0,"0",[],{}]}}
    assert resolve(o,"/a~1b/~0x/0") is None
    assert resolve(o,"/a~1b/~0x/1") is False
    assert resolve(o,"/a~1b/~0x/6") is MISSING
    assert resolve(o,"/a~1b/~0x/01") is MISSING
    assert envelope(None)!=envelope(MISSING) and canon(envelope(False))!=canon(envelope(0))
    assert resolve(o,"/a~1b/~0x/4")==[]
    assert resolve(o,"/a~1b/~0x/5")=={}
    assert not safe({"api_key":"example"}) and not safe({"x":1.1})
    for x in ('{"x":1,"x":2}','{"x":NaN}'):
        try:strict(x)
        except ValueError:continue
        raise AssertionError("invalid JSON accepted")
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--registry",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();selftest();a.out.mkdir(parents=True,exist_ok=False)
    docs={f:source(a.registry/f,s) for f,(s,_,_) in ROOTS.items()}
    h=source(a.registry/"assets/hrain-full-memory/manifest.json",HRAIN_BLOB)
    assert h["coverage"]["coverage_complete"] and h["authority"]["read_only"]
    rows=[];seen=set()
    for file,doc in docs.items():
        for r in compile_rows(file,doc,ROOTS[file][0]):
            sig=digest([r["q"],r["a"]])
            if sig not in seen:rows.append(r);seen.add(sig)
    train=[r for r in rows if r["split"]=="train"];held=[r for r in rows if r["split"]=="held"]
    assert train and held and not {x["group"] for x in train}&{x["group"] for x in held}
    assert {x["source"]["path"] for x in train}==set(ROOTS)
    assert not {x["q"] for x in train}&{x["q"] for x in held}
    for split,rr in (("train",train),("held",held)):
        with (a.out/(split+".jsonl")).open("w",encoding="utf-8") as f:
            for r in rr:
                assert strict(r["a"])["found"] in (True,False)
                f.write(canon(r)+"\n")
    inv=docs[OMNI]["inventory"]
    targets=[(name,cat) for cat in ("central","research","physical","applied","external") for name in inv[cat]]
    assert len(targets)==54 and len({n.casefold() for n,c in targets})==54
    assert all(re.fullmatch(r"[A-Za-z0-9_.-]+",n) for n,c in targets)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        inventories=list(pool.map(lambda t:inventory(*t),targets))
    with (a.out/"repo_inventory.jsonl").open("w",encoding="utf-8") as f:
        for r in inventories:f.write(canon(r)+"\n")
    report={"schema":"janus.g3.json_curriculum.v1","registry_commit":REG,
        "hrain_catalog_digest":h["catalog_digest"],"hrain_catalog_source_commit":h.get("source_commit"),
        "source_blobs":{f:s for f,(s,_,_) in ROOTS.items()},"repo_targets":len(targets),
        "inventory_status":dict(collections.Counter(x["status"] for x in inventories)),
        "inventory_summary":[{k:v for k,v in x.items() if k!="entries"} for x in inventories],
        "train_count":len(train),"held_count":len(held),"train_digest":digest(train),"held_digest":digest(held),
        "by_kind":{s:dict(collections.Counter(x["kind"] for x in rr)) for s,rr in (("train",train),("held",held))},
        "by_document":{f:{"train":sum(x["source"]["path"]==f for x in train),"held":sum(x["source"]["path"]==f for x in held)} for f in ROOTS},
        "weights_changed":False,"training_started":False,"all_repo_contents_read":False,
        "limitations":["Only four pinned curated public documents produce training examples; repo inventory is metadata only.",
            "Same document and related NIMB lineage holdouts, not independent SNAP. Generated indices and sensitive paths require review.",
            "No arbitrary JSON instruction execution. No automatic truth admission. No full byte-exact float support.",
            "No private repository tree requests. No training on other repository content until reviewed."],"authority_delta":0}
    write(a.out/"report.json",report)
    print("JANUS_JSON_CURRICULUM_REPORT "+canon(report),flush=True)
if __name__=="__main__":main()
