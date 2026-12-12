#!/usr/bin/env python3
"""R47.1 selective plasticity, actual G3 neural exam, explicit cpu/cuda.
Reference origin and R46 format specialist preserved. No admission to HOME.
External exam used only after candidate is sealed; no training on its prompts."""
import argparse,hashlib,json,random,time,zipfile
from pathlib import Path
import torch
from transformers import AutoTokenizer,AutoModelForCausalLM
from peft import PeftModel
from janus_essence_g3 import BASE,REV,SYSTEM,digest,norm,write
from janus_g3_json_learn import PARENT,PARENT_ZIP,sha,read
from janus_autodidact_semantic_r47 import evaluate,SPECIALIST,deterministic,strict,canon
from janus_autodidact_method_memory import gitblob
EXAM_BLOB="fd2e6d99d629919c870577e2aa644b51b4575761"
def training():
    vals=[{"phase":{"ready":False,"code":0}},[{"id":"x","items":[]},None],
      {"mode":"0","counts":[0,1,False]},[[],{},False,"false"],{"a/b":{"~key":[1,None]}},
      {"x":{"y":{"z":True}}},[{"key":0},{"key":"0"}],{"enabled":None,"list":[{},[]]},
      {"coords":[-2,3],"meta":{"ok":True}},["",{"path":"a","enabled":False}]]
    out=[]
    for i,v in enumerate(vals):
        obj={"record":v,"revision":"train_"+str(i)}
        q="Сформируй ровно один JSON-объект с полями record="+canon(v)+" и revision="+canon(obj["revision"])+". Не изменяй типы вложенных значений."
        out.append({"id":"nested-"+str(i),"q":q,"a":canon(obj),"kind":"type_correction","structured":True})
        q="В JSON "+canon(obj)+" извлеки /record. Верни только объект found и value; value должен иметь исходный тип."
        out.append({"id":"lookup-"+str(i),"q":q,"a":canon({"found":True,"value":v}),"kind":"type_correction","structured":True})
    return out
