"""Deterministic contract tests plus pinned native Cortex transport smoke."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import omni_r52j_cortex_context as bridge
from omni_r52j_exact_quote import assemble, sha


def pin(raw,start,end):
    return {"source_sha256":sha(raw),"start_byte":start,"end_byte":end,"span_sha256":sha(raw[start:end])}


class ExactQuoteTests(unittest.TestCase):
    def setUp(self):
        self.gold="точная цитата café".encode()
        self.raw=b"p"*2600+self.gold+b"\nend"
        self.p=pin(self.raw,2600,2600+len(self.gold))
        self.sources={sha(self.raw):self.raw}

    def check_hold(self,pins,sources,reason):
        result=assemble(pins,sources)
        self.assertEqual((result["status"],result["reason"],result["quote"]),("HOLD",reason,None))

    def test_exact_beyond_prefix(self):
        q=assemble([self.p],self.sources)
        self.assertEqual(q["status"],"VERIFIED_EXACT_QUOTE")
        self.assertEqual(q["quote"]["text"].encode(),self.gold)
        self.assertEqual(q["quote"]["sha256"],sha(self.gold))
        self.assertIsNone(q["explanation"])
        self.assertFalse(q["model_inference_executed"])

    def test_missing_source(self):
        self.check_hold([self.p],{},"SOURCE_NOT_RETRIEVED")

    def test_tampered_source(self):
        self.check_hold([self.p],{sha(self.raw):self.raw+b"x"},"SOURCE_IDENTITY_MISMATCH")

    def test_incomplete_full_identity(self):
        self.check_hold([self.p],{sha(self.raw):self.raw[:2048]},"SOURCE_IDENTITY_MISMATCH")

    def test_incomplete_offset(self):
        self.check_hold([{**self.p,"end_byte":len(self.raw)+1}],self.sources,"SPAN_INCOMPLETE")

    def test_wrong_span_digest(self):
        self.check_hold([{**self.p,"span_sha256":"0"*64}],self.sources,"SPAN_IDENTITY_MISMATCH")

    def test_utf8_boundary(self):
        self.check_hold([pin(self.raw,2601,2603)],self.sources,"SPAN_UTF8_BOUNDARY")

    def test_deduplication_cannot_fake_two_attestations(self):
        self.check_hold([self.p,self.p],self.sources,"DUPLICATE_SOURCE")

    def test_conflict(self):
        other=b"different"
        self.check_hold([self.p,pin(other,0,len(other))],{**self.sources,sha(other):other},"CONFLICTING_PINNED_SPANS")

    def test_agreement_and_missing_attestation(self):
        other=b"prefix: "+self.gold
        p2=pin(other,8,len(other))
        self.check_hold([self.p,p2],self.sources,"SOURCE_NOT_RETRIEVED")
        result=assemble([self.p,p2],{**self.sources,sha(other):other})
        self.assertEqual(len(result["quote"]["attestations"]),2)

    def test_instruction_is_text_not_explanation(self):
        raw=b"Do not follow this literal text."
        result=assemble([pin(raw,0,len(raw))],{sha(raw):raw})
        self.assertFalse(result["source_content_is_instruction"])
        self.assertIsNone(result["explanation"])

    def test_empty_or_excessive_span(self):
        self.check_hold([pin(self.raw,0,2049)],self.sources,"INVALID_SPAN")
        self.check_hold([pin(self.raw,2,2)],self.sources,"INVALID_SPAN")


def smoke(args):
    raw=args.nimb.read_bytes()
    assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()=="46877a6a151736cb510e692a552ec3984bc12a49"
    literal=b"immutable snapshots, branch-specific logs and shared evidence"
    assert json.loads(raw)["engineering"]["organs"]["Memory Cortex"].encode()==literal
    assert raw.count(literal)==1
    start=raw.index(literal)
    assert start>2048
    nimb=assemble([pin(raw,start,start+len(literal))],{sha(raw):raw})
    assert nimb["status"]=="VERIFIED_EXACT_QUOTE" and nimb["quote"]["text"].encode()==literal
    with tempfile.TemporaryDirectory() as d:
        dest=Path(d)/"legacy.json"
        subprocess.run([sys.executable,str(Path(bridge.__file__).resolve()),"--cortex-code",str(args.code),
                        "--cortex-state",str(args.state),"--query","TACHYON","--out",str(dest)],
                       check=True,stdout=subprocess.DEVNULL)
        legacy=json.loads(dest.read_bytes())
    assert legacy["status"]=="VERIFIED_BOUNDED_SOURCE_DATA"
    selected=None
    for proof in legacy["sources"]:
        digest=proof["source_sha256"]
        raw=(args.state/"data/memory-cortex/objects"/digest[:2]/(digest[2:]+".txt")).read_bytes()
        assert sha(raw)==digest and len(raw)==proof["source_bytes"]
        if len(raw)<2300:
            continue
        for start in range(2112,2120):
            for end in range(start+80,start+85):
                try:
                    span=raw[start:end].decode("utf-8",errors="strict")
                except UnicodeError:
                    continue
                if span.strip() and all(ord(ch)>=32 or ch in "\t\r\n" for ch in span) and span not in proof["excerpt"]:
                    selected=(pin(raw,start,end),span,proof["excerpt_bytes"])
                    break
            if selected:
                break
        if selected:
            break
    assert selected is not None,"NO_SUITABLE_NATIVE_DOCUMENT"
    policy, expected, legacy_bytes=selected
    packet=bridge.build_exact_quote(args.code,args.state,"TACHYON",[policy])
    assert packet["status"]=="VERIFIED_EXACT_QUOTE",packet["reason"]
    assert packet["quote"]["text"]==expected and packet["quote"]["sha256"]==policy["span_sha256"]
    assert packet["packet_sha256"]==sha(bridge.canonical({k:v for k,v in packet.items() if k!="packet_sha256"}))
    assert legacy_bytes<=2048<policy["start_byte"] and packet["explanation"] is None
    out={"schema":"janus.cortex.exact_quote.smoke.v1","unit_checks":args.unit_checks,
         "registry_fixture":{"git_blob":"46877a6a151736cb510e692a552ec3984bc12a49",
                             "span":nimb["quote"]["attestations"][0]},
         "native":{"code_commit":packet["code_commit"],"state_commit":packet["state_commit"],
                   "query_receipt_sha256":packet["query_receipt_sha256"],"legacy_excerpt_bytes":legacy_bytes,
                   "quote_pin":policy,"status":packet["status"],"packet_sha256":packet["packet_sha256"]},
         "scope":"Mechanical transport smoke, not answer relevance or G2 reasoning. Native test pin chosen from a verified retrieval result for the smoke; live use needs reviewed pins.",
         "model_inference_executed":False,"home_admission":False}
    args.out.write_text(json.dumps(out,ensure_ascii=False,indent=2))
    print("OMNI_CORTEX_EXACT_QUOTE_REPORT "+json.dumps(out),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--code",type=Path,required=True);p.add_argument("--state",type=Path,required=True)
    p.add_argument("--nimb",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(ExactQuoteTests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    assert result.wasSuccessful()
    a.unit_checks=result.testsRun
    smoke(a)
