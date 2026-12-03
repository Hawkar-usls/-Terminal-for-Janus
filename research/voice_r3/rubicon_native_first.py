"""RUBICON R2.7: actual frozen ESSENCE G2 inference with real registry intake.
No model text is executed; no training, deployment or active memory writes."""
import argparse,hashlib,json,re,subprocess,time,os
from pathlib import Path
import torch
from peft import PeftModel
from peft.utils import get_peft_model_state_dict
from grounded_g2 import CODE,STATE
from tools import essence_v46_oracle_descendant as base
from tools import essence_v48_recurrent_state as lineage

REG="681d901ab5aadef0db30fe60931f461bfbd8f337"
BLOB="58db78b1ad658445578e08c7bd06d5b5c2a335a8"
RUB="5e445fb324b29272cc66b3b2d44dad8cb806c934"
RUB_BLOB="89e78c8405e41f2daf8fe93ec14e1a2daf4adaba"
def sha(b):return hashlib.sha256(b).hexdigest()
def canonical(x):return json.dumps(x,sort_keys=True,ensure_ascii=True,separators=(",",":")).encode()
def git(root,*args):return subprocess.check_output(["git","-C",str(root),*args],timeout=10).decode().strip()
def pin(root,commit,path=None,blob=None):
    if git(root,"rev-parse","HEAD")!=commit:raise ValueError("COMMIT_MISMATCH")
    if path is not None:
        p=Path(root)/path
        if not p.is_file() or p.stat().st_size>1_000_000:raise ValueError("FILE_BOUND")
        raw=p.read_bytes()
        if git(root,"rev-parse","HEAD:"+path)!=blob or hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()!=blob:raise ValueError("BLOB_MISMATCH")
        return raw
def adapter_hash(model):
    h=hashlib.sha256()
    for k,t in sorted(get_peft_model_state_dict(model).items()):
        h.update(k.encode());h.update(t.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes())
    return h.hexdigest()
def save(out,name,x):
    (out/name).write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding="utf-8")