def main():
    p=argparse.ArgumentParser()
    for k in ("origin","specialist","exam","parent-zip","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--device",choices=("cpu","cuda"),default="cpu");p.add_argument("--local-files-only",action="store_true")
    a=p.parse_args();out=a.out;out.mkdir(parents=True,exist_ok=False)
    started=time.perf_counter()
    assert sha(a.origin/"adapter_model.safetensors")==PARENT and sha(a.specialist/"adapter_model.safetensors")==SPECIALIST
    assert gitblob(a.exam.read_bytes())==EXAM_BLOB and sha(a.parent_zip)==PARENT_ZIP
    held=strict(a.exam.read_bytes());assert len(held)==34
    with zipfile.ZipFile(a.parent_zip) as z:
        old=strict(read(z,"dataset.json",1_000_000));prior=strict(read(z,"report.json",1_000_000))
        assert digest({"training":old["training"],"evaluation":old["evaluation"]})==prior["dataset_sha256"]
        (out/"BASE_LICENSE").write_bytes(read(z,"BASE_LICENSE",100_000))
    replay=[dict(x,kind="replay",structured=False) for x in old["training"]]
    retain=[dict(x,kind="retention:"+x["kind"],structured=False) for x in old["evaluation"] if "a" in x]
    tr=training();assert not {x["q"] for x in tr+replay}&{x["q"] for x in held+retain}
    for x in held:assert evaluate(deterministic(x),x["expected"])["strict_exact"]
    torch.manual_seed(4701);torch.set_num_threads(4)
    dev=torch.device(a.device);dtype=torch.float32 if a.device=="cpu" else torch.float16
    if a.device=="cuda":
        assert torch.cuda.is_available()
        free,total=torch.cuda.mem_get_info()
        assert free>=5500*1024**2,"GPU_FREE_MEMORY_HOLD"
        torch.cuda.set_per_process_memory_fraction(.65)
        torch.cuda.reset_peak_memory_stats()
    def sync():
        if a.device=="cuda":torch.cuda.synchronize()
    tk=AutoTokenizer.from_pretrained(BASE,revision=REV,trust_remote_code=False,local_files_only=a.local_files_only,token=False)
    base=AutoModelForCausalLM.from_pretrained(BASE,revision=REV,trust_remote_code=False,use_safetensors=True,torch_dtype=dtype,local_files_only=a.local_files_only,token=False).to(dev).eval()
    assert getattr(base.config,"_commit_hash",None)==REV
    model=PeftModel.from_pretrained(base,str(a.origin),adapter_name="origin",is_trainable=False)
    model.load_adapter(str(a.specialist),adapter_name="specialist",is_trainable=False)
    model.load_adapter(str(a.specialist),adapter_name="selective",is_trainable=True)
    def h(adapter=None):
        hh=hashlib.sha256()
        for n,t in sorted(model.named_parameters()):
            if adapter is None:
                if "lora_" in n:continue
            elif "."+adapter+"." not in n:continue
            hh.update(n.encode());hh.update(memoryview(t.detach().cpu().contiguous().numpy()).cast("B"))
        return hh.hexdigest()
    frozen=h();origin_h=h("origin");specialist_h=h("specialist")
    if a.device=="cpu":assert frozen==prior["base_weights_sha256"]
    def encode(x,answer=False):
        assert not set(tk.encode(x["q"],add_special_tokens=False))&set(tk.all_special_ids)
        msg=[{"role":"system","content":SYSTEM},{"role":"user","content":x["q"]}]
        prefix=tk.apply_chat_template(msg,tokenize=True,add_generation_prompt=True)
        if not answer:return torch.tensor([prefix],device=dev)
        full=tk.apply_chat_template(msg+[{"role":"assistant","content":x["a"]}],tokenize=True,add_generation_prompt=False)
        assert full[:len(prefix)]==prefix and len(full)<=1024
        ids=torch.tensor([full],device=dev);labels=ids.clone();labels[:,:len(prefix)]=-100
        return ids,labels
    def gen(x,name):
        model.set_adapter(name);model.eval();ids=encode(x);sync();start=time.perf_counter();cpu=time.process_time()
        with torch.inference_mode():
            seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=96 if x.get("structured",True) else 48,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
        sync();elapsed=time.perf_counter()-start;cpu_elapsed=time.process_time()-cpu
        toks=seq[0,ids.shape[1]:].tolist();raw=tk.decode(toks,skip_special_tokens=True,clean_up_tokenization_spaces=False)
        if x.get("structured",True):m=evaluate(raw,x["expected"])
        else:
            ok=norm(raw)==norm(x["a"]);m={"strict_exact":ok,"normalized_exact":ok,"strict_json":None}
        row={"id":x["id"],"kind":x["kind"],"adapter":name,"raw":raw,"tokens":toks,"metrics":m,"wall_seconds":elapsed,"cpu_seconds":cpu_elapsed}
        print("JANUS_R471_TURN "+canon(row),flush=True);return row
    write(out/"protocol.json",{"source_exam_blob":EXAM_BLOB,"train":tr,"replay_ids":[x["id"] for x in replay],"origin":PARENT,"specialist":SPECIALIST,"updates":24,"device":a.device,
        "purpose":"selective correction of nested types; no independent source in train; single authored strategy, not matched method competition"})
    # Verify clone before training on a training prompt, not external data.
    probe=dict(tr[0],expected=strict(tr[0]["a"]))
    clone=[gen(probe,n) for n in ("specialist","selective")];assert clone[0]["tokens"]==clone[1]["tokens"]
    model.set_adapter("selective");initial=h("selective");params=[t for n,t in model.named_parameters() if t.requires_grad]
    assert params and all("lora_" in n and ".selective." in n for n,t in model.named_parameters() if t.requires_grad)
    opt=torch.optim.AdamW(params,lr=1e-4,weight_decay=0.);model.train()
    order=list(tr);random.Random(4701).shuffle(order);losses=[];count=0;start=time.perf_counter();cpu=time.process_time()
    for i in range(24):
        x=replay[(i//4)%len(replay)] if i%4==3 else order[(i-i//4)%len(order)]
        ids,labels=encode(x,True);count+=ids.numel()
        opt.zero_grad(set_to_none=True);loss=model(input_ids=ids,attention_mask=torch.ones_like(ids),labels=labels,use_cache=False).loss
        assert torch.isfinite(loss);loss.backward();torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True);opt.step()
        rec={"step":i+1,"id":x["id"],"loss":float(loss.detach()),"input_tokens":ids.numel()}
        losses.append(rec);print("JANUS_R471_STEP "+canon(rec),flush=True)
    sync();trainwall=time.perf_counter()-start;traincpu=time.process_time()-cpu
    assert h()==frozen and h("origin")==origin_h and h("specialist")==specialist_h and h("selective")!=initial
    model.save_pretrained(str(out/"candidate"),selected_adapters=["selective"],safe_serialization=True)
    child=sha(out/"candidate"/"selective"/"adapter_model.safetensors")
    write(out/"seal.json",{"child":child,"parent":SPECIALIST,"origin":PARENT,"base_revision":REV,"device":a.device,"runtime_base_hash":frozen,"exam_blob":EXAM_BLOB,"updates":24})
    # All three reference/candidate arms evaluated once on the sealed source.
    ev=held+retain
    arms={n:[gen(x,n) for x in ev] for n in ("origin","specialist","selective")}
    def score(rows):
        return {k:{m:sum(x["metrics"][m] for x in rows if x["kind"]==k) for m in ("strict_exact","normalized_exact")} | {"total":sum(x["kind"]==k for x in rows)} for k in sorted({x["kind"] for x in rows})}
    scores={k:score(v) for k,v in arms.items()}
    new=arms["selective"];refs=[arms["origin"],arms["specialist"]]
    reg={n:[x["id"] for x,y in zip(arms[n],new) if x["metrics"]["normalized_exact"] and not y["metrics"]["normalized_exact"]] for n in ("origin","specialist")}
    newgain=sum(y["metrics"]["normalized_exact"] and not x["metrics"]["normalized_exact"] for x,y in zip(arms["specialist"],new) if x["kind"].startswith("external_"))
    restore=[gen(x,"origin") for x in retain];assert [x["tokens"] for x in restore]==[x["tokens"] for x in arms["origin"][-len(retain):]]
    checks={"no_semantic_regression_origin":not reg["origin"],"no_semantic_regression_specialist":not reg["specialist"],"new_semantic_gain":newgain>0,
        "strict_synthesis_retained":scores["selective"]["external_synthesis"]["strict_exact"]>=scores["specialist"]["external_synthesis"]["strict_exact"]}
    assert h()==frozen and h("origin")==origin_h and h("specialist")==specialist_h
    report={"schema":"janus.autodidact.r471.selective_type_correction.v1","origin":PARENT,"research_parent":SPECIALIST,"candidate_sha256":child,
        "base_revision":REV,"runtime_base_hash":frozen,"device":a.device,"dtype":str(dtype),"torch":torch.__version__,
        "updates":24,"input_tokens":count,"train_wall_seconds":trainwall,"train_cpu_seconds":traincpu,"total_wall_seconds":time.perf_counter()-started,
        "peak_gpu_allocated_bytes":torch.cuda.max_memory_allocated() if a.device=="cuda" else None,"energy_joules":None,
        "scores":scores,"raw_arms":arms,"losses":losses,"checks":checks,"semantic_regressions":reg,"new_semantic_gain_vs_specialist":newgain,
        "research_gate":all(checks.values()),"rollback_exact":len(restore),"parent_unchanged":True,"production_admission":False,"break_even":None,
        "limitations":["Single candidate strategy and seed, external source values with authored prompts. Source not hidden from experiment designers; no external independent SNAP.","GPU FP16 runtime precision differs from CPU FP32, no cross-device equivalence or speedup claimed without matched measurements.","Format specialist is a research ancestor, not admitted production. Deterministic baseline receives structured operations; no validated payback."]}
    write(out/"report.json",report);print("JANUS_R471_REPORT "+canon(report),flush=True)
if __name__=="__main__":main()
