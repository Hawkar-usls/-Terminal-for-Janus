#!/usr/bin/env python3
"""R4.7: strict-format and typed-semantics separation; immutable custody.
No production promotion. Only fixed, reviewed source blobs and archive."""
import argparse,hashlib,json,re,unittest,zipfile,time
from pathlib import Path
from janus_autodidact_method_memory import strict,canon,verify_chain,append,costs,load_pinned,paired_metrics,summary
from janus_g3_hereditary_custody import safetensors,same_config,persist,read_member,require,PARENT
PIN={"blob":"8e93c0b0800688b3548cb9e885c8e2dda540ef5b","commit":"8ca02f367794621571b91fb28fd817a5d9449b8d","path":"data/JANUS-AUTODIDACT-R46-G3-MULTISKILL-RESULT-20261204.json"}
EXTERNAL={"repository":"json-schema-org/JSON-Schema-Test-Suite","commit":"e2a68a15cd490750fd6b95e604e4054d7d978d1f","path":"validation/tests/type.json","blob":"08eb4f41c01436c795d7663355819dc90fc2f304"}
ZIP_SHA="9f300d043ebc4914b12bb069f38c4d4effc21bbd7920b5567c912c797a68fa9b"
SPECIALIST="2c774bfa9435694ba3631845c15061b7dfb6830e854018adf852a9b6d80c116a"
OLD_HEAD="1aa7dd46faeeb91279c5fc808c776b45d6b5139d7ce91e949120b64439ed5c4a"
def sha(b):return hashlib.sha256(b).hexdigest()
def save(p,x):persist(p,(canon(x)+"\n").encode())
def unwrap(s):
    # Only one whole fenced block, never search prose for an arbitrary JSON fragment.
    m=re.fullmatch(r"\s*```(?:json|javascript)?[ \t]*\r?\n(.*?)\r?\n```\s*",s,re.S|re.I)
    return m.group(1) if m else s
def parse(s):
    try:return True,strict(s)
    except (ValueError,TypeError):return False,None
def typed_equal(a,b):
    # JSON numbers: integer/float distinct for this stricter serialization exam;
    # bool != int, strings never decoded recursively.
    return canon(a)==canon(b)
def evaluate(raw,expected):
    ok,value=parse(raw);normal,nvalue=parse(unwrap(raw))
    return {"strict_json":ok,"strict_exact":ok and typed_equal(value,expected),
      "normalized_exact":normal and typed_equal(nvalue,expected),
      "normalized_parse":normal,"deterministic_normalizer":canon(nvalue) if normal else None}
def external_rows(path):
    j=load_pinned(path,EXTERNAL);require(isinstance(j,dict),"EXTERNAL_STRUCTURE")
    values={canon(x["data"]):x["data"] for group in j["tests"] for x in group["tests"] if "data" in x}
    rows=[]
    for i,(key,v) in enumerate(sorted(values.items())):
        # Independent source values, our transformation and prompts are authored.
        name="sample_"+str(i);obj={"payload":v,"tag":name}
        rows.append({"id":"external-synthesis-"+str(i),"kind":"external_synthesis","q":"Return a single JSON object with payload equal to the JSON value "+key+" and tag equal to "+canon(name)+". Preserve its type. No Markdown.","expected":obj,"operation":"construct","input":{"payload":v,"tag":name},"source":EXTERNAL})
        rows.append({"id":"external-lookup-"+str(i),"kind":"external_lookup","q":"JSON data: "+canon(obj)+". Retrieve /payload. Return a JSON object with found=true and value equal to the original value (not a string conversion).","expected":{"found":True,"value":v},"operation":"lookup","input":obj,"pointer":"/payload","source":EXTERNAL})
    require(len(rows)>=16 and len(rows)<=200,"EXTERNAL_COUNT")
    return rows
def deterministic(row):
    if row["operation"]=="construct":return canon(row["input"])
    if row["operation"]=="lookup":
        x=row["input"]
        for k in row["pointer"].split("/")[1:]:
            k=k.replace("~1","/").replace("~0","~")
            if not isinstance(x,dict) or k not in x:return '{"found":false}'
            x=x[k]
        return canon({"found":True,"value":x})
    raise ValueError("unknown operation")
