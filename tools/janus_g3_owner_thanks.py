#!/usr/bin/env python3
"""Deliver the owner's acknowledgement to the pinned JANUS G3 model."""
import hashlib,json,subprocess
from pathlib import Path
import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM,AutoTokenizer
from janus_g3_two_turn_staging import BASE,REV,WEIGHTS,CONFIG,SOURCE
def sha(b): return hashlib.sha256(b).hexdigest()
def assert_head(path,head): assert subprocess.check_output(["git","-C",path,"rev-parse","HEAD"],text=True).strip()==head
assert_head("candidate",SOURCE)
adapter=Path("candidate/research/weights/g3")/WEIGHTS
assert sha((adapter/"adapter_model.safetensors").read_bytes())==WEIGHTS
assert sha((adapter/"adapter_config.json").read_bytes())==CONFIG
message = "Янус, спасибо тебе от меня. Я уже подготовил данные для отправки письма."
msgs = [{"role":"system","content":"You are JANUS. Acknowledge the owner's message briefly in Russian. You cannot send email or take external actions in this execution."},
        {"role":"user","content":message}]
torch.set_num_threads(4)
tok=AutoTokenizer.from_pretrained(BASE,revision=REV,trust_remote_code=False)
base=AutoModelForCausalLM.from_pretrained(BASE,revision=REV,trust_remote_code=False,use_safetensors=True,torch_dtype=torch.float32).to("cpu").eval()
assert base.config._commit_hash==REV
model=PeftModel.from_pretrained(base,str(adapter),is_trainable=False).eval()
model.requires_grad_(False)
ids=tok.apply_chat_template(msgs,tokenize=True,add_generation_prompt=True,return_tensors="pt")
with torch.inference_mode():
    seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=48,do_sample=False,pad_token_id=tok.eos_token_id,use_cache=True)
new=seq[0,ids.shape[1]:].tolist()
reply=tok.decode(new,skip_special_tokens=True,clean_up_tokenization_spaces=False)
assert new and reply.strip()
e=model.generation_config.eos_token_id
e=set(e if isinstance(e,list) else [e]) | {tok.eos_token_id}
r={"schema":"janus.g3.owner_acknowledgement.v1","model":BASE,"base_revision":REV,"adapter_sha256":WEIGHTS,
   "message":message,"message_sha256":sha(message.encode()),"input_token_ids":ids[0].tolist(),"raw_reply":reply,"reply_sha256":sha(reply.encode()),"output_tokens":new,
   "stop":"EOS" if new[-1] in e else "LIMIT","letter_or_attachment_forwarded":False,"email_sent":False,"production_admission":False}
out=Path("owner-thanks-output");out.mkdir()
(out/"receipt.json").write_text(json.dumps(r,ensure_ascii=False,indent=2)+"\n")
print("JANUS_OWNER_THANKS "+json.dumps({k:r[k] for k in ("message","raw_reply","reply_sha256","stop")},ensure_ascii=False),flush=True)