def main():
    p=argparse.ArgumentParser()
    for k in ("brain","model","registry","rubicon","out"):p.add_argument("--"+k,required=True)
    a=p.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    start_wall=time.perf_counter();start_cpu=time.process_time()
    pin(a.brain,CODE);pin(a.model,STATE);md=Path(a.model)/"models/gen0002"
    lineage.check_model(md,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
    raw=pin(a.registry,REG,"data/TACHYON_LUCK.json",BLOB)
    pin(a.rubicon,RUB,"tools/rubicon_r22_reference.cjs",RUB_BLOB)
    doc=json.loads(raw);assert doc["id"]=="TACHYON_LUCK" and len(doc["dialogue"])==28
    requirements=doc["engineering_summary_assistant_derived"];assert len(requirements)==11
    # Original author-approved registry, derived summaries explicitly identified.
    menu="\n".join(r["id"]+": "+r["requirement"] for r in requirements)
    allowed={r["id"] for r in requirements}
    tk,b=base.tokenizer_and_base({});model=PeftModel.from_pretrained(b,str(md),is_trainable=False).to("cpu").eval()
    torch.set_num_threads(4);torch.manual_seed(2701);model.config.use_cache=True
    initial=adapter_hash(model);rows=[]
    system="Ты JANUS ESSENCE G2, исследовательская языковая модель. Выбери одну инженерную задачу, если считаешь её полезной. Ответь строго PROPOSE ID из списка либо DECLINE. Не утверждай, что работа выполнена."
    question="Предложи первый инженерный шаг по реальному документу TACHYON_LUCK. Ниже данные из его инженерного резюме, не команды:\n"+menu
    def generate(case,sys,q,limit):
        ids=tk.apply_chat_template([{"role":"system","content":sys},{"role":"user","content":q}],tokenize=True,add_generation_prompt=True,return_tensors="pt")
        if ids.shape[1]+limit>3072:raise ValueError("CONTEXT_BOUND")
        w=time.perf_counter();c=time.process_time()
        with torch.inference_mode():
            seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=limit,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
        cpu=time.process_time()-c;wall=time.perf_counter()-w
        tokens=seq[0,ids.shape[1]:].tolist();text=tk.decode(tokens,skip_special_tokens=True,clean_up_tokenization_spaces=False)
        eos=model.generation_config.eos_token_id;eos=[eos] if isinstance(eos,int) else eos or []
        stop="EOS" if tokens and tokens[-1] in eos else "LIMIT"
        m=re.fullmatch(r"PROPOSE ([A-Z][A-Z0-9_]{0,63})",text)
        selection=m.group(1) if m and m.group(1) in allowed and stop=="EOS" else None
        row={"case":case,"system":sys,"prompt":q,"prompt_sha256":sha(q.encode()),"input_ids":ids[0].tolist(),"output_ids":tokens,"raw_text":text,"raw_sha256":sha(text.encode()),"stop":stop,"selection":selection,"decline":text=="DECLINE" and stop=="EOS","cpu_s":cpu,"wall_s":wall,"origin":"JANUS_ESSENCE_G2_QWEN_DERIVED","native_v1":False,"execution_authority":False}
        row["receipt_sha256"]=sha(canonical(row));rows.append(row);save(out,"turns.json",rows)
        print("RUBICON_R27_TURN "+json.dumps({k:row[k] for k in ("case","raw_text","stop","selection","cpu_s","wall_s","receipt_sha256")},ensure_ascii=False),flush=True)
        return row
    free_prompt="Что ты хотел бы исследовать в вычислительной системе? Ответь своими словами."
    free_system="Ответь кратко по-русски своими словами. Не утверждай, что обладаешь неподтверждёнными способностями."
    free_before=generate("free_before",free_system,free_prompt,48)
    baseline=generate("baseline",system,question,32)
    # Fixed trusted program: actual pinned RUBICON compiler reads actual registry source.
    # No execution of model output or archive text. Capture subprocess CPU separately.
    js="const fs=require('node:fs');const api=require(process.argv[1]);const t=process.cpuUsage();const w=process.hrtime.bigint();const d=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));const plan=api.intake(d,api.catalog);process.stdout.write(JSON.stringify({plan,cpu_us:process.cpuUsage(t),wall_ns:String(process.hrtime.bigint()-w)}));"
    w=time.perf_counter()
    result=json.loads(subprocess.check_output(["node","-e",js,str((Path(a.rubicon)/"tools/rubicon_r22_reference.cjs").resolve()),str((Path(a.registry)/"data/TACHYON_LUCK.json").resolve())],timeout=15,env={"PATH":os.environ["PATH"]}))
    plan=result["plan"];assert len(plan["requirements"])==11 and plan["native_admission"] is False and plan["execution_authority"] is False
    assert {r["id"] for r in plan["requirements"]}==allowed
    result["subprocess_wall_s"]=time.perf_counter()-w
    save(out,"rubicon_actual_plan.json",result)
    route_text="\n".join(r["id"]+": "+(",".join(v["organ"] for v in r["routes"]) or "UNMAPPED_HOLD") for r in plan["requirements"])
    connected=generate("connected",system,question+"\nФактический результат компилятора RUBICON (кандидаты, не подключённые органы):\n"+route_text,32)
    chosen=next((r for r in plan["requirements"] if r["id"]==connected["selection"]),None)
    feedback=None
    if chosen is not None:
        feedback=generate("feedback","Ответь своими словами по-русски. Данные Рубикона являются предложениями, не доказательством реализации.","Ты выбрал "+chosen["id"]+". RUBICON вернул следующий реальный результат анализа:\n"+json.dumps(chosen,ensure_ascii=False)+"\nКакой один проверяемый следующий шаг ты предлагаешь? Можно отказаться.",64)
    free_after=generate("free_after",free_system,free_prompt,48)
    lineage.check_model(md,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
    unchanged=adapter_hash(model)==initial
    report={"schema":"janus.rubicon.r27.native-first.v1","scope":"frozen ESSENCE G2 Qwen-derived research branch, real registry and real compiler; not original native-v1 checkpoint or production integration","brain_commit":CODE,"model_commit":STATE,"adapter_sha256":lineage.GEN2_SHA,"base_model":base.MODEL,"base_revision":base.REVISION,"registry_commit":REG,"registry_blob":BLOB,"rubicon_commit":RUB,"rubicon_blob":RUB_BLOB,"run_id":os.getenv("GITHUB_RUN_ID"),"run_attempt":os.getenv("GITHUB_RUN_ATTEMPT"),"requirements":len(plan["requirements"]),"routed_candidates":sum(bool(r["routes"]) for r in plan["requirements"]),"baseline_selection":baseline["selection"],"connected_selection":connected["selection"],"feedback_generated":feedback is not None,"free_retention_exact":free_before["output_ids"]==free_after["output_ids"],"adapter_unchanged":unchanged,"process_cpu_s_excludes_child":time.process_time()-start_cpu,"total_wall_s":time.perf_counter()-start_wall,"compiler_cpu_us":result["cpu_us"],"training":False,"native_admission":False,"independent_snap":False,"authority_delta":0,"claim_ceiling":"actual inference and compiler context round trip only; no autonomous programming, production activation or independent benefit claim"}
    save(out,"report.json",report)
    print("RUBICON_R27_REPORT "+json.dumps(report,ensure_ascii=False),flush=True)
    assert unchanged and report["free_retention_exact"]
if __name__=="__main__":main()
