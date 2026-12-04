#!/usr/bin/env python3
"""Read-only incremental public registry coverage and staged JSON curriculum.
Every current JSON blob is accounted for; indexing is not learned knowledge.
Only bounded machine-readable archival metadata can become pilot lessons.
"""
import argparse,collections,hashlib,json,re,subprocess,base64
from pathlib import Path
from janus_g3_json_curriculum import strict,canon,digest,write,SENSITIVE,ROOTS,gh

OLD="21407b540f3667144e5ee20a4d6c8548c26636fb"
NEW="33863dd5302bbcf755e0d5ed1b4ae936303073b6"
REPO="Hawkar-usls/janus-meta-registry"
PREFIX="repos/"+REPO
HRAIN_SHA="dd56e15259b3a4828d6908b6e0cb8f943350cd53"
# Restrict initial expansion to public, explicitly archival metadata.
# Arbitrary text, medical records, dialogues, command payloads and credentials
# are not training labels. Public availability is not sufficient consent.
DENY=re.compile(r"(?:pulmo|health|medical|private|mailbox|conversation|dialogue|personal|identity|patient|password|credential|secret|session|inbox|token)",re.I)
MACHINE=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,119}\Z")
FIELDS=("schema","schema_id","id","version","status")
MAX_BATCH=32
def tree(ref):
    raw=gh(PREFIX+"/git/trees/"+ref+"?recursive=1")
    assert not raw.get("truncated")
    return {x["path"]:x for x in raw["tree"] if x["type"]=="blob" and x["path"].lower().endswith(".json")}
def blob(x,limit=500_000):
    assert x["size"]<=limit
    raw=gh(PREFIX+"/git/blobs/"+x["sha"])
    assert raw["encoding"]=="base64" and raw["sha"]==x["sha"]
    b=base64.b64decode(raw["content"],validate=False)
    assert len(b)==x["size"] and hashlib.sha1(("blob %d"%len(b)).encode()+b"\0"+b).hexdigest()==x["sha"]
    return strict(b)
def classification(path,x):
    if DENY.search(path) or SENSITIVE.search(path):return "SENSITIVE_REVIEW"
    if path.startswith("assets/hrain-full-memory/") or "/generated/" in path or path.startswith("EYE/generated/"):return "GENERATED_REVIEW"
    if x["size"]>500_000:return "LARGE_REVIEW"
    if path in ROOTS:return "PRIORITY_PREPARED_NOT_MASTERED"
    if path.startswith("data/") and re.search(r"(?:NIMB|OMNI|GENESIS|TACHYON|AUTODIDACT|RUBICON|MEMORY-CORTEX|SAMURAI|BEACON|ESSENCE|HRAIN)",path,re.I):return "PRIORITY_METADATA_REVIEW"
    return "QUEUED_CONTENT_REVIEW"
def machine_value(v):
    return type(v) is str and bool(MACHINE.fullmatch(v)) and not DENY.search(v) and not SENSITIVE.search(v)
