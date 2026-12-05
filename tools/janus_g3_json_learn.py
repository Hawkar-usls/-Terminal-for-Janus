#!/usr/bin/env python3
"""First bounded JSON plasticity training: exact prior G3, source-bound lessons,
held subtree evaluation, neutral rehearsal, no automatic production promotion."""
import argparse,hashlib,json,random,zipfile,time
from pathlib import Path
from collections import Counter
import torch
from peft import PeftModel
from transformers import AutoTokenizer,AutoModelForCausalLM
from janus_essence_g3 import BASE,REV,SYSTEM,digest,norm,write
from janus_g3_json_curriculum import strict,canon
PARENT="55382c144fea189c84725022caf85d09b7ec8f80938dfc5a58bb6e625734389d"
PARENT_ZIP="880686f57303e4d6589f8285dd522603718907e22f28113df67e0f24f9155f76"
CURRICULUM_ZIP="2fa6ddfde5d9046613bcfe48de05b8f565ee05b3a9cfd4b549d4333f73285d9f"
TRAIN_DIGEST="8945c959752d17d6481aeb5e0074e42653024f0b73a03d2d77e85c283fa9e224"
HELD_DIGEST="15d9275995afec46c285750495d47f0d2235f959074aa33437e851f7436b0503"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(z,suffix,limit):
    names=[n for n in z.namelist() if n==suffix or n.endswith("/"+suffix)]
    assert len(names)==1 and z.getinfo(names[0]).file_size<=limit
    return z.read(names[0])