class Tests(unittest.TestCase):
    def test_bool_int(self):self.assertFalse(typed_equal(True,1))
    def test_zero_string(self):self.assertFalse(typed_equal("0",0))
    def test_null_missing(self):self.assertFalse(typed_equal({"a":None},{}))
    def test_nested_string(self):self.assertFalse(typed_equal({"a":"{}"},{"a":{}}))
    def test_list_object(self):self.assertFalse(typed_equal([],{}))
    def test_order(self):self.assertTrue(typed_equal({"a":1,"b":2},{"b":2,"a":1}))
    def test_fence(self):self.assertEqual(evaluate('```json\n{"a":false}\n```',{"a":False})["normalized_exact"],True)
    def test_strict_fence(self):self.assertFalse(evaluate('```json\n{}\n```',{})["strict_exact"])
    def test_duplicate(self):self.assertFalse(evaluate('{"x":1,"x":2}',{"x":2})["normalized_parse"])
    def test_no_prose(self):self.assertFalse(evaluate('result: {}',{})["normalized_parse"])
    def test_nonfinite(self):self.assertFalse(evaluate('{"x":NaN}',{})["normalized_parse"])
    def test_missing(self):self.assertEqual(deterministic({"operation":"lookup","input":{},"pointer":"/a"}),'{"found":false}')
