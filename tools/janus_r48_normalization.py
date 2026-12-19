"""R4.8: preserve R471 candidate and replay strict normalization on actual outputs.
Pure format conversion only; no repair of semantic errors, no model promotion."""
import argparse,hashlib,time,zipfile,unittest
from pathlib import Path
from janus_autodidact_method_memory import strict,canon,load_pinned,gitblob
from janus_g3_hereditary_custody import require,safetensors,same_config,persist,read_member,PARENT
from janus_autodidact_semantic_r47 import unwrap,evaluate
PIN={"blob":"319a19e74d1690368b5803b80b193ef353c4d20c","commit":"42c389c7614357573dc84d64e8a71327d9328bbe","path":"data/JANUS-R471-CPU-SEMANTIC-PLASTICITY-RESULT-20261204.json"}
CHILD="79b9fbbd7f26e755e9cee29e61e87caad98a969cca4673459f32537ee67fdf61"
EXAM="fd2e6d99d629919c870577e2aa644b51b4575761"
def sha(b):return hashlib.sha256(b).hexdigest()
def normalize(raw):
    try:
        v=strict(unwrap(raw))
        if not isinstance(v,dict):return None
        return canon(v)
    except (ValueError,TypeError):return None
class Tests(unittest.TestCase):
    def test_fence(self):self.assertEqual(normalize('```json\n{"a": false}\n```'),'{"a":false}')
    def test_duplicate(self):self.assertIsNone(normalize('{"x":1,"x":2}'))
    def test_invalid(self):self.assertIsNone(normalize('{"a":NaN}'))
    def test_no_guess(self):self.assertIsNone(normalize('answer: {"x":2}'))
    def test_no_repair(self):self.assertEqual(normalize('{"x":"0"}'),'{"x":"0"}')
    def test_no_array(self):self.assertIsNone(normalize('[]'))
    def test_nested(self):self.assertEqual(normalize('{"a":[false,0,null,{}]}'),'{"a":[false,0,null,{}]}')
def main():
    p=argparse.ArgumentParser()
    for k in ("receipt","exam","weights","parent","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    d=load_pinned(a.receipt,PIN);r=d["actual_report"]
    require(r["candidate_sha256"]==CHILD and r["research_gate"] is False and r["production_admission"] is False,"RECEIPT")
    b=a.exam.read_bytes();require(gitblob(b)==EXAM,"EXAM");exam={x["id"]:x for x in strict(b)}
    require(len(exam)==34,"EXAM_COUNT")
    require(a.weights.stat().st_size<12_000_000 and sha(a.weights.read_bytes())=="749b1da8d838c387bdddb081229e2314b2020a0839c1ee01654ce16ad61ba479","ARCHIVE")
    with zipfile.ZipFile(a.weights) as z:
        child=read_member(z,"candidate/selective/adapter_model.safetensors",8_000_000);conf=read_member(z,"candidate/selective/adapter_config.json",100_000)
    spec,n=safetensors(child,CHILD);ps,pn=safetensors((a.parent/"adapter_model.safetensors").read_bytes(),PARENT)
    same_config((a.parent/"adapter_config.json").read_bytes(),conf);require(spec==ps and n==pn,"LAYOUT")
    dst=a.out/"rejected"/CHILD;persist(dst/"adapter_model.safetensors",child);persist(dst/"adapter_config.json",conf)
    persist(dst/"lineage.json",(canon({"parent":r["research_parent"],"origin":PARENT,"candidate":CHILD,"decision":"REJECTED_SEMANTIC_REGRESSION","source":PIN,"production_admission":False})+"\n").encode())
    records=[]
    for arm,turns in sorted(r["raw_arms"].items()):
        for t in turns:
            if t["id"] not in exam:continue
            expected=exam[t["id"]]["expected"];original=evaluate(t["raw"],expected)
            start=time.perf_counter_ns();raw=normalize(t["raw"]);elapsed=time.perf_counter_ns()-start
            after=evaluate(raw,expected) if raw is not None else {"strict_exact":False}
            require(original["normalized_exact"]==after["strict_exact"],"FORMAT_CONVERSION_CHANGED_SCORE")
            records.append({"arm":arm,"id":t["id"],"strict_before":original["strict_exact"],"semantic_before":original["normalized_exact"],"strict_after":after["strict_exact"],"output":raw,"normalization_ns":elapsed})
    require(len(records)==102,"RECORDS")
    metrics={arm:{k:sum(x[k] for x in records if x["arm"]==arm) for k in ("strict_before","semantic_before","strict_after")} for arm in r["raw_arms"]}
    require(metrics["origin"]["strict_after"]==31,"ORIGIN_EXPECTED")
    report={"schema":"janus.autodidact.r48.normalization_replay.v1","source":PIN,"candidate_custody":CHILD,"records":records,"metrics":metrics,"production_admission":False,"break_even":None,"scope":"Offline replay of existing outputs, not fresh model calls. No semantic correction or new learned skill. Normalizer does not know gold answer. Structured result must pass independent validation before use."}
    persist(a.out/"report.json",(canon(report)+"\n").encode())
    print("JANUS_R48_REPORT "+canon({k:v for k,v in report.items() if k!="records"}),flush=True)
if __name__=="__main__":main()
