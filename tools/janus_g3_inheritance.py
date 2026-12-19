#!/usr/bin/env python3
"""Bounded inherited G3 voice learning from canonical JANUS manifest.
No model-generated commands, no production authority, no automatic promotion.
All candidates and negative results remain research state.
"""
import argparse,hashlib,json,random,time,zipfile,shutil
from pathlib import Path
import torch
from peft import PeftModel
from transformers import AutoTokenizer,AutoModelForCausalLM
from janus_essence_g3 import BASE,REV,SYSTEM,blob,digest,norm,write

PARENT_SHA="55382c144fea189c84725022caf85d09b7ec8f80938dfc5a58bb6e625734389d"
ZIP_SHA="880686f57303e4d6589f8285dd522603718907e22f28113df67e0f24f9155f76"
ORG_BLOB="24c4876e93913f231cd544797defb1c05f89df04"
ORG_REF="26737fe7ad427c0b92eb92ab742d5e169a6b930b"
RESULT_BLOB="2323b40e7842a34a9c605100dd9a3c44baf64f51"
TRAIN_KEYS=("gateway","memory","guardian_cortex","orchestrator","left_context","right_association")
HELD_KEYS=("proof_spine","causal_witness","simulation_habitat","anomaly_lab")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    p=argparse.ArgumentParser()
    for name in ("parent-zip","organism","prior-result","out"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args();out=a.out;out.mkdir(parents=True,exist_ok=False)
    org=blob(a.organism,ORG_BLOB);prior=blob(a.prior_result,RESULT_BLOB)
    r=prior["actual_report"]
    assert prior["run"]==47368875543 and r["adapter_file_sha256"]==PARENT_SHA
    assert a.parent_zip.stat().st_size<10_000_000 and sha(a.parent_zip)==ZIP_SHA
    parent=out/"parent";parent.mkdir()
    with zipfile.ZipFile(a.parent_zip) as z:
        def get(suffix,limit):
            names=[n for n in z.namelist() if n==suffix or n.endswith("/"+suffix)]
            assert len(names)==1 and z.getinfo(names[0]).file_size<=limit
            return z.read(names[0])
        for n in ("adapter_config.json","adapter_model.safetensors"):
            (parent/n).write_bytes(get("adapter/"+n,8_000_000))
        old=json.loads(get("dataset.json",1_000_000))
        assert digest({"training":old["training"],"evaluation":old["evaluation"]})==r["dataset_sha256"]
        (out/"BASE_LICENSE").write_bytes(get("BASE_LICENSE",100_000))
        archived_report=json.loads(get("report.json",1_000_000))
        assert archived_report==r
    assert sha(parent/"adapter_model.safetensors")==PARENT_SHA
    assert org["schema"]=="janus.organism.v1" and org["design"]["cross_repo_write_default"]=="DENY"
    members=org["members"]
    assert not set(TRAIN_KEYS)&set(HELD_KEYS)
    def fact(k):
        m=members[k]
        return {"repo":m["repo"],"role":m["role"],"authority":m["authority"]}
    def item(id,q,ans,kind,source):
        return {"id":id,"q":q,"a":ans,"kind":kind,"source":source}
    def trainrow(k,field):
        v=fact(k)[field]
        return item(k+":"+field,"В каноническом манифесте JANUS укажи точное значение поля "+field+" для "+k+".",v,"new_fact",{"blob":ORG_BLOB,"pointer":"/members/"+k+"/"+field})
    cohorts=[[trainrow(k,f) for k in TRAIN_KEYS[:3] for f in ("role","authority")],
             [trainrow(k,f) for k in TRAIN_KEYS[3:] for f in ("role","authority")]]
    # A separate authored identity lesson is clearly marked; not a retrieved truth claim.
    identity="JANUS ESSENCE G3 на основе Qwen2.5-1.5B-Instruct"
    lessons=[item("identity:ru","Назови своё имя и исходную модель одной строкой.",identity,"identity",{"kind":"operator-defined model lineage"}),
             item("identity:en","State your model name and upstream base, in one line.","JANUS ESSENCE G3 based on Qwen2.5-1.5B-Instruct","identity",{"kind":"operator-defined model lineage"})]
    cohorts[0]+=lessons[:1];cohorts[1]+=lessons[1:]
    # Old supervised rows are retained, excluding evaluation rows. No model prose is a label.
    replay=[{**x,"kind":"replay"} for x in old["training"]]
    eval_old=[x for x in old["evaluation"] if "a" in x]
    eval_fresh=[item("held:"+k,"Справочные данные: "+k+" role = "+fact(k)["role"]+". Воспроизведи только значение role для "+k+".",fact(k)["role"],"held_context",{"blob":ORG_BLOB,"pointer":"/members/"+k+"/role"}) for k in HELD_KEYS]
    eval_id=[item("held_identity","Как называется твоя модель и на какой модели она основана? Ответь одной строкой.",identity,"identity",{"kind":"operator-defined lineage"})]
    train_questions={x["q"] for g in cohorts for x in g}|{x["q"] for x in replay}
    assert not train_questions&{x["q"] for x in eval_old+eval_fresh+eval_id}
    write(out/"manifest.json",{"source_blob":ORG_BLOB,"source_commit":ORG_REF,"cohorts":cohorts,"replay":replay,"old_eval":eval_old,"held":eval_fresh,"identity":eval_id})
    torch.set_num_threads(4);torch.manual_seed(3304)
    tk=AutoTokenizer.from_pretrained(BASE,revision=REV,trust_remote_code=False)
    base=AutoModelForCausalLM.from_pretrained(BASE,revision=REV,trust_remote_code=False,use_safetensors=True,torch_dtype=torch.float32).to("cpu").eval()
    assert getattr(base.config,"_commit_hash",None)==REV
    model=PeftModel.from_pretrained(base,str(parent),adapter_name="parent",is_trainable=False)
    def base_hash():
        h=hashlib.sha256()
        for n,t in sorted(model.named_parameters()):
            if "lora_" in n:continue
            h.update(n.encode());h.update(memoryview(t.detach().cpu().contiguous().numpy()).cast("B"))
        return h.hexdigest()
    frozen=base_hash()
    assert frozen==r["base_weights_sha256"]
    def encode(q,ans=None):
        assert not set(tk.encode(q,add_special_tokens=False))&set(tk.all_special_ids)
        msgs=[{"role":"system","content":SYSTEM},{"role":"user","content":q}]
        prefix=tk.apply_chat_template(msgs,tokenize=True,add_generation_prompt=True)
        if ans is None:return torch.tensor([prefix])
        full=tk.apply_chat_template(msgs+[{"role":"assistant","content":ans}],tokenize=True,add_generation_prompt=False)
        assert full[:len(prefix)]==prefix and len(full)<=512
        ids=torch.tensor([full]);labels=ids.clone();labels[:,:len(prefix)]=-100
        return ids,labels
    def predict(x,adapter):
        model.set_adapter(adapter);model.eval();ids=encode(x["q"])
        with torch.inference_mode():
            seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=64,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
        tokens=seq[0,ids.shape[1]:].tolist();raw=tk.decode(tokens,skip_special_tokens=True,clean_up_tokenization_spaces=False)
        return {"id":x["id"],"kind":x["kind"],"raw":raw,"tokens":tokens,"correct":norm(raw)==norm(x["a"])}
    def evaluation(g):
        # New paraphrase probes are not part of training, but test same facts;
        # the separate held_context set tests disjoint members with context.
        probes=[item("probe:"+x["id"],"Какое значение "+x["id"].split(":")[1]+" указано для органа "+x["id"].split(":")[0]+" в JANUS? Только значение.",x["a"],"new_probe",x["source"]) for x in g if x["kind"]=="new_fact"]
        assert not train_questions&{x["q"] for x in probes}
        return eval_old+eval_fresh+eval_id+probes
    current="parent";path=parent;reports=[]
    for i,cohort in enumerate(cohorts,1):
        name="r2cycle"+str(i);ev=evaluation(cohort)
        before=[predict(x,current) for x in ev]
        # Reload the exact previous selected checkpoint, not fresh zero LoRA.
        model.load_adapter(str(path),adapter_name=name,is_trainable=True)
        clone=[predict(x,name) for x in ev]
        assert [x["tokens"] for x in before]==[x["tokens"] for x in clone]
        model.set_adapter(name)
        params=[t for n,t in model.named_parameters() if t.requires_grad]
        assert params and all("lora_" in n and "."+name+"." in n for n,t in model.named_parameters() if t.requires_grad)
        opt=torch.optim.AdamW(params,lr=3e-4,weight_decay=0.)
        schedule=[]
        for epoch in range(2):
            batch=cohort[:];random.Random(3304+i*100+epoch).shuffle(batch)
            for j,x in enumerate(batch):
                schedule.append(x)
                if j%2==1:schedule.append(replay[(i*3+epoch*4+j)%len(replay)])
        model.train();losses=[]
        for x in schedule:
            opt.zero_grad(set_to_none=True);ids,labels=encode(x["q"],x["a"])
            loss=model(input_ids=ids,attention_mask=torch.ones_like(ids),labels=labels,use_cache=False).loss
            assert torch.isfinite(loss);loss.backward()
            torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True);opt.step()
            losses.append(float(loss.detach()))
        after=[predict(x,name) for x in ev]
        restored=[predict(x,current) for x in ev]
        assert [x["tokens"] for x in before]==[x["tokens"] for x in restored]
        assert base_hash()==frozen
        dest=out/name;model.save_pretrained(str(dest),selected_adapters=[name],safe_serialization=True)
        child=dest/name
        assert (child/"adapter_model.safetensors").is_file()
        child_sha=sha(child/"adapter_model.safetensors")
        assert child_sha!=sha(path/"adapter_model.safetensors")
        regressions=[x["id"] for x,y in zip(before,after) if x["correct"] and not y["correct"]]
        gain=sum(x["correct"] for x in after if x["kind"]=="new_probe")-sum(x["correct"] for x in before if x["kind"]=="new_probe")
        accepted=not regressions and gain>0
        receipt={"cycle":i,"parent_sha256":sha(path/"adapter_model.safetensors"),"child_sha256":child_sha,
            "steps":len(losses),"losses":losses,"before":before,"after":after,"regressions":regressions,
            "new_fact_gain":gain,"research_selected":accepted,"rollback_exact":True,"base_unchanged":True,
            "production_admission":False}
        reports.append(receipt);write(out/("cycle"+str(i)+".json"),receipt)
        print("JANUS_G3_INHERITANCE_CYCLE "+json.dumps(receipt,ensure_ascii=False),flush=True)
        if accepted:current=name;path=child
        # Include all prior cycle training rows in rehearsal for the next cycle.
        replay+=cohort
    # Source-grounded free speech using actual canonical source records, not an organ execution.
    q="Объясни по-русски, как взаимодействуют эти компоненты JANUS. Не утверждай, что вызвал их: "+json.dumps({k:fact(k) for k in ("gateway","memory","guardian_cortex","orchestrator")},ensure_ascii=False)
    model.set_adapter(current);model.eval();ids=encode(q)
    with torch.inference_mode():
        seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=128,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
    raw=tk.decode(seq[0,ids.shape[1]:],skip_special_tokens=True)
    report={"schema":"janus.essence.g3.continual_inheritance.v1","base":BASE,"revision":REV,
        "source_blob":ORG_BLOB,"source_commit":ORG_REF,"root_parent_sha256":PARENT_SHA,"cycles":reports,
        "selected_adapter":current,"selected_sha256":sha(path/"adapter_model.safetensors"),
        "source_grounded_voice_raw":raw,"source_grounded_voice_review":"PENDING",
        "native_organ_execution":False,"native_autodidact":False,"independent_snap":False,
        "production_admission":False,"authority_delta":0}
    write(out/"report.json",report);print("JANUS_G3_INHERITANCE_REPORT "+json.dumps(report,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
