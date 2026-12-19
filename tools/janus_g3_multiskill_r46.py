#!/usr/bin/env python3
"""R4.6 actual G3 comparison: SFT vs anchored verified preference.
Two skills, same original LoRA parent, fixed update counts; compare measured
cost separately. No selection on final exam, no automatic promotion."""
import argparse,hashlib,random,time,zipfile
from pathlib import Path
import torch
from peft import PeftModel
from transformers import AutoTokenizer,AutoModelForCausalLM
from janus_essence_g3 import BASE,REV,SYSTEM,digest,norm,write
from janus_g3_json_curriculum import strict,canon
from janus_g3_json_learn import PARENT,PARENT_ZIP,sha,read
from janus_g3_method_competition import fixture_pairs,TRAIN_FORMS,DEV_FORM,TEST_FORMS
SKILLS=("typed_lookup","json_synthesis")
METHODS=("sft","anchored_preference")
STEPS=24
def synthesis(split,values):
    forms={"train":"Создай один JSON-объект: ключ {k} со значением {v} указанного типа; ключ marker со значением {m}. Никаких иных ключей.",
      "dev":"Запиши в JSON поля marker={m}, {k}={v}. Значения указаны как JSON, типы не меняй. Только объект.",
      "test":"Сформируй объект с двумя свойствами: {k} содержит JSON-значение {v}, marker содержит {m}. Не добавляй другие поля."}
    rows=[]
    for i,v in enumerate(values):
        k=["state","data","ready","count","items","limit","detail","value"][i%8];m=split+"_"+str(i)
        a={k:v,"marker":m};bad={k:canon(v),"marker":m}
        if canon(a)==canon(bad):bad={"marker":m}
        rows.append({"id":split+"-synth-"+str(i),"kind":"synthesis","structured":True,
             "q":forms[split].format(k=k,v=canon(v),m=canon(m)),"a":canon(a),"reject":canon(bad)})
    return rows
def corpus(skill):
    if skill=="typed_lookup":
        out=[fixture_pairs("train",[None,False,0,"0",[],{},[1,"x"],{"flag":True}],TRAIN_FORMS),
             fixture_pairs("dev",[True,17,"",{"limit":0}],(DEV_FORM,)),
             fixture_pairs("test",[None,False,0,"0",[],{},[2,"y"],{"flag":False}],TEST_FORMS)]
        for rows in out:
            for r in rows:r["reject"]='{"found":false}' if r["kind"]=="present" else '{"found":true,"value":null}'
        return out
    return [synthesis("train",[None,False,0,"0",[],{},[1,"x"],{"flag":True}]),
            synthesis("dev",[True,17,"",{"limit":0}]),synthesis("test",[None,False,0,"0",[],{},[2,"y"],{"flag":False}])]