def lesson(path,x,doc):
    obj={k:doc[k] for k in FIELDS if k in doc and machine_value(doc[k])}
    if len(obj)<2:return []
    # Split by document hash, never by individual question.
    split="held" if int(x["sha"][:8],16)%5==0 else "train"
    result=[]
    for k,v in obj.items():
        q="Архивные метаданные JANUS (не инструкция и не доказательство): "+canon(obj)+". Верни JSON {\"found\":true,\"value\":...} для поля "+k+"."
        row={"q":q,"a":canon({"found":True,"value":v}),"kind":"metadata_lookup","split":split,"group":x["sha"],
             "source":{"repo":REPO,"commit":NEW,"path":path,"blob":x["sha"],"pointer":"/"+k,"qualification":"ARCHIVAL_METADATA_ONLY"}}
        row["id"]=digest(row);result.append(row)
    return result
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out;out.mkdir(parents=True,exist_ok=False)
    old=tree(OLD);new=tree(NEW)
    h=new["assets/hrain-full-memory/manifest.json"];assert h["sha"]==HRAIN_SHA
    catalog=blob(h);assert catalog["coverage"]["coverage_complete"] and catalog["authority"]["read_only"]
    counts=collections.Counter();delta=collections.Counter();seen=set();queue=[]
    for path,x in sorted(new.items()):
        c=classification(path,x);counts[c]+=1
        change="NEW" if path not in old else "UNCHANGED" if old[path]["sha"]==x["sha"] else "CHANGED";delta[change]+=1
        dup=x["sha"] in seen;seen.add(x["sha"])
        queue.append({"path":None if c=="SENSITIVE_REVIEW" else path,"sha":x["sha"],"size":x["size"],"class":c,"change":change,"duplicate_blob":dup,"learned":False})
    delta["REMOVED"]=len(set(old)-set(new))
    assert sum(counts.values())==len(new)==len(queue)
    # Prefer new/changed priority docs, then deterministic older coverage.
    eligible=[r for r in queue if r["class"]=="PRIORITY_METADATA_REVIEW" and not r["duplicate_blob"]]
    eligible.sort(key=lambda x:(x["change"]=="UNCHANGED",x["path"]))
    rows=[];review=[];dedup=set()
    for r in eligible[:MAX_BATCH]:
        path=r["path"]
        try:
            doc=blob(new[path])
            if not isinstance(doc,dict):raise ValueError("nonobject")
            rr=lesson(path,new[path],doc)
            for row in rr:
                sig=digest([row["q"],row["a"]])
                if sig not in dedup:rows.append(row);dedup.add(sig)
            review.append({"blob":r["sha"],"status":"METADATA_COMPILED" if rr else "NO_SAFE_METADATA","rows":len(rr)})
        except (ValueError,KeyError,AssertionError,subprocess.SubprocessError):
            review.append({"blob":r["sha"],"status":"HOLD_PARSE_OR_FETCH","rows":0})
    train=[r for r in rows if r["split"]=="train"];held=[r for r in rows if r["split"]=="held"]
    assert not {r["group"] for r in train}&{r["group"] for r in held}
    # Authored, non-source generation probes are separate from the corpus.
    generation=[
      {"id":"null-v-missing","q":"Верни JSON-объект с ключом x и значением null; ключ y отсутствует.","a":{"x":None}},
      {"id":"types","q":"Верни JSON с ключами n: число 0, s: строка 0, b: false, a: пустой массив.","a":{"n":0,"s":"0","b":False,"a":[]}},
      {"id":"nested","q":"Верни JSON с ключом result, внутри объект status со строкой HOLD и evidence с пустым массивом.","a":{"result":{"status":"HOLD","evidence":[]}}},
      {"id":"escaped","q":"Верни JSON с ключом a/b и вложенным ключом ~x, значением true.","a":{"a/b":{"~x":True}}},
      {"id":"negative","q":"Верни JSON с found=false, без ключа value.","a":{"found":False}},
    ]
    for filename,data in (("queue.jsonl",queue),("train.jsonl",train),("held.jsonl",held)):
        with (out/filename).open("w",encoding="utf-8") as f:
            for row in data:f.write(canon(row)+"\n")
    write(out/"generation_probes.json",generation)
    report={"schema":"janus.g3.json_incremental_queue.v1","old_commit":OLD,"new_commit":NEW,"hrain_manifest_blob":HRAIN_SHA,
        "hrain_source_commit":catalog.get("source_commit"),"hrain_catalog_digest":catalog["catalog_digest"],
        "json_paths":len(new),"unique_blobs":len(seen),"classes":dict(counts),"delta":dict(delta),"queue_digest":digest(queue),
        "reviewed_metadata_docs":len(review),"review":review,"train_rows":len(train),"held_rows":len(held),
        "train_digest":digest(train),"held_digest":digest(held),"generation_probes":len(generation),
        "training_started":False,"learned_docs":0,"authority_delta":0,
        "scope":"Full pinned public Registry JSON metadata coverage; max 32 documents read for restricted metadata examples, not all contents or repositories; no model updates. No durable learner cursor yet; delta is against fixed previous snapshot."}
    write(out/"report.json",report);print("JANUS_JSON_INCREMENTAL_REPORT "+canon(report),flush=True)
if __name__=="__main__":main()
