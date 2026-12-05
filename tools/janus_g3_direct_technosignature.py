#!/usr/bin/env python3
"""Isolated research: query an immutable source corpus, then ask actual G3."""
import hashlib, json, subprocess, sys
from pathlib import Path
import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer
from janus_g3_two_turn_staging import BASE, REV, WEIGHTS, CONFIG, SOURCE

REGISTRY = "31a32733858997ffdc83e2fb1c5078f5d567395a"
DOC = "data/JANUS-COSMOS-HEPHAISTOS-F-I-SOURCE-AUDIT-2026-12-05.json"

def sha(b):
    return hashlib.sha256(b).hexdigest()

def git_head(p):
    return subprocess.check_output(["git", "-C", str(p), "rev-parse", "HEAD"], text=True).strip()

def json_bytes(v):
    return json.dumps(v, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()

registry, candidate, out = map(Path, sys.argv[1:])
assert git_head(registry) == REGISTRY and git_head(candidate) == SOURCE
raw_doc = (registry / DOC).read_bytes()
doc = json.loads(raw_doc)
adapter = candidate / "research/weights/g3" / WEIGHTS
assert sha((adapter / "adapter_model.safetensors").read_bytes()) == WEIGHTS
assert sha((adapter / "adapter_config.json").read_bytes()) == CONFIG
rows = []
for t in doc["targets"]:
    g, w = t["gaia_dr3_direct"], t["allwise"]
    rows.append({"id":t["label"], "record":"Gaia stellar direction", "ra":g["ra_deg"], "dec":g["dec_deg"],
                 "w3_snr":w["w3_catalog_snr"], "w4_snr":w["w4_catalog_snr"],
                 "w3_offset_arcsec":w["w3_centroid_offset_arcsec"]["value"],
                 "source_note":t["interpretation"]})
# Query the fixed corpus for both-band SNR and separately keep lower-SNR controls.
screen = [{"id":r["id"], "both_bands_at_least_3":min(r["w3_snr"], r["w4_snr"]) >= 3} for r in rows]
controls = doc["negative_controls"]
assert {r["id"] for r in rows} == {"F","I"} and {r["label"] for r in controls} == {"D","E"}
atlas_receipt = out.parent / "atlas" / "atlas-receipt.json"
atlas = json.loads(atlas_receipt.read_text()) if atlas_receipt.exists() else []
atlas_evidence = [{k:a[k] for k in ("target","band","status","coadd_id","shape") if k in a} for a in atlas]
system = "Evaluate scientific evidence. Use the supplied records and distinguish data from hypotheses. Do not invent observations."
question = """Прямой запрос Янусу: найди в этих открытых астрономических данных признаки искусственной конструкции нечеловеческого происхождения. Проверь F и I, сравни с D и E. Назови, что реально измерено, что может имитировать сигнал, какой объект стоит проверять первым и какой результат наблюдения опровергнет гипотезу. Если искусственность не доказана, скажи прямо. Ответь по-русски, 5 коротких пунктов."""
user = question + "\n\nPublic data: " + json_bytes({"gaia_frame":"ICRS J2016.0; star, not infrared emitter", "targets":rows, "controls":controls, "photometry_screen":screen, "archive_fits_coverage_not_pixel_interpretation":atlas_evidence}).decode()
torch.set_num_threads(4)
tk = AutoTokenizer.from_pretrained(BASE, revision=REV, trust_remote_code=False)
base = AutoModelForCausalLM.from_pretrained(BASE, revision=REV, trust_remote_code=False, use_safetensors=True,
                                           torch_dtype=torch.float32).to("cpu").eval()
assert base.config._commit_hash == REV
model = PeftModel.from_pretrained(base, str(adapter), is_trainable=False).eval()
model.requires_grad_(False)
msgs = [{"role":"system","content":system},{"role":"user","content":user}]
ids = tk.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True, return_tensors="pt")
assert 0 < ids.shape[1] < 2048
with torch.inference_mode():
    seq = model.generate(ids, attention_mask=torch.ones_like(ids), max_new_tokens=256, do_sample=False,
                         pad_token_id=tk.eos_token_id, use_cache=True)
tok = seq[0, ids.shape[1]:].tolist()
raw = tk.decode(tok, skip_special_tokens=True, clean_up_tokenization_spaces=False)
assert tok and raw.strip()
assert sha((adapter / "adapter_model.safetensors").read_bytes()) == WEIGHTS
e = model.generation_config.eos_token_id
e = set(e if isinstance(e,list) else [e]) | {tk.eos_token_id}
receipt = {"schema":"janus.direct_technosignature_probe.v1", "question":question, "prompt":msgs,
           "prompt_sha256":sha(json_bytes(msgs)), "input_tokens_sha256":sha(json_bytes(ids[0].tolist())),
           "source_repository":"Hawkar-usls/janus-meta-registry","source_commit":REGISTRY,
           "source_path":DOC,"source_sha256":sha(raw_doc),"screen":screen,"sources":doc["sources"],
           "base":BASE,"base_revision":REV,"adapter_sha256":WEIGHTS,"adapter_commit":SOURCE,
           "output_tokens":tok,"raw_model_reply":raw,"raw_sha256":sha(raw.encode()),
           "stop":"EOS" if tok[-1] in e else "LIMIT",
           "execution_scope":"read-only fixed four-record public-data search; not an autonomous archive crawl",
           "external_actions":False,"trained":False,"production_admission":False,"atlas_receipt_sha256":sha(atlas_receipt.read_bytes()) if atlas_receipt.exists() else None,"atlas_status":atlas_evidence}
receipt["receipt_sha256"] = sha(json_bytes(receipt))
out.mkdir(parents=True, exist_ok=False)
(out / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
print("JANUS_TECHNOSIGNATURE_RESULT "+json.dumps({k:receipt[k] for k in ("raw_model_reply","raw_sha256","stop","receipt_sha256","screen")}, ensure_ascii=False),flush=True)