def main():
    p=argparse.ArgumentParser()
    for n in ("parent-zip","curriculum-zip","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();out=a.out;out.mkdir(parents=True,exist_ok=False)
    assert sha(a.parent_zip)==PARENT_ZIP and sha(a.curriculum_zip)==CURRICULUM_ZIP
    parent=out/"parent";parent.mkdir()
    with zipfile.ZipFile(a.parent_zip) as z:
        for n in ("adapter_config.json","adapter_model.safetensors"):
            (parent/n).write_bytes(read(z,"adapter/"+n,8_000_000))
        old=strict(read(z,"dataset.json",1_000_000));prior=strict(read(z,"report.json",1_000_000))
        (out/"BASE_LICENSE").write_bytes(read(z,"BASE_LICENSE",100_000))
    assert sha(parent/"adapter_model.safetensors")==PARENT==prior["adapter_file_sha256"]
    assert digest({"training":old["training"],"evaluation":old["evaluation"]})==prior["dataset_sha256"]
    with zipfile.ZipFile(a.curriculum_zip) as z:
        tr=[strict(l) for l in read(z,"train.jsonl",4_000_000).splitlines()]
        held=[strict(l) for l in read(z,"held.jsonl",4_000_000).splitlines()]
    assert len(tr)==168 and len(held)==70 and digest(tr)==TRAIN_DIGEST and digest(held)==HELD_DIGEST
    assert not {x["group"] for x in tr}&{x["group"] for x in held}
    # Bounded first tranche, stratified over all four source documents and three task kinds.
    train=[]
    for file in sorted({x["source"]["path"] for x in tr}):
        for kind in ("typed_lookup","missing","archive_recall"):
            rows=sorted((x for x in tr if x["source"]["path"]==file and x["kind"]==kind),key=lambda x:x["id"])
            train+=rows[:4]
    assert len(train)>0 and len(train)<=48
    # Entire prepared held split is evaluated; no holdout labels in updates.
    previous=[dict(x,kind="retention:"+x["kind"],structured=False) for x in old["evaluation"] if "a" in x]
    ev=[dict(x,structured=True) for x in held]+previous
    assert not {x["q"] for x in train}&{x["q"] for x in ev}
    replay=[dict(x,kind="replay",structured=False) for x in old["training"]]
    # Authored neutral rehearsal and missing/conflict checks are disjoint from old eval.
    replay += [{"id":"neutral1","q":"Ответь числом: 6 плюс 4.","a":"10","kind":"replay"},
               {"id":"neutral2","q":"В записи Z = 2 нет поля Y. Можно ли извлечь Y из этой записи? Только да или нет.","a":"нет","kind":"replay"},
               {"id":"neutral3","q":"Есть два разных значения поля K: 8 и 9. Есть ли единственное согласованное значение? Только да или нет.","a":"нет","kind":"replay"}]
    assert not {x["q"] for x in replay}&{x["q"] for x in ev}
    write(out/"manifest.json",{"train":train,"replay":replay,"held":ev,"untrained_ids":[x["id"] for x in tr if x["id"] not in {y["id"] for y in train}]})
    torch.set_num_threads(4);torch.manual_seed(3404)
    tk=AutoTokenizer.from_pretrained(BASE,revision=REV,trust_remote_code=False)
    base=AutoModelForCausalLM.from_pretrained(BASE,revision=REV,trust_remote_code=False,use_safetensors=True,torch_dtype=torch.float32).to("cpu").eval()
    assert getattr(base.config,"_commit_hash",None)==REV
    model=PeftModel.from_pretrained(base,str(parent),adapter_name="parent",is_trainable=False)
    model.load_adapter(str(parent),adapter_name="json_r1",is_trainable=True)
    def h(adapter=None):
        hh=hashlib.sha256()
        for n,t in sorted(model.named_parameters()):
            if adapter is None:
                if "lora_" in n:continue
            elif "."+adapter+"." not in n:continue
            hh.update(n.encode());hh.update(memoryview(t.detach().cpu().contiguous().numpy()).cast("B"))
        return hh.hexdigest()
    frozen=h();parent_hash=h("parent");initial=h("json_r1")
    assert frozen==prior["base_weights_sha256"]
    def encode(x,answer=False):
        q=x["q"]
        assert not set(tk.encode(q,add_special_tokens=False))&set(tk.all_special_ids)
        msg=[{"role":"system","content":SYSTEM},{"role":"user","content":q}]
        prefix=tk.apply_chat_template(msg,tokenize=True,add_generation_prompt=True)
        if not answer:return torch.tensor([prefix])
        full=tk.apply_chat_template(msg+[{"role":"assistant","content":x["a"]}],tokenize=True,add_generation_prompt=False)
        assert full[:len(prefix)]==prefix
        if len(full)>1024:raise ValueError("INPUT_LIMIT")
        ids=torch.tensor([full]);labels=ids.clone();labels[:,:len(prefix)]=-100
        return ids,labels
    def gen(x,adapter,stage):
        model.set_adapter(adapter);model.eval();ids=encode(x)
        assert ids.shape[1]<=1024
        # Same cap in both arms, based only on expected length for evaluation.
        cap=min(256,max(48,len(tk.encode(x["a"],add_special_tokens=False))+24))
        with torch.inference_mode():
            seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=cap,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
        tokens=seq[0,ids.shape[1]:].tolist()
        raw=tk.decode(tokens,skip_special_tokens=True,clean_up_tokenization_spaces=False)
        if x.get("structured"):
            try: obj=strict(raw); valid=True; correct=canon(obj)==canon(strict(x["a"]))
            except (ValueError,TypeError):valid=False;correct=False
        else:valid=None;correct=norm(raw)==norm(x["a"])
        row={"id":x["id"],"kind":x["kind"],"stage":stage,"raw":raw,"tokens":tokens,"valid_json":valid,"correct":correct}
        print("JANUS_JSON_LEARN_TURN "+canon(row),flush=True)
        return row
    before=[gen(x,"parent","parent") for x in ev]
    # Identical restored adapter on a fixed subset before updates.
    clone=[gen(x,"json_r1","clone") for x in ev[:4]]
    assert [x["tokens"] for x in clone]==[x["tokens"] for x in before[:4]]
    model.set_adapter("json_r1")
    params=[t for n,t in model.named_parameters() if t.requires_grad]
    assert params and all("lora_" in n and ".json_r1." in n for n,t in model.named_parameters() if t.requires_grad)
    opt=torch.optim.AdamW(params,lr=1e-4,weight_decay=0.)
    order=train[:];random.Random(3404).shuffle(order)
    schedule=[]
    for i,x in enumerate(order):
        schedule.append(x)
        if i%2==1:schedule.append(replay[(i//2)%len(replay)])
    losses=[];start=time.perf_counter();model.train()
    for i,x in enumerate(schedule):
        opt.zero_grad(set_to_none=True);ids,labels=encode(x,True)
        loss=model(input_ids=ids,attention_mask=torch.ones_like(ids),labels=labels,use_cache=False).loss
        assert torch.isfinite(loss);loss.backward()
        torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True);opt.step()
        row={"step":i+1,"id":x["id"],"kind":x["kind"],"loss":float(loss.detach())}
        losses.append(row);print("JANUS_JSON_LEARN_STEP "+canon(row),flush=True)
    elapsed=time.perf_counter()-start
    assert h()==frozen and h("parent")==parent_hash and h("json_r1")!=initial
    model.save_pretrained(str(out/"candidate"),selected_adapters=["json_r1"],safe_serialization=True)
    child=out/"candidate/json_r1/adapter_model.safetensors"
    assert child.is_file() and sha(child)!=PARENT
    after=[gen(x,"json_r1","candidate") for x in ev]
    restored=[gen(x,"parent","rollback") for x in ev[-10:]]
    assert [x["tokens"] for x in restored]==[x["tokens"] for x in before[-10:]]
    def metrics(rr):
        return {k:{"correct":sum(x["correct"] for x in rr if x["kind"]==k),"total":sum(x["kind"]==k for x in rr)} for k in sorted({x["kind"] for x in rr})}
    reg=[x["id"] for x,y in zip(before,after) if x["correct"] and not y["correct"]]
    gain=sum(x["correct"] for x in after[:len(held)])-sum(x["correct"] for x in before[:len(held)])
    # Research candidate only; no loss of previously correct answers.
    report={"schema":"janus.g3.json_plasticity.learn.v1","parent_sha256":PARENT,"child_sha256":sha(child),
        "training_rows":len(train),"available_training_rows":len(tr),"held_rows":len(held),"retention_rows":len(previous),
        "training_steps":len(losses),"training_seconds":elapsed,"losses":losses,
        "by_source":dict(Counter(x["source"]["path"] for x in train)),"before":before,"after":after,
        "metrics":{"parent":metrics(before),"candidate":metrics(after)},"held_gain":gain,"regressions":reg,
        "research_gate":gain>0 and not reg,"parent_hash_unchanged":True,"base_hash_unchanged":True,
        "rollback_exact_subset":len(restored),"production_admission":False,"native_autodidact":False,
        "scope":"Bounded tranche of four-document curriculum, related subtree holdouts, no independent external exam; typed semantic equality, not raw formatting; no further training or promotion automatic."}
    write(out/"report.json",report);print("JANUS_JSON_LEARN_REPORT "+canon(report),flush=True)
if __name__=="__main__":main()
