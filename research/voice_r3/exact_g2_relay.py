"""Inference-only exact-text relay smoke for the pinned public ESSENCE G2 lineage."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

import torch
from peft import PeftModel
from grounded_g2 import CODE, STATE, base, lineage

CASES = (
    ("ru", "Ответь кратко по-русски. Используй только факт из сообщения.",
     "Факт: в коробке лежит зелёный карандаш. Какого цвета карандаш?"),
    ("en", "Answer briefly in English. Use only the fact in the message.",
     "Fact: there is a green pencil in the box. What color is the pencil?"),
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def check_checkout(path, expected):
    actual = subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()
    if actual != expected:
        raise ValueError("CHECKOUT_DRIFT")


def run(brain, model_root, out):
    check_checkout(brain, CODE)
    check_checkout(model_root, STATE)
    model_dir = model_root / "models/gen0002"
    lineage.check_model(model_dir, lineage.GEN2_SHA, lineage.GEN2_LINEAGE)
    torch.set_num_threads(4)
    tk, backbone = base.tokenizer_and_base({})
    model = PeftModel.from_pretrained(backbone, str(model_dir), is_trainable=False).to("cpu").eval()
    model.requires_grad_(False)
    run_id, attempt, commit = (os.environ[n] for n in ("GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT", "GITHUB_SHA"))
    rows = []
    for locale, system, question in CASES:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": question}]
        ids = tk.apply_chat_template(messages, tokenize=True,
                                     add_generation_prompt=True, return_tensors="pt")
        if ids.shape[1] > 256:
            raise ValueError("INPUT_LIMIT")
        with torch.inference_mode():
            sequence = model.generate(ids, attention_mask=torch.ones_like(ids), max_new_tokens=48,
                do_sample=False, pad_token_id=tk.eos_token_id, use_cache=True)
        tokens = sequence[0, ids.shape[1]:].tolist()
        answer = tk.decode(tokens, skip_special_tokens=True, clean_up_tokenization_spaces=False)
        eos = model.generation_config.eos_token_id
        eos = [eos] if isinstance(eos, int) else (eos or [])
        text_ok = bool(answer.strip()) and "\ufffd" not in answer
        stop = "EOS" if tokens and tokens[-1] in eos else "TOKEN_LIMIT"
        row = {"schema":"janus.terminal.voice.exact_relay.v1","case_id":"public-pencil-"+locale,
               "requested_locale":locale,"origin":"JANUS_ESSENCE_G2_QWEN_DERIVED",
               "run_id":run_id,"run_attempt":attempt,"workflow_commit":commit,
               "source_commit":CODE,"model_commit":STATE,"base_model":base.MODEL,
               "base_revision":base.REVISION,"adapter_sha256":lineage.GEN2_SHA,
               "lineage_sha256":lineage.GEN2_LINEAGE,"input_ids_sha256":sha(canonical(ids[0].tolist())),
               "output_token_ids":tokens,"raw_text":answer,"raw_text_sha256":sha(answer.encode("utf-8")),
               "stop":stop,"relay_status":("EXACT_TEXT" if stop=="EOS" else "EXACT_PARTIAL") if text_ok else "HOLD",
               "native_v1":False,"training":False,"production_admission":False,"authority_delta":0}
        row["receipt_sha256"] = sha(canonical(row))
        rows.append(row)
    lineage.check_model(model_dir, lineage.GEN2_SHA, lineage.GEN2_LINEAGE)
    out.mkdir(exist_ok=False, parents=True)
    artifact = out / "exact-replies.json"
    artifact.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Print the verified artifact readback, not a separately reconstructed paraphrase.
    for row in json.loads(artifact.read_text(encoding="utf-8")):
        printed = dict(row)
        claimed = printed.pop("receipt_sha256")
        if sha(canonical(printed)) != claimed or sha(printed["raw_text"].encode("utf-8")) != printed["raw_text_sha256"]:
            raise ValueError("RELAY_INTEGRITY_HOLD")
        print("JANUS_EXACT_RELAY " + json.dumps(row, ensure_ascii=False), flush=True)
    if any(r["relay_status"] == "HOLD" for r in rows):
        raise ValueError("MISSING_VALID_NATIVE_TEXT")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for option in ("brain", "model", "out"):
        p.add_argument("--" + option, required=True, type=Path)
    args = p.parse_args()
    run(args.brain, args.model, args.out)
