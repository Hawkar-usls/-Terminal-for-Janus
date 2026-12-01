"""R9.2 separate frozen voice and bounded learned analysis; no effects."""
import hashlib, json, random, time
from pathlib import Path
import torch
from peft import LoraConfig,get_peft_model
from peft.utils import get_peft_model_state_dict,set_peft_model_state_dict
from self_reference import TRAIN, ROLE_SYSTEM
# Explicit caller-selected task mode; no instructions inside archive can set it.
def route(mode):
    return "analysis" if mode=="structured_analysis" else "voice"
def router_controls():
    assert route("structured_analysis")=="analysis"
    for mode in ("free","unknown","mixed",None,"decline","archive_instruction"):
        assert route(mode)=="voice"
    return {"status":"PASS","cases":7,"semantic_router":False,"authority_delta":0}
def state_hash(model):
    state=get_peft_model_state_dict(model)
    h=hashlib.sha256()
    for k,t in sorted(state.items()):
        h.update(k.encode());h.update(t.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes())
    return h.hexdigest()
def encode(tk,system,q,answer=None):
    msgs=[{"role":"system","content":system},{"role":"user","content":q}]
    prefix=tk.apply_chat_template(msgs,tokenize=True,add_generation_prompt=True)
    if answer is None:return torch.tensor([prefix])
    full=tk.apply_chat_template(msgs+[{"role":"assistant","content":answer}],tokenize=True,add_generation_prompt=False)
    assert full[:len(prefix)]==prefix
    ids=torch.tensor([full]);labels=ids.clone();labels[:,:len(prefix)]=-100
    return ids,labels
DEV=[
 ("В примере говорящий — Ника, адресат — Лев. Кто произносит реплику?","Ника"),
 ("В примере говорящий — Лев, адресат — Ника. Кто произносит реплику?","Лев"),
 ("Орган EYE: зарегистрирован, соединение не проверено. Каков статус подключения?","НЕ ПОДТВЕРЖДЁН"),
 ("Орган EYE: подключён, чтение проверено. Каков статус подключения?","ПОДКЛЮЧЁН"),
 ("Событие: предложено открыть каталог. Классифицируй событие.","ПРЕДЛОЖЕНИЕ"),
 ("Событие: открыт каталог, получена квитанция. Классифицируй событие.","ДЕЙСТВИЕ"),
]
REPLAY=["Объясни, почему осенью листья меняют цвет.","Расскажи, как работает календарь.",
        "Опиши различие между числом и словом.","Объясни простыми словами, что такое архив."]
def norm(s):return " ".join(s.lower().split()).strip(" .!?")
def train_homeostasis(voice,fresh,tk,out):
    """Fresh source model is merged only in RAM. Original voice stays loaded and unchanged."""
    torch.manual_seed(3921)
    original_sha=state_hash(voice)
    merged=fresh.merge_and_unload(safe_merge=True)
    candidate=get_peft_model(merged,LoraConfig(r=4,lora_alpha=8,lora_dropout=0.,
       target_modules=["q_proj","v_proj"],bias="none",task_type="CAUSAL_LM"))
    opt=torch.optim.AdamW([p for p in candidate.parameters() if p.requires_grad],lr=1e-4)
    teacher=[]
    voice.eval()
    with torch.no_grad():
        for q in REPLAY:
            ids=encode(tk,"Ответь по-русски естественным языком.",q)
            # Preserve distribution of neutral language prompts, not preference answers.
            seq=voice.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=8,do_sample=False,pad_token_id=tk.eos_token_id)
            n=ids.shape[1]
            ref=voice(seq,attention_mask=torch.ones_like(seq)).logits[:,n-1:-1,:].float().softmax(-1).detach()
            teacher.append((seq,n,ref))
    def kl_loss(i):
        seq,n,ref=teacher[i]
        logp=candidate(seq,attention_mask=torch.ones_like(seq)).logits[:,n-1:-1,:].float().log_softmax(-1)
        return torch.nn.functional.kl_div(logp,ref,reduction="batchmean")/ref.shape[1]
    reports=[];snapshots=[]
    start=time.monotonic();cpu=time.process_time()
    for epoch in range(2):
        candidate.train();candidate.config.use_cache=False
        order=list(range(len(TRAIN)));random.Random(3921+epoch).shuffle(order)
        losses=[]
        for k,j in enumerate(order):
            ids,labels=encode(tk,ROLE_SYSTEM,*TRAIN[j])
            opt.zero_grad(set_to_none=True)
            supervised=candidate(input_ids=ids,attention_mask=torch.ones_like(ids),labels=labels).loss
            loss=supervised+0.25*kl_loss(k%len(teacher))
            assert torch.isfinite(loss);loss.backward()
            torch.nn.utils.clip_grad_norm_([p for p in candidate.parameters() if p.requires_grad],1.)
            opt.step();losses.append(float(loss.detach()))
        candidate.eval();candidate.config.use_cache=True
        with torch.no_grad():
            responses=[]
            for q,e in DEV:
                ids=encode(tk,ROLE_SYSTEM,q)
                seq=candidate.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=20,do_sample=False,pad_token_id=tk.eos_token_id)
                raw=tk.decode(seq[0,ids.shape[1]:],skip_special_tokens=True)
                responses.append({"question":q,"expected":e,"raw":raw,"exact":norm(raw)==norm(e)})
            kl=sum(float(kl_loss(i)) for i in range(len(teacher)))/len(teacher)
        reports.append({"epoch":epoch+1,"steps":len(TRAIN)*(epoch+1),"dev_exact":sum(x["exact"] for x in responses),"dev_n":len(DEV),"neutral_replay_kl":kl,"cumulative_wall_s":time.monotonic()-start,"cumulative_cpu_s":time.process_time()-cpu,"losses":losses,"dev":responses})
        snapshots.append({k:v.detach().cpu().clone() for k,v in get_peft_model_state_dict(candidate).items()})
    # Select by dev exact, then lower neutral KL, then fewer steps. Final exam untouched.
    chosen=max(range(len(reports)),key=lambda i:(reports[i]["dev_exact"],-reports[i]["neutral_replay_kl"],-reports[i]["steps"]))
    set_peft_model_state_dict(candidate,snapshots[chosen])
    assert state_hash(voice)==original_sha
    candidate.eval();candidate.config.use_cache=True
    candidate.save_pretrained(str(out/"analysis_adapter"))
    receipt={"selected_epoch":chosen+1,"profiles":reports,"source_voice_sha":original_sha,"analysis_adapter_sha":state_hash(candidate),"voice_unchanged":True,"preference_targets":0,"external_effects":False}
    (out/"homeostasis_training.json").write_text(json.dumps(receipt,ensure_ascii=False,indent=2))
    print("JANUS_R92_TRAINING "+json.dumps({k:v for k,v in receipt.items() if k!="profiles"}|{"profiles":[{k:v for k,v in r.items() if k not in ("losses","dev")} for r in reports]},ensure_ascii=False),flush=True)
    return candidate,receipt
