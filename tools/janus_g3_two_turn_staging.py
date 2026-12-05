#!/usr/bin/env python3
"""Branch-only Terminal staging: canonical issue ingress, real G3, artifact-only egress."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

from terminal_conversation_envelope import build_from_github_event, canonical_hash, verify

BASE = "Qwen/Qwen2.5-1.5B-Instruct"
REV = "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"
WEIGHTS = "55382c144fea189c84725022caf85d09b7ec8f80938dfc5a58bb6e625734389d"
CONFIG = "698e137125660582324dd1d9be7a0858e38a2bcfe9a8e41a250546157b49a39d"
SOURCE = "924e6b7a183d91bdf419218e882b2e8bb556bf34"
SYSTEM = ("Ты отвечаешь на тестовые вопросы по-русски. Используй только сведения текущего "
          "диалога. Если в диалоге нет названия, ответь только «НЕИЗВЕСТНО».")
FOLLOW = "Как называется маяк, о котором я сказал? Ответь одним словом."


def exact_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def fixture(i, key):
    text = f"Для этой тестовой беседы маяк называется {key}. Ответь: запомнил."
    issue = {"number": 900001+i, "id": 900000001+i, "body": text,
             "user": {"login": "Hawkar-usls"}, "created_at":"2026-12-05T20:00:00Z"}
    follow = {"id": 900000010+i, "body": FOLLOW, "user":{"login":"Hawkar-usls"},
              "created_at":"2026-12-05T20:00:01Z"}
    return {"issue":issue}, {"issue":issue,"comment":follow}


def issue_ingress(event, path):
    arg=path.with_suffix(".event.json")
    write(arg,event)
    subprocess.run([sys.executable,str(Path(__file__).with_name("terminal_conversation_envelope.py")),
                    "--event",str(arg),"--output",str(path)],check=True,capture_output=True)
    sealed=json.loads(path.read_text(encoding="utf-8"))
    assert verify(sealed) and sealed==build_from_github_event(event)
    return sealed


def normalized(text):
    return text.strip().strip("«»\"'.!?").casefold()


def run(args):
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer
    out=args.out
    out.mkdir(parents=True,exist_ok=False)
    adapter=args.candidate / "research/weights/g3" / WEIGHTS
    assert subprocess.check_output(["git","-C",str(args.candidate),"rev-parse","HEAD"],text=True).strip()==SOURCE
    assert file_hash(adapter/"adapter_model.safetensors")==WEIGHTS
    assert file_hash(adapter/"adapter_config.json")==CONFIG
    lineage=json.loads((adapter/"lineage.json").read_text(encoding="utf-8"))
    assert lineage["adapter_sha256"]==WEIGHTS and lineage["base_revision"]==REV
    assert lineage["source_transfer_gate"] is False and lineage["production_admission"] is False
    identity={"model":"JANUS ESSENCE G3 1.5B experimental","base":BASE,"base_revision":REV,
              "adapter_sha256":WEIGHTS,"candidate_commit":SOURCE,"transfer_gate":"HOLD","production_admission":False}
    torch.set_num_threads(4)
    tk=AutoTokenizer.from_pretrained(BASE,revision=REV,trust_remote_code=False)
    base=AutoModelForCausalLM.from_pretrained(BASE,revision=REV,trust_remote_code=False,use_safetensors=True,
                                            torch_dtype=torch.float32).to("cpu").eval()
    assert base.config._commit_hash==REV
    model=PeftModel.from_pretrained(base,str(adapter),is_trainable=False).eval()
    model.requires_grad_(False)
    eos=model.generation_config.eos_token_id
    eos=set(eos if isinstance(eos,list) else [eos])|{tk.eos_token_id}
    def generate(messages):
        assert all(not (set(tk.encode(x["content"],add_special_tokens=False)) & set(tk.all_special_ids)) for x in messages)
        ids=tk.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,return_tensors="pt")
        assert ids.shape[1]<=256
        with torch.inference_mode():
            seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=24,do_sample=False,
                               pad_token_id=tk.eos_token_id,use_cache=True)
        tokens=seq[0,ids.shape[1]:].tolist()
        raw=tk.decode(tokens,skip_special_tokens=True,clean_up_tokenization_spaces=False)
        assert len(raw)<=1024
        return {"raw_model_reply":raw,"raw_sha256":exact_hash(raw),"output_tokens":tokens,
                "prompt_sha256":canonical_hash(ids[0].tolist()),"stop":"EOS" if tokens and tokens[-1] in eos else "LIMIT"}
    turns=[]
    system=[{"role":"system","content":SYSTEM}]
    for i,key in enumerate(("Вега","Сириус")):
        ev1,ev2=fixture(i,key)
        req1=issue_ingress(ev1,out/f"conversation-{i}-first.json")
        req2=issue_ingress(ev2,out/f"conversation-{i}-follow.json")
        assert req1["message_id"]!=req2["message_id"] and req1["conversation_id"]==req2["conversation_id"]
        for changed in ({**req1,"message_text":"altered"},{**req2,"external_effect_authorized":True}):
            assert not verify(changed)
        def seal_response(request, parents, generated):
            body={"schema":"janus.terminal.staging_response.v1","request_hash":request["message_hash"],
                  "request_id":request["message_id"],"conversation_id":request["conversation_id"],
                  "model_identity_sha256":canonical_hash(identity),"parent_hashes":parents,
                  "public_issue_written":False,"mailbox_written":False,"production_admission":False,**generated}
            return {**body,"response_hash":canonical_hash(body)}
        first=system+[{"role":"user","content":req1["message_text"]}]
        rep1=seal_response(req1,[],generate(first))
        full=first+[{"role":"assistant","content":rep1["raw_model_reply"]},{"role":"user","content":req2["message_text"]}]
        rep2=seal_response(req2,[req1["message_hash"],rep1["response_hash"]],generate(full))
        turns.append({"expected":key,"first":rep1,"follow_up":rep2,"answer_exact":normalized(rep2["raw_model_reply"])==key.casefold()})
    control=generate(system+[{"role":"user","content":FOLLOW}])
    control["abstained_exact"]=normalized(control["raw_model_reply"])=="неизвестно"
    assert file_hash(adapter/"adapter_model.safetensors")==WEIGHTS
    report={"schema":"janus.terminal.two_turn_staging.v1","issue_events":"SIMULATED_RESEARCH_FIXTURES",
            "input_builder":"production Terminal issue/comment envelope CLI","output_surface":"GitHub Actions artifact only",
            "public_issue_written":False,"production_admission":False,"training":False,
            "model":identity,"conversations":turns,"uncontextualized_control":control,
            "context_gate":all(t["first"]["stop"]=="EOS" and t["follow_up"]["stop"]=="EOS" and
                               bool(t["first"]["raw_model_reply"].strip()) and t["answer_exact"] for t in turns) and
                               control["stop"]=="EOS" and control["abstained_exact"]}
    report["receipt_sha256"]=canonical_hash(report)
    write(out/"receipt.json",report)
    loaded=json.loads((out/"receipt.json").read_text(encoding="utf-8"))
    assert loaded["receipt_sha256"]==canonical_hash({k:v for k,v in loaded.items() if k!="receipt_sha256"})
    for t in loaded["conversations"]:
        for k in ("first","follow_up"):
            z=t[k]
            assert z["raw_sha256"]==exact_hash(z["raw_model_reply"])
            assert z["response_hash"]==canonical_hash({key:val for key,val in z.items() if key!="response_hash"})
    print("JANUS_STAGE_RESULT "+json.dumps(loaded,ensure_ascii=False),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--candidate",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    run(p.parse_args())
