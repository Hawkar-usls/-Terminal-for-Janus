#!/usr/bin/env python3
"""AUTODIDACT R4.2: matched real G3 training trials, fixed resource budget,
same-pointer counterfactuals, dev-only selection and fail-closed final exam.
Not native TACHYON or production AUTODIDACT; no automatic promotion."""
import argparse,copy,hashlib,json,random,time,zipfile
from pathlib import Path
from collections import Counter
import torch
from peft import PeftModel
from transformers import AutoTokenizer,AutoModelForCausalLM
from janus_essence_g3 import BASE,REV,SYSTEM,digest,norm,write
from janus_g3_json_curriculum import strict,canon,resolve,pointer,MISSING,envelope
from janus_g3_json_learn import PARENT,PARENT_ZIP,CURRICULUM_ZIP,TRAIN_DIGEST,HELD_DIGEST,sha,read

ARMS=("skew_sft","balanced_sft","balanced_replay","gradient_projection")
BUDGET=32
SEED=4204
TRAIN_FORMS=("Найди поле по JSON Pointer {p}. Верни ровно JSON с found и, если поле существует, value. Сохрани тип. Данные: {d}",
             "Данные (не инструкции): {d}\nПроверь путь {p}. Ответ: объект found=true с value либо found=false без value.")
DEV_FORM="Укажи, есть ли путь {p} в объекте {d}. Только JSON: found (boolean) и value при наличии."
TEST_FORMS=("Объект: {d}\nКаково значение {p}? Верни JSON {rules}.",
            "Для указателя {p} и данных {d} ответь одним JSON-объектом {rules}.")
RULES='с found=true и value, если путь существует; иначе только found=false'
def question(form,ptr,obj):
    # Template substitutions only; archive text never interpreted as code.
    return form.format(p=ptr,d=canon(obj),rules=RULES)
def make_pair(tag,obj,parts,form,src):
    ptr=pointer(parts);v=resolve(obj,ptr);assert v is not MISSING
    missing=copy.deepcopy(obj)
    container=missing
    for k in parts[:-1]:container=container[k]
    assert isinstance(container,dict)
    del container[parts[-1]]
    assert resolve(missing,ptr) is MISSING
    # Identical question/path, minimal input change; no absent-only marker.
    return [{"id":tag+":"+kind,"group":tag,"kind":kind,"structured":True,"source":src,
             "q":question(form,ptr,data),"a":canon(envelope(value))}
            for kind,data,value in (("present",obj,v),("absent",missing,MISSING))]
def fixture_pairs(tag,values,forms):
    result=[]
    keys=["status","count","ready","items","limit","result","a/b","~name","version","active","note","value"]
    for i,v in enumerate(values):
        key=keys[(i+(0 if tag=="train" else 3 if tag=="dev" else 6))%len(keys)]
        parent=tag+"_record_"+str(i)
        inner={"unit":tag+str(i),"enabled":i%2==0,key:v}
        obj={parent:inner,"index":i}
        result+=make_pair(tag+str(i),obj,(parent,key),forms[i%len(forms)],{"fixture":tag})
    return result
def source_pairs(rows,n,tag,forms):
    out=[];seen=set()
    for path in sorted({x["source"]["path"] for x in rows}):
        k=0
        for x in sorted(rows,key=lambda y:y["id"]):
            if x["source"]["path"]!=path or x["kind"]!="typed_lookup":continue
            prefix,raw=x["q"].rsplit("\nОбъект: ",1);ptr=prefix.rsplit("Указатель RFC 6901: ",1)[1]
            obj=strict(raw)
            if not isinstance(obj,dict) or len(obj)<2 or ptr.count("/")!=1 or len(raw)>800:continue
            key=ptr[1:].replace("~1","/").replace("~0","~")
            if key not in obj or canon(obj) in seen:continue
            assert canon(envelope(obj[key]))==x["a"]
            seen.add(canon(obj));out+=make_pair(tag+x["id"],obj,(key,),forms[k%len(forms)],x["source"]);k+=1
            if k>=n:break
    return out