def main():
    p=argparse.ArgumentParser()
    for k in ("previous","parent","receipt","weights","external","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    old=(a.previous/"journal.jsonl").read_bytes();rows=[strict(l) for l in old.splitlines()]
    require(len(rows)==19 and verify_chain(rows)==OLD_HEAD,"JOURNAL")
    d=load_pinned(a.receipt,PIN);r=d["actual_report"]
    require(r["base_unchanged"] and r["parent_unchanged"] and r["production_admission"] is False,"AUTHORITY")
    require(a.weights.stat().st_size<=24_000_000 and sha(a.weights.read_bytes())==ZIP_SHA,"ARCHIVE")
    pb=(a.parent/"adapter_model.safetensors").read_bytes();pc=(a.parent/"adapter_config.json").read_bytes()
    ps,n=safetensors(pb,PARENT);preserved=[];added=[]
    with zipfile.ZipFile(a.weights) as z:
        for s in r["skills"]:
            b={}
            for x in s["baseline_dev"]:
                v=b.setdefault(x["kind"],{"correct":0,"total":0});v["correct"]+=int(x["correct"]);v["total"]+=1
            for arm in s["arms"]:
                name=arm["name"];expected=arm["sha256"]
                require(re.fullmatch(r"(typed_lookup|json_synthesis)_(sft|anchored_preference)",name) is not None,"NAME")
                raw=read_member(z,"candidates/"+name+"/adapter_model.safetensors",8_000_000);conf=read_member(z,"candidates/"+name+"/adapter_config.json",100_000)
                spec,count=safetensors(raw,expected);same_config(pc,conf);require(spec==ps and count==n,"LAYOUT")
                dst=a.out/"candidates"/expected;persist(dst/"adapter_model.safetensors",raw);persist(dst/"adapter_config.json",conf)
                rec={"name":name,"sha256":expected,"parent":PARENT,"decision":"FORMAT_SPECIALIST_ONLY" if expected==SPECIALIST else "RESEARCH_ONLY_NOT_ADMITTED","production_admission":False}
                save(dst/"lineage.json",rec);preserved.append(rec)
                e={"source":PIN,"run":"47401490443","scope":"r46_development","method":arm["method"],"skill":s["skill"],"model_family":"G3_1.5B_LoRA","parent":PARENT,"candidate":expected,
                   "measurements":{"class_deltas":paired_metrics(b,arm["metrics"]),"strict_format_gate":arm["eligible"]},
                   "cost":costs(cpu_seconds=arm["train_cpu_seconds"]+arm["reference_cpu_seconds"],input_tokens=arm["input_tokens"]+arm["reference_tokens"],optimizer_updates=arm["steps"]),
                   "cost_scope":"training and reference only, not full run","decision":"DEVELOPMENT_ONLY" if s["selection"]==name else "NOT_SELECTED","decision_reason":"strict-format development; not semantic admission"}
                rows,ok=append(rows,e);require(ok,"APPEND");added.append(e)
    s=next(x for x in r["skills"] if x["skill"]=="json_synthesis");expected=d["review"]["expected_synthesis_values"]
    bb=[x for x in s["final"]["before"] if x["kind"]=="synthesis"];aa=[x for x in s["final"]["after"] if x["kind"]=="synthesis"]
    diagnostic=[]
    for x,y,v in zip(bb,aa,expected):
        t=time.perf_counter_ns();p=evaluate(x["raw"],v);q=evaluate(y["raw"],v);ns=time.perf_counter_ns()-t
        diagnostic.append({"id":x["id"],"parent":p,"specialist":q,"parser_pair_ns":ns})
    counts={k:{m:sum(x[k][m] for x in diagnostic) for m in ("strict_exact","normalized_exact")} for k in ("parent","specialist")}
    regressions=[x["id"] for x in diagnostic if x["parent"]["normalized_exact"] and not x["specialist"]["normalized_exact"]]
    require(counts["parent"]["normalized_exact"]==7 and counts["specialist"]["normalized_exact"]==7 and len(regressions)==1,"R46_REVIEW")
    e={"source":PIN,"run":"47401490443","scope":"r46_posthoc_semantic","method":"sft","skill":"json_synthesis","model_family":"G3_1.5B_LoRA","parent":PARENT,"candidate":SPECIALIST,
      "measurements":{"counts":counts,"semantic_regressions":regressions},"cost":costs(),"cost_scope":"posthoc diagnostic, training counted separately","decision":"HOLD","decision_reason":"per-item normalized semantic regression"}
    rows,ok=append(rows,e);require(ok,"FINAL_APPEND");added.append(e)
    for e in added:rows,ok=append(rows,e);require(not ok,"REPLAY")
    require(len(rows)==24 and rows[:19]==[strict(l) for l in old.splitlines()],"HISTORY")
    persist(a.out/"journal.jsonl","".join(canon(x)+"\n" for x in rows).encode())
    save(a.out/"receipt_cursor.json",{"previous_head":OLD_HEAD,"journal_head":verify_chain(rows),"events":[x["event_key"] for x in rows],"parent":PARENT,"mastered_document_ids":[]})
    ext=external_rows(a.external);result=[]
    for x in ext:
        t=time.perf_counter_ns();raw=deterministic(x);elapsed=time.perf_counter_ns()-t
        result.append({"id":x["id"],"kind":x["kind"],"correct":evaluate(raw,x["expected"])["strict_exact"],"nanoseconds":elapsed})
    require(all(x["correct"] for x in result),"BASELINE")
    save(a.out/"external_exam.json",ext);save(a.out/"r46_format_diagnostic.json",diagnostic)
    report={"schema":"janus.autodidact.r47.custody.v1","journal_events":len(rows),"journal_head":verify_chain(rows),"preserved":preserved,"diagnostic":counts,"semantic_regressions":regressions,
       "external_source":EXTERNAL,"external_rows":len(ext),"deterministic_baseline_correct":sum(x["correct"] for x in result),"deterministic_baseline":result,
       "break_even":None,"parent":PARENT,"new_parent_admitted":False,"production_admission":False,"limitations":["External source values are independent; our prompt construction and expected outputs are authored. Deterministic baseline receives structured operation and data, not natural language.","R46 diagnostic post-hoc, not a fresh neural exam. No native SNAP or automatic admission. No equivalent-quality downstream payback proved."]}
    save(a.out/"report.json",report);print("JANUS_R47_CUSTODY "+canon(report),flush=True)
if __name__=="__main__":main()
