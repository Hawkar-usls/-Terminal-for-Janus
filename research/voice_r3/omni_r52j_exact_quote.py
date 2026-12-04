"""Exact quote assembly. Source bytes are untrusted text, never commands."""
import hashlib
import json
import re

MAX_SOURCE_BYTES=1024*1024
MAX_QUOTE_BYTES=2048
MAX_ATTESTATIONS=3
_FIELDS={"source_sha256","start_byte","end_byte","span_sha256"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def seal(data):
    return sha(json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode())


def hold(reason):
    return {"status":"HOLD","reason":reason,"quote":None,"explanation":None,
            "source_content_is_instruction":False,"model_inference_executed":False,
            "home_admission":False,"authority_delta":0}


def assemble(trusted_pins, verified_sources):
    # Callers must load pins from trusted, reviewed policy, not from a query, source, or model.
    if type(trusted_pins) is not list or not 1<=len(trusted_pins)<=MAX_ATTESTATIONS:
        return hold("INVALID_PIN_SET")
    seen=set()
    proof=[]
    payloads=[]
    for p in trusted_pins:
        if type(p) is not dict or set(p)!=_FIELDS:
            return hold("INVALID_PIN")
        digest,start,end,expected=(p[k] for k in ("source_sha256","start_byte","end_byte","span_sha256"))
        if any(type(x) is not str or not re.fullmatch("[0-9a-f]{64}",x) for x in (digest,expected)):
            return hold("INVALID_DIGEST")
        if digest in seen:
            return hold("DUPLICATE_SOURCE")
        if type(start) is not int or type(end) is not int or not 0<=start<end or end-start>MAX_QUOTE_BYTES:
            return hold("INVALID_SPAN")
        seen.add(digest)
        if digest not in verified_sources:
            return hold("SOURCE_NOT_RETRIEVED")
        raw=verified_sources[digest]
        if type(raw) is not bytes or len(raw)>MAX_SOURCE_BYTES or sha(raw)!=digest:
            return hold("SOURCE_IDENTITY_MISMATCH")
        if end>len(raw):
            return hold("SPAN_INCOMPLETE")
        span=raw[start:end]
        if sha(span)!=expected:
            return hold("SPAN_IDENTITY_MISMATCH")
        try:
            decoded=span.decode("utf-8",errors="strict")
        except UnicodeDecodeError:
            return hold("SPAN_UTF8_BOUNDARY")
        if not decoded.strip() or any(ord(ch)<32 and ch not in "\t\r\n" for ch in decoded):
            return hold("SPAN_INVALID_TEXT")
        payloads.append(span)
        proof.append({**p,"byte_count":len(span)})
    if any(span!=payloads[0] for span in payloads[1:]):
        return hold("CONFLICTING_PINNED_SPANS")
    return {"status":"VERIFIED_EXACT_QUOTE","reason":None,
            "quote":{"text":payloads[0].decode("utf-8"),"sha256":sha(payloads[0]),
                      "byte_count":len(payloads[0]),"format":"PLAINTEXT_UNTRUSTED_DATA",
                      "attestations":proof},
            "explanation":None,"source_content_is_instruction":False,
            "model_inference_executed":False,"home_admission":False,"authority_delta":0}


def compose(result, generator):
    """Call only a trusted inference-only generator; keep the verified payload immutable."""
    if result.get("status")!="VERIFIED_EXACT_QUOTE":
        return {"status":"HOLD","quote":None,"explanation":None,"home_admission":False}
    quote = result["quote"]
    text = quote["text"]
    if sha(text.encode()) != quote["sha256"]:
        return {"status":"HOLD","quote":None,"explanation":None,"home_admission":False}
    # Give the callback a string, not the quote/proof container.
    try:
        explanation = generator(text)
    except Exception:
        explanation = None
    if type(explanation) is not str or not explanation.strip() or len(explanation.encode("utf-8",errors="replace"))>2048:
        explanation = None
    return {"status":"QUOTE_WITH_UNVERIFIED_EXPLANATION" if explanation else "VERIFIED_QUOTE_ONLY",
            "quote":json.loads(json.dumps(quote,ensure_ascii=False)),
            "explanation":None if not explanation else {"text":explanation,"format":"PLAINTEXT_UNTRUSTED_DATA",
                          "quote_sha256":quote["sha256"],"verified":False},
            "home_admission":False,"authority_delta":0}