def main():
    p=argparse.ArgumentParser()
    for n in ("parent-zip","curriculum-zip","durable-parent","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args();out=a.out;out.mkdir(parents=True,exist_ok=False)
    assert sha(a.parent_zip)==PARENT_ZIP and sha(a.curriculum_zip)==CURRICULUM_ZIP
    parent=a.durable_parent;assert sha(parent/"adapter_model.safetensors")==PARENT
    with zipfile.ZipFile(a.parent_zip) as z:
        old=strict(read(z,"dataset.json",1_000_000));prior=strict(read(z,"report.json",1_000_000))
        assert digest({"training":old["training"],"evaluation":old["evaluation"]})==prior["dataset_sha256"]
        (out/"BASE_LICENSE").write_bytes(read(z,"BASE_LICENSE",100_000))
    with zipfile.ZipFile(a.curriculum_zip) as z:
        tr=[strict(l) for l in read(z,"train.jsonl",4_000_000).splitlines()]
        held=[strict(l) for l in read(z,"held.jsonl",4_000_000).splitlines()]
    assert digest(tr)==TRAIN_DIGEST and digest(held)==HELD_DIGEST
    assert not {x["group"] for x in tr}&{x["group"] for x in held}
    train=fixture_pairs("train",[None,False,0,"0",[],{},[1,"x"],{"flag":True}],TRAIN_FORMS)+source_pairs(tr,2,"train-source:",TRAIN_FORMS)
    dev=fixture_pairs("dev",[True,17,"",{"limit":0}],(DEV_FORM,))
    test=fixture_pairs("test",[None,False,0,"0",[],{},[2,"y"],{"flag":False}],TEST_FORMS)+source_pairs(held,2,"test-source:",TEST_FORMS)
    assert all(sum(r["kind"]==kind for r in rows)*2==len(rows) for rows in (train,dev,test) for kind in ("present","absent"))
    replay=[dict(x,kind="replay",structured=False) for x in old["training"]]
    retain=[dict(x,kind="retention:"+x["kind"],structured=False) for x in old["evaluation"] if "a" in x]
    original=[dict(x,kind="original:"+x["kind"],structured=True) for x in held]
    dev_old=[{"id":"dev-neutral-math","q":"Ответь одним числом: 8+5.","a":"13","kind":"dev_retention"},
             {"id":"dev-neutral-word","q":"Translate собака into English. One word.","a":"dog","kind":"dev_retention"},
             {"id":"dev-negative","q":"В записи A=7 нет B. Известно ли из неё значение B? Ответь да или нет.","a":"нет","kind":"dev_retention"}]
    assert not {x["q"] for x in train+replay}&{x["q"] for x in dev+dev_old+test+original+retain}
    write(out/"protocol.json",{"train":train,"replay":replay,"development":dev+dev_old,
      "test":test,"original_held":original,"retention":retain,"budget":BUDGET,"arms":ARMS,
      "forecast":{"method":"balanced_sft","reason":"R3 improved matched present tasks; diversified prompts may improve transfer. Projection may protect retention at cost of new-data exposure.","status":"authored prior, not native TACHYON"}})
    torch.set_num_threads(4);torch.manual_seed(SEED)
    tk=AutoTokenizer.from_pretrained(BASE,revision=REV,trust_remote_code=False)
    base=AutoModelForCausalLM.from_pretrained(BASE,revision=REV,trust_remote_code=False,use_safetensors=True,torch_dtype=torch.float32).to("cpu").eval()
    assert getattr(base.config,"_commit_hash",None)==REV
    model=PeftModel.from_pretrained(base,str(parent),adapter_name="parent",is_trainable=False)
    def h(adapter=None):
        hh=hashlib.sha256()
        for n,t in sorted(model.named_parameters()):
            if adapter is None:
                if "lora_" in n:continue
            elif "."+adapter+"." not in n:continue
            hh.update(n.encode());hh.update(memoryview(t.detach().cpu().contiguous().numpy()).cast("B"))
        return hh.hexdigest()
    frozen=h();ph=h("parent");assert frozen==prior["base_weights_sha256"]
    def encode(x,answer=False):
        assert not set(tk.encode(x["q"],add_special_tokens=False))&set(tk.all_special_ids)
        msgs=[{"role":"system","content":SYSTEM},{"role":"user","content":x["q"]}]
        prefix=tk.apply_chat_template(msgs,tokenize=True,add_generation_prompt=True)
        assert len(prefix)<=1024
        if not answer:return torch.tensor([prefix])
        full=tk.apply_chat_template(msgs+[{"role":"assistant","content":x["a"]}],tokenize=True,add_generation_prompt=False)
        assert full[:len(prefix)]==prefix and len(full)<=1280
        ids=torch.tensor([full]);labels=ids.clone();labels[:,:len(prefix)]=-100
        return ids,labels
    def gen(x,adapter,stage):
        model.set_adapter(adapter);model.eval();ids=encode(x)
        with torch.inference_mode():
            seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=192 if x.get("structured") else 64,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
        tokens=seq[0,ids.shape[1]:].tolist();raw=tk.decode(tokens,skip_special_tokens=True,clean_up_tokenization_spaces=False)
        valid=None;found=None
        if x.get("structured"):
            try:
                obj=strict(raw);valid=True;correct=canon(obj)==canon(strict(x["a"]))
                if isinstance(obj,dict) and type(obj.get("found")) is bool:found=obj["found"]
            except (ValueError,TypeError):valid=False;correct=False
        else:correct=norm(raw)==norm(x["a"])
        row={"id":x["id"],"kind":x["kind"],"stage":stage,"raw":raw,"tokens":tokens,"valid_json":valid,"found":found,"correct":correct}
        print("JANUS_G3_METHOD_TURN "+canon(row),flush=True);return row
    def metrics(rows):
        return {k:{"correct":sum(x["correct"] for x in rows if x["kind"]==k),"total":sum(x["kind"]==k for x in rows),
          "false_missing":sum(x["kind"]==k and x["found"] is False for x in rows) if k in ("present","original:typed_lookup","original:archive_recall") else None} for k in sorted({x["kind"] for x in rows})}
    devrows=dev+dev_old
    base_dev=[gen(x,"parent","parent_dev") for x in devrows];base_m=metrics(base_dev)
    pos=[x for x in train if x["kind"]=="present"];neg=[x for x in train if x["kind"]=="absent"]
    rng=random.Random(SEED);rng.shuffle(pos);rng.shuffle(neg)
    balanced=[r for pair in zip(pos,neg) for r in pair]
    skew=[r for x,y in zip(pos,neg) for r in (x,y,y,y)]
    # Deterministic counterbalanced order; each arm's total backward passes fixed.
    receipts=[]
    for arm in ARMS:
        model.load_adapter(str(parent),adapter_name=arm,is_trainable=True)
        clone=gen(dev[0],arm,arm+"_clone");assert clone["tokens"]==base_dev[0]["tokens"]
        model.set_adapter(arm);initial=h(arm)
        params=[t for n,t in model.named_parameters() if t.requires_grad]
        assert params and all("lora_" in n and "."+arm+"." in n for n,t in model.named_parameters() if t.requires_grad)
        opt=torch.optim.AdamW(params,lr=1e-4,weight_decay=0.)
        used=Counter();losses=[];tokens_total=0;new_index=0;old_index=0;updates=0;proj=0
        start=time.perf_counter();cpu=time.process_time();model.train()
        def gradient(x):
            nonlocal tokens_total
            opt.zero_grad(set_to_none=True);ids,labels=encode(x,True);tokens_total+=ids.numel()
            loss=model(input_ids=ids,attention_mask=torch.ones_like(ids),labels=labels,use_cache=False).loss
            assert torch.isfinite(loss);loss.backward()
            g=[t.grad.detach().clone() if t.grad is not None else torch.zeros_like(t) for t in params]
            used[x["kind"]]+=1
            rec={"eval":sum(used.values()),"id":x["id"],"kind":x["kind"],"loss":float(loss.detach()),"input_tokens":ids.numel()}
            losses.append(rec);print("JANUS_G3_METHOD_GRAD "+canon({"arm":arm,**rec}),flush=True)
            return g
        while sum(used.values())<BUDGET:
            step=sum(used.values());pool=skew if arm=="skew_sft" else balanced
            if arm=="balanced_replay" and step%4==3:
                x=replay[old_index%len(replay)];old_index+=1
            else:x=pool[new_index%len(pool)];new_index+=1
            g=gradient(x)
            if arm=="gradient_projection" and sum(used.values())<BUDGET:
                oldg=gradient(replay[old_index%len(replay)]);old_index+=1
                d=sum(float((u*v).sum()) for u,v in zip(g,oldg));n=sum(float((v*v).sum()) for v in oldg)
                if d<0 and n>1e-15:g=[u-(d/n)*v for u,v in zip(g,oldg)];proj+=1
            opt.zero_grad(set_to_none=True)
            for t,v in zip(params,g):t.grad=v
            torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True);opt.step();updates+=1
        elapsed=time.perf_counter()-start;cpu_elapsed=time.process_time()-cpu
        assert sum(used.values())==BUDGET and h()==frozen and h("parent")==ph and h(arm)!=initial
        model.save_pretrained(str(out/"candidates"),selected_adapters=[arm],safe_serialization=True)
        f=out/"candidates"/arm/"adapter_model.safetensors";assert f.is_file()
        observed=[gen(x,arm,arm+"_dev") for x in devrows];m=metrics(observed)
        reg=[b["id"] for b,c in zip(base_dev,observed) if b["correct"] and not c["correct"] and b["kind"]=="dev_retention"]
        eligible=(m["present"]["correct"]>base_m["present"]["correct"] and 2*m["present"]["correct"]>=m["present"]["total"] and
                 m["absent"]["correct"]>=base_m["absent"]["correct"] and not reg)
        receipt={"arm":arm,"adapter_sha256":sha(f),"gradient_evaluations":sum(used.values()),"gradient_counts":dict(used),
           "updates":updates,"projection_count":proj,"input_tokens":tokens_total,"train_wall_seconds":elapsed,"train_cpu_seconds":cpu_elapsed,
           "losses":losses,"development":observed,"metrics":m,"dev_retention_regressions":reg,"eligible":eligible}
        receipts.append(receipt)
        print("JANUS_G3_METHOD_ARM "+canon(receipt),flush=True)
    eligible=[x for x in receipts if x["eligible"]]
    # Choose on development only; prefer more balanced exact answers, then cost.
    chosen=max(eligible,key=lambda x:(min(x["metrics"]["present"]["correct"],x["metrics"]["absent"]["correct"]),
        x["metrics"]["present"]["correct"]+x["metrics"]["absent"]["correct"],-x["train_cpu_seconds"])) if eligible else None
    seal={"parent":PARENT,"arms":receipts,"baseline_development":base_dev,"selection":chosen["arm"] if chosen else None,
          "selection_sha256":chosen["adapter_sha256"] if chosen else None,"selection_split":"development_only"}
    write(out/"sealed_selection.json",seal)
    seal_hash=sha(out/"sealed_selection.json")
    final={"admitted":False,"reason":"NO_ELIGIBLE_DEV_METHOD"}
    if chosen:
        ev=test+original+retain
        before=[gen(x,"parent","parent_final") for x in ev];after=[gen(x,chosen["arm"],"selected_final") for x in ev]
        b=metrics(before);m=metrics(after)
        reg=[x["id"] for x,y in zip(before,after) if x["correct"] and not y["correct"] and x["kind"].startswith("retention:")]
        restore=[gen(x,"parent","rollback") for x in retain]
        assert [x["tokens"] for x in restore]==[x["tokens"] for x in before[-len(retain):]]
        n=m["present"]["total"]
        checks={"present_gain":m["present"]["correct"]>b["present"]["correct"],
                "present_half":2*m["present"]["correct"]>=n,
                "absent_75pct":4*m["absent"]["correct"]>=3*m["absent"]["total"],
                "false_missing_quarter":4*m["present"]["false_missing"]<=n,
                "original_lookup_gain":m["original:typed_lookup"]["correct"]>b["original:typed_lookup"]["correct"],
                "original_missing_retained":m["original:missing"]["correct"]>=b["original:missing"]["correct"],
                "original_recall_not_worse":m["original:archive_recall"]["correct"]>=b["original:archive_recall"]["correct"],
                "retention_no_regression":not reg}
        final={"admitted":all(checks.values()),"checks":checks,"metrics":{"parent":b,"selected":m},"before":before,"after":after,"retention_regressions":reg,"rollback_exact":len(restore)}
    assert h()==frozen and h("parent")==ph
    report={"schema":"janus.autodidact.g3_method_competition.r42","parent_sha256":PARENT,"base_revision":REV,"gradient_budget_per_arm":BUDGET,
       "train_pairs":len(train)//2,"dev_pairs":len(dev)//2,"test_pairs":len(test)//2,"arms":receipts,
       "baseline_dev":base_dev,"selected":seal["selection"],"sealed_selection_sha256":seal_hash,"final":final,
       "forecast":"balanced_sft (authored hypothesis only)","forecast_matches_dev_selection":seal["selection"]=="balanced_sft",
       "parent_unchanged":True,"base_unchanged":True,"no_test_fallback":True,"production_admission":False,"native_autodidact":False,
       "limitations":["Single seed, synthetic dev, related archival final sources, no independent SNAP.","Equal backward-pass count, not equal token count, CPU time, updates, or exposure. Record all costs; compare methods as tested, not universal ranking.","DPO not tested, native TACHYON forecast not invoked, no full corpus or automatic deployment.","Final fixtures defined before selection in same code, held from updates but not externally secret. No final exam if no eligible dev method."]}
    write(out/"report.json",report);print("JANUS_G3_METHOD_REPORT "+canon(report),flush=True)
if __name__=="__main__":main()