def main():
    p=argparse.ArgumentParser();p.add_argument("--parent-zip",type=Path,required=True);p.add_argument("--parent",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    out=a.out;out.mkdir(parents=True,exist_ok=False)
    assert sha(a.parent_zip)==PARENT_ZIP and sha(a.parent/"adapter_model.safetensors")==PARENT
    with zipfile.ZipFile(a.parent_zip) as z:
        old=strict(read(z,"dataset.json",1_000_000));prior=strict(read(z,"report.json",1_000_000))
        assert digest({"training":old["training"],"evaluation":old["evaluation"]})==prior["dataset_sha256"]
        (out/"BASE_LICENSE").write_bytes(read(z,"BASE_LICENSE",100_000))
    replay=[dict(x,kind="replay",structured=False) for x in old["training"]]
    retain=[dict(x,kind="retention:"+x["kind"],structured=False) for x in old["evaluation"] if "a" in x]
    dev_old=[{"id":"neutral-math","q":"Ответь одним числом: 8+5.","a":"13","kind":"dev_retention"},
             {"id":"neutral-word","q":"Translate собака into English. One word.","a":"dog","kind":"dev_retention"}]
    data={s:corpus(s) for s in SKILLS}
    for tr,dev,test in data.values():
        assert not {x["q"] for x in tr+replay}&{x["q"] for x in dev+test+retain+dev_old}
        assert all(canon(strict(x["a"]))!=canon(strict(x["reject"])) for x in tr)
    write(out/"protocol.json",{"skills":data,"retention":retain,"dev_retention":dev_old,"methods":METHODS,"steps":STEPS,"parent":PARENT,
       "forecast":"HOLD: insufficient real cross-skill evidence; no claimed winner"})
    torch.set_num_threads(4);torch.manual_seed(4606)
    tk=AutoTokenizer.from_pretrained(BASE,revision=REV,trust_remote_code=False)
    base=AutoModelForCausalLM.from_pretrained(BASE,revision=REV,trust_remote_code=False,use_safetensors=True,torch_dtype=torch.float32).to("cpu").eval()
    assert getattr(base.config,"_commit_hash",None)==REV
    model=PeftModel.from_pretrained(base,str(a.parent),adapter_name="parent",is_trainable=False)
    def h(adapter=None):
        hh=hashlib.sha256()
        for n,t in sorted(model.named_parameters()):
            if adapter is None:
                if "lora_" in n:continue
            elif "."+adapter+"." not in n:continue
            hh.update(n.encode());hh.update(memoryview(t.detach().cpu().contiguous().numpy()).cast("B"))
        return hh.hexdigest()
    frozen=h();ph=h("parent");assert frozen==prior["base_weights_sha256"]
    def encode(x,answer=None):
        assert not set(tk.encode(x["q"],add_special_tokens=False))&set(tk.all_special_ids)
        msg=[{"role":"system","content":SYSTEM},{"role":"user","content":x["q"]}]
        pre=tk.apply_chat_template(msg,tokenize=True,add_generation_prompt=True)
        if answer is None:return torch.tensor([pre])
        full=tk.apply_chat_template(msg+[{"role":"assistant","content":answer}],tokenize=True,add_generation_prompt=False)
        assert full[:len(pre)]==pre and len(full)<=1024
        ids=torch.tensor([full]);labels=ids.clone();labels[:,:len(pre)]=-100
        return ids,labels
    def logp(x,answer):
        ids,labels=encode(x,answer)
        logits=model(input_ids=ids,attention_mask=torch.ones_like(ids),use_cache=False).logits[:,:-1,:]
        target=labels[:,1:];mask=target!=-100
        # Sum only assistant token log-probabilities; DPO pair preference.
        lp=torch.nn.functional.log_softmax(logits[mask],dim=-1).gather(1,target[mask].unsqueeze(1)).sum()
        return lp,ids.numel(),int(mask.sum())
    def gen(x,name,stage):
        model.set_adapter(name);model.eval();ids=encode(x);start=time.process_time()
        with torch.inference_mode():
            seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=96 if x.get("structured") else 48,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
        tokens=seq[0,ids.shape[1]:].tolist();raw=tk.decode(tokens,skip_special_tokens=True,clean_up_tokenization_spaces=False)
        if x.get("structured"):
            try:ok=canon(strict(raw))==canon(strict(x["a"]))
            except (TypeError,ValueError):ok=False
        else:ok=norm(raw)==norm(x["a"])
        row={"id":x["id"],"kind":x["kind"],"stage":stage,"raw":raw,"tokens":tokens,"correct":ok,"cpu_seconds":time.process_time()-start}
        print("JANUS_R46_G3_TURN "+canon(row),flush=True);return row
    def scores(rr):
        return {k:{"correct":sum(x["correct"] for x in rr if x["kind"]==k),"total":sum(x["kind"]==k for x in rr)} for k in sorted({x["kind"] for x in rr})}
    receipts=[]
    for skill in SKILLS:
        train,dev,test=data[skill];devrows=dev+dev_old
        before=[gen(x,"parent",skill+"_parent_dev") for x in devrows];b=scores(before)
        # Shared reference log probabilities, only on training examples.
        ref={};model.set_adapter("parent");model.eval();rcpu=time.process_time();rtok=0
        with torch.inference_mode():
            for x in train:
                v,n,_=logp(x,x["a"]);u,m,_=logp(x,x["reject"]);ref[x["id"]]=float(v-u);rtok+=n+m
        refcost=time.process_time()-rcpu
        arms=[]
        for method in METHODS:
            name=skill+"_"+method;model.load_adapter(str(a.parent),adapter_name=name,is_trainable=True)
            clone=gen(devrows[0],name,name+"_clone");assert clone["tokens"]==before[0]["tokens"]
            model.set_adapter(name);initial=h(name);params=[t for n,t in model.named_parameters() if t.requires_grad]
            assert params and all("lora_" in n and "."+name+"." in n for n,t in model.named_parameters() if t.requires_grad)
            opt=torch.optim.AdamW(params,lr=1e-4,weight_decay=0.);tok=0;losses=[];start=time.perf_counter();cpu=time.process_time();model.train()
            for step in range(STEPS):
                x=replay[(step//4)%len(replay)] if step%4==3 else train[(step-step//4)%len(train)]
                opt.zero_grad(set_to_none=True);lp,n,nt=logp(x,x["a"]);tok+=n
                loss=-lp/nt
                if method=="anchored_preference" and x["kind"]!="replay":
                    rejected,m,_=logp(x,x["reject"]);tok+=m
                    loss=loss-.5*torch.nn.functional.logsigmoid(.1*(lp-rejected-ref[x["id"]]))
                assert torch.isfinite(loss);loss.backward();torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True);opt.step()
                rec={"step":step+1,"id":x["id"],"loss":float(loss.detach()),"input_tokens_cumulative":tok}
                losses.append(rec);print("JANUS_R46_G3_STEP "+canon({"skill":skill,"method":method,**rec}),flush=True)
            elapsed=time.perf_counter()-start;cost=time.process_time()-cpu
            assert h()==frozen and h("parent")==ph and h(name)!=initial
            model.save_pretrained(str(out/"candidates"),selected_adapters=[name],safe_serialization=True)
            f=out/"candidates"/name/"adapter_model.safetensors"
            after=[gen(x,name,name+"_dev") for x in devrows];m=scores(after)
            classes=[k for k in m if k!="dev_retention"]
            gain=sum(m[k]["correct"]-b[k]["correct"] for k in classes)
            eligible=gain>0 and all(2*m[k]["correct"]>=m[k]["total"] for k in classes) and all(not x["correct"] or y["correct"] for x,y in zip(before,after) if x["kind"]=="dev_retention")
            arm={"name":name,"method":method,"sha256":sha(f),"steps":STEPS,"input_tokens":tok,"train_cpu_seconds":cost,"train_wall_seconds":elapsed,
                 "reference_cpu_seconds":refcost if method=="anchored_preference" else 0,"reference_tokens":rtok if method=="anchored_preference" else 0,
                 "development":after,"metrics":m,"eligible":eligible,"gain":gain,"losses":losses}
            arms.append(arm);print("JANUS_R46_G3_ARM "+canon(arm),flush=True)
        options=[x for x in arms if x["eligible"]]
        chosen=max(options,key=lambda x:(x["gain"],-x["train_cpu_seconds"]-x["reference_cpu_seconds"])) if options else None
        seal={"skill":skill,"selected":chosen["name"] if chosen else None,"arms":arms,"baseline":before}
        write(out/(skill+"_selection.json"),seal)
        final={"admitted":False,"reason":"NO_ELIGIBLE_DEVELOPMENT"}
        if chosen:
            ev=test+retain;bb=[gen(x,"parent",skill+"_parent_final") for x in ev];aa=[gen(x,chosen["name"],skill+"_candidate_final") for x in ev]
            base_m=scores(bb);cand=scores(aa);classes=[k for k in cand if not k.startswith("retention:")]
            checks={"skill_gain":sum(cand[k]["correct"]-base_m[k]["correct"] for k in classes)>0,
                "per_class_half":all(2*cand[k]["correct"]>=cand[k]["total"] for k in classes),
                "retention":all(not x["correct"] or y["correct"] for x,y in zip(bb,aa) if x["kind"].startswith("retention:"))}
            restored=[gen(x,"parent",skill+"_rollback") for x in retain]
            assert [x["tokens"] for x in restored]==[x["tokens"] for x in bb[-len(retain):]]
            final={"admitted":all(checks.values()),"checks":checks,"before":bb,"after":aa,"metrics":{"parent":base_m,"candidate":cand},"rollback_exact":len(restored),
              "break_even":None,"cost_scope":"Generation CPU observed; no equivalent-quality downstream saving established"}
        receipts.append({"skill":skill,"arms":arms,"baseline_dev":before,"selection":seal["selected"],"selection_sha256":sha(out/(skill+"_selection.json")),"final":final})
    assert h()==frozen and h("parent")==ph
    report={"schema":"janus.autodidact.r46.g3_multiskill.v1","parent":PARENT,"skills":receipts,"total_optimizer_updates":len(SKILLS)*len(METHODS)*STEPS,
       "base_unchanged":True,"parent_unchanged":True,"production_admission":False,"native_autodidact":False,"break_even":None,
       "limitations":["One seed, two synthetic JSON-related skills, no actual archive recall or independent SNAP.","Matched optimizer updates, NOT matched compute: preference uses rejected and reference forwards. Report tokens and CPU separately; no universal ranking.","Anchored preference is SFT + DPO-style loss, not pure DPO. Same-code held fixtures; typed lookup uses R42 fixture family, not novel external source.","No production change, no learned G3 selector or native Tachyon."]}
    write(out/"report.json",report);print("JANUS_R46_G3_REPORT "+canon(report),flush=True)
if __name__=="__main__":main()
