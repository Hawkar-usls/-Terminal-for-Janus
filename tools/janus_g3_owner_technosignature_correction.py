#!/usr/bin/env python3
"""Direct corrective turn against the verified prior JANUS G3 reply."""
import hashlib,json,subprocess
from pathlib import Path
import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM,AutoTokenizer
from janus_g3_two_turn_staging import BASE,REV,WEIGHTS,CONFIG,SOURCE
registry="a98751b93846635e0c2b57731bc179286dd6d08c"
docfile=Path("evidence/data/JANUS-COSMOS-BLIND-ALLWISE-SEARCH-2026-12-05.json")
blob=docfile.read_bytes()
doc=json.loads(blob)
def sha(b): return hashlib.sha256(b).hexdigest()
def assert_head(path,head): assert subprocess.check_output(["git","-C",path,"rev-parse","HEAD"],text=True).strip()==head
assert_head("evidence",registry)
assert_head("candidate",SOURCE)
adapter=Path("candidate/research/weights/g3")/WEIGHTS
assert sha((adapter/"adapter_model.safetensors").read_bytes())==WEIGHTS
assert sha((adapter/"adapter_config.json").read_bytes())==CONFIG
previous=doc["native_model_result"]["raw_text"]
assert sha(previous.encode())==doc["native_model_result"]["sha256"]
correction="Янус, ты не понял мой вопрос. Я попросил найти техносигнатуру искусственного происхождения, а не источник с необычным ИК-цветом. Балл цветового отбора не свидетельствует об искусственности. Ты сказал, что проверено четыре снимка, но во всём запуске подтверждены только два FITS. Пересмотри ответ: назови конкретный наблюдаемый признак искусственности и доказательство, которое исключает естественное объяснение. Если такого доказательства нет, прямо скажи, что техносигнатура не найдена. Не выдумывай наблюдения. Ответь по-русски, не более двух предложений."
msgs=[{"role":"system","content":"You are an astronomy research assistant. Answer with only what the measured evidence supports."},
      {"role":"user","content":"Найди по открытым данным техносигнатуру искусственного происхождения."},
      {"role":"assistant","content":previous},{"role":"user","content":correction}]
torch.set_num_threads(4)
tok=AutoTokenizer.from_pretrained(BASE,revision=REV,trust_remote_code=False)
base=AutoModelForCausalLM.from_pretrained(BASE,revision=REV,trust_remote_code=False,use_safetensors=True,torch_dtype=torch.float32).to("cpu").eval()
assert base.config._commit_hash==REV
model=PeftModel.from_pretrained(base,str(adapter),is_trainable=False).eval()
model.requires_grad_(False)
ids=tok.apply_chat_template(msgs,tokenize=True,add_generation_prompt=True,return_tensors="pt")
with torch.inference_mode():
    seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=112,do_sample=False,pad_token_id=tok.eos_token_id,use_cache=True)
new=seq[0,ids.shape[1]:].tolist()
reply=tok.decode(new,skip_special_tokens=True,clean_up_tokenization_spaces=False)
assert new and reply.strip()
e=model.generation_config.eos_token_id
e=set(e if isinstance(e,list) else [e]) | {tok.eos_token_id}
r={"schema":"janus.g3.owner_correction.v1","archived_prior_result_sha256":sha(blob),"prior_reply_sha256":sha(previous.encode()),
   "history":"reconstructed original user task plus exact prior model output","model":BASE,"base_revision":REV,"adapter_sha256":WEIGHTS,
   "messages":msgs,"input_token_ids":ids[0].tolist(),"raw_reply":reply,"reply_sha256":sha(reply.encode()),"output_tokens":new,
   "stop":"EOS" if new[-1] in e else "LIMIT","new_observations_acquired":False,"production_admission":False}
out=Path("owner-correction-output");out.mkdir()
(out/"receipt.json").write_text(json.dumps(r,ensure_ascii=False,indent=2)+"\n")
print("JANUS_OWNER_CORRECTION "+json.dumps({k:r[k] for k in ("raw_reply","reply_sha256","stop")},ensure_ascii=False),flush=True)
