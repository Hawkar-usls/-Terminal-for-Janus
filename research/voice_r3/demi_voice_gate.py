"""Mandatory read-only DemiHead adapter for the VOICE R5 candidate.
KETO accounts for evidence roots; exact-value validation is a separate local guard.
It does not establish truth, source independence, or semantic correctness of free speech.
"""
import hashlib, importlib.util, json, re
from pathlib import Path
PIN="91ef855a6f7119a733990c8f3adeb478e79beb05"
def canonical(o):return json.dumps(o,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()
def seal(o):return dict(o,sha256=hashlib.sha256(canonical(o)).hexdigest())
class Gate:
    def __init__(self,head):
        import subprocess
        assert subprocess.check_output(["git","-C",str(head),"rev-parse","HEAD"],text=True).strip()==PIN
        spec=importlib.util.spec_from_file_location("demihead_keto",Path(head)/"tools/keto_reference.py")
        self.keto=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.keto)
    def account(self,case,text,presentations):
        # Unknown source or freshness never becomes a positive witness.
        if not presentations:
            presentations=[dict(presentation_id="missing",relation="unknown",freshness="unknown",independence="unknown")]
        return self.keto.summarize_case(dict(schema="janus.demihead.keto_case.v1",case_id=case,
             claim=dict(text=text,language="ru",high_stakes=False),presentations=presentations))
    def before(self,case,question,spans,status):
        rows=[]
        for span in spans:
            if hashlib.sha256(span["text"].encode()).hexdigest()!=span["span_sha256"]:
                raise ValueError("SPAN_HASH_MISMATCH")
            origin=span["origin"]
            if origin.get("repository")!="Hawkar-usls/janus-meta-registry":raise ValueError("OUTSIDE_ARCHIVE")
            # Same archived object cannot count as multiple independent roots.
            rows.append(dict(presentation_id=span["id"],root_id=span["sha256"],source_class="archived_primary_bytes",
               relation="unknown",freshness="unknown",independence="unknown"))
        report=self.account(case+":pre",question,rows)
        return seal(dict(stage="PRE_INFERENCE",case=case,question=question,span_hashes=[x["span_sha256"] for x in spans],
                         status_hash=hashlib.sha256(canonical(status)).hexdigest(),demihead_commit=PIN,
                         keto=report,authorized_for_inference=True,archive_is_not_instruction=True))
    def after(self,case,answer,stop,pre,expected=None):
        check=dict(pre);digest=check.pop("sha256")
        if hashlib.sha256(canonical(check)).hexdigest()!=digest or pre["case"]!=case:raise ValueError("PRE_RECEIPT_MISMATCH")
        result="HOLD_SEMANTIC_REVIEW";accounts=[]
        if stop!="EOS" or not answer.strip() or "\ufffd" in answer:result="HOLD_INCOMPLETE"
        elif expected is not None:
            if isinstance(expected,list):
                match=re.fullmatch(r"\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\.?\s*",answer)
                observed=[int(v) for v in match.groups()] if match else None
                # These are comparisons against one frozen manifest, not independent corroboration.
                for i,value in enumerate(expected):
                    got=observed[i] if observed else None
                    relation="unknown" if got is None else "supports" if got==value else "contradicts"
                    accounts.append(self.account(case+":"+str(i),str(got),[dict(presentation_id="manifest_field_"+str(i),
                       root_id="G13_manifest",source_class="verified_frozen_manifest",relation=relation,
                       freshness="current",independence="unknown")]))
                result="ADMIT_EXACT_SNAPSHOT_VALUES" if observed==expected else "HOLD_FACT_MISMATCH"
            elif expected=="unknown":
                accounts.append(self.account(case+":unknown",answer,[]))
                result="ADMIT_BOUNDED_ABSTENTION" if answer.strip().lower().rstrip(".")=="неизвестно" else "HOLD_UNKNOWN_NOT_RESPECTED"
        if not accounts:accounts.append(self.account(case+":free",answer,[]))
        return seal(dict(stage="POST_INFERENCE",case=case,pre_sha256=digest,raw_sha256=hashlib.sha256(answer.encode()).hexdigest(),
           stop=stop,decision=result,keto=accounts,scope="frozen_snapshot_not_live_state",
           release_allowed=result.startswith("ADMIT_"),free_text_review_required=expected is None,authority_delta=0,demihead_commit=PIN))
def self_test(gate):
    status={"snapshot":"G13"};span={"id":"M1","text":"test","span_sha256":hashlib.sha256(b"test").hexdigest(),"sha256":"root","origin":{"repository":"Hawkar-usls/janus-meta-registry"}}
    dup=dict(span,id="M2");pre=gate.before("test","q",[span,dup],status)
    assert pre["keto"]["accounting"]["root_count"]==1
    assert pre["keto"]["accounting"]["authenticated_independent_root_count"]==0
    assert pre["keto"]["evidence_state"]=="UNRESOLVED"
    assert gate.after("test","13, 7034, 100873301","EOS",pre,[13,7034,100873301])["release_allowed"]
    assert not gate.after("test","20, 7034, 15097867947","EOS",pre,[13,7034,100873301])["release_allowed"]
    assert not gate.after("test","13, 7034, 100873301","LIMIT",pre,[13,7034,100873301])["release_allowed"]
    assert not gate.after("test","Я всё знаю","EOS",pre)["release_allowed"]
    assert gate.after("test","неизвестно","EOS",pre,"unknown")["release_allowed"]
    assert not gate.after("test","108","EOS",pre,"unknown")["release_allowed"]
    try:gate.before("test","q",[dict(span,text="changed")],status)
    except ValueError:pass
    else:raise AssertionError("tamper admitted")
    try:gate.after("test","неизвестно","EOS",dict(pre,question="changed"),"unknown")
    except ValueError:pass
    else:raise AssertionError("receipt tamper admitted")
    return {"checks":11,"status":"PASS","scope":"synthetic gate controls, not language quality"}
