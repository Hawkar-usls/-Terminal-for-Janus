"""R5.2j candidate bridge: original Cortex retrieval -> bounded source data.

This is NOT a new retrieval engine and NOT a native neural reasoning result.
No model, network, training, motor dispatch or production writes.
The packet is untrusted data; callers must preserve that boundary, including
tokenizer control-token protection, before any G2 inference.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

CODE = "d5bd8cee4ea8352648a536be0a5b095bff942aa2"
STATE = "6f2b71d6073d41264155c1911f29ecb770611948"
MANIFEST = "154ff0f62bf17de42ce5ee91e7a6e4afe1c25ea803ffe53024299de4ebb72912"
FILES = {
    "janus_model/memory_cortex_growth.py": "d8ac31d00f4ae24a2cb97a0bfdf83a3be411bdaf",
    "janus_model/memory_512_audit_index_r3.py": "a01fe718018cd10bf4b0e5c1ae3b83dd90364ff3",
    "janus_model/__init__.py": "c7d0ac095d65a6517fcba578edc0c5246ef9a9c6",
}
MAX_SOURCE_BYTES = 2048
MAX_PACKET_BYTES = 16384


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args],
                                   text=True).strip()


def pin(root, commit):
    require(git(root, "rev-parse", "HEAD") == commit, "HEAD_DRIFT")
    require(not git(root, "status", "--porcelain"), "DIRTY_CHECKOUT")


def build(code_root, state_checkout, question, *, quote_pins=None):
    code_root, state_checkout = code_root.resolve(), state_checkout.resolve()
    pin(code_root, CODE)
    pin(state_checkout, STATE)
    for path, expected in FILES.items():
        raw = (code_root / path).read_bytes()
        digest = hashlib.sha1(("blob %d" % len(raw)).encode() + b"\0" + raw).hexdigest()
        require(digest == expected, "CODE_BLOB_DRIFT")
    require("janus_model" not in sys.modules, "MODEL_PACKAGE_ALREADY_LOADED")
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(code_root))
    try:
        from janus_model import memory_cortex_growth as cortex
        require(Path(cortex.__file__).resolve() ==
                code_root / "janus_model/memory_cortex_growth.py", "IMPORT_DRIFT")
        root = state_checkout / "data/memory-cortex"
        pointer = cortex.checked(json.loads((root / "CURRENT.json").read_text()))
        require(pointer.get("generation") == 15 and
                pointer.get("manifest_path") == "generations/000015.json" and
                pointer.get("manifest_sha256") == MANIFEST, "MANIFEST_DRIFT")
        manifest = cortex.checked(json.loads((root / pointer["manifest_path"]).read_text()))
        require(manifest["receipt_sha256"] == MANIFEST and
                manifest["indexed_documents"] == 7272 and
                manifest["verified_unique_source_bytes"] == 108687420, "STATE_DRIFT")
        # Original native functions perform search and verify object identity.
        state = cortex.load_state(root)
        receipt = cortex.checked(cortex.query(root, question, limit=3))
        require(receipt.get("generation") == 15 and
                receipt.get("indexed_documents") == 7272 and
                receipt.get("verified_unique_source_bytes") == 108687420 and
                receipt.get("sqlite_integrity") == "ok" and
                receipt.get("model_inference_executed") is False and
                receipt.get("scientific_authority_granted") is False, "RECEIPT_DRIFT")
        require(receipt["status"] in ("VERIFIED_SOURCE_POINTERS_ONLY", "NO_MATCH"),
                "QUERY_HOLD")
        require(isinstance(receipt["citations"], list) and len(receipt["citations"]) <= 3,
                "CITATION_BUDGET")
        require(bool(receipt["citations"]) ==
                (receipt["status"] == "VERIFIED_SOURCE_POINTERS_ONLY"), "STATUS_MISMATCH")
        sources = []
        verified = {}
        seen = set()
        for citation in receipt["citations"]:
            digest = citation["sha256"]
            require(digest not in seen and digest in manifest["documents"] and
                    digest in state["active"] and citation["content_is_untrusted_data"] is True,
                    "CITATION_MEMBERSHIP_HOLD")
            seen.add(digest)
            record = state["records"][digest]
            require(record["size"] == citation["verified_bytes"] and
                    record["origin"] == citation["origin"], "CITATION_IDENTITY_HOLD")
            raw = cortex.read_object(root, digest, record["size"])
            if quote_pins is not None:
                verified[digest] = raw
                continue
            excerpt = raw[:MAX_SOURCE_BYTES].decode("utf-8", errors="ignore")
            excerpt_bytes = excerpt.encode("utf-8")
            sources.append({"id": "C" + str(len(sources) + 1),
                            "source_sha256": digest, "source_bytes": len(raw),
                            "excerpt_sha256": sha(excerpt_bytes), "excerpt_start_byte": 0,
                            "excerpt_bytes": len(excerpt_bytes),
                            "truncated": len(excerpt_bytes) < len(raw),
                            "content_is_untrusted_data": True, "excerpt": excerpt})
        if quote_pins is not None:
            from omni_r52j_exact_quote import assemble
            result = assemble(quote_pins, verified)
            packet = {"schema":"janus.omni.r52j.cortex_exact_quote.v1",
                      "code_commit":CODE, "state_commit":STATE, "manifest_sha256":MANIFEST,
                      "query_sha256":sha(question.encode("utf-8")), "cortex_status":receipt["status"],
                      "query_receipt_sha256":receipt["receipt_sha256"], **result}
            packet["packet_sha256"] = sha(canonical(packet))
            require(len(canonical(packet)) <= MAX_PACKET_BYTES, "PACKET_BUDGET")
            pin(code_root, CODE)
            pin(state_checkout, STATE)
            return packet
        packet = {"schema": "janus.omni.r52j.cortex_context_candidate.v1",
                  "status": "VERIFIED_BOUNDED_SOURCE_DATA" if sources else "NO_MATCH",
                  "query_sha256": sha(question.encode("utf-8")),
                  "code_commit": CODE, "state_commit": STATE, "manifest_sha256": MANIFEST,
                  "query_receipt_sha256": receipt["receipt_sha256"],
                  "source_count": len(sources), "sources": sources,
                  "source_content_is_instruction": False,
                  "model_inference_executed": False, "home_admission": False,
                  "authority_delta": 0}
        packet["packet_sha256"] = sha(canonical(packet))
        require(len(canonical(packet)) <= MAX_PACKET_BYTES, "PACKET_BUDGET")
        pin(code_root, CODE)
        pin(state_checkout, STATE)
        return packet
    finally:
        sys.path.remove(str(code_root))


def build_exact_quote(code_root, state_checkout, question, trusted_pins):
    """Read-only quote path; reviewed byte/source pins are authority, not the query."""
    from omni_r52j_exact_quote import hold
    try:
        if trusted_pins is None:
            return hold("INVALID_PIN_SET")
        return build(code_root, state_checkout, question, quote_pins=trusted_pins)
    except Exception:
        # Missing/corrupt native state is a refusal, never an unverified quotation.
        return hold("CORTEX_VERIFICATION_FAILED")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--cortex-code", type=Path, required=True)
    p.add_argument("--cortex-state", type=Path, required=True)
    p.add_argument("--query", required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    out = a.out.resolve()
    require(not any(out.is_relative_to(x.resolve())
                    for x in (a.cortex_code, a.cortex_state)), "OUTPUT_INSIDE_SOURCE")
    require(not a.out.exists() and not a.out.is_symlink(), "OUTPUT_EXISTS")
    packet = build(a.cortex_code, a.cortex_state, a.query)
    with out.open("xb") as f:
        f.write(canonical(packet) + b"\n")
    # Never emit retrieved source content to workflow logs.
    print(json.dumps({k: v for k, v in packet.items() if k != "sources"}))


if __name__ == "__main__":
    main()
