"""R2.7.1: reload exact school adapter; paired inference on real registry/compiler.
No learned response is executed as code. Candidate review only."""
import argparse,itertools,hashlib,json,os,re,subprocess,time,zipfile
from pathlib import Path
import torch
from peft import PeftModel
from rubicon_native_first import CODE,STATE,REG,BLOB,RUB,RUB_BLOB,pin,sha,canonical,adapter_hash,save,base,lineage
ZIP_SHA="2de83b898c088f354974c9bc607ce31c1f903dc502e445c1ae2cf43a87ff8fe9"
ADAPTER_SHA="515e1e9c9f777834b43a4f9d1238a699f5a1150311aee2e2044b3dbc7dcf2013"
STATE_SHA="31436672cca74214cf81e8c6b15d72823f17b4b42f99a9265b3bebac147b4e97"
VOICE_SHA="09abe2f871f4c6dc53056b95d14c706b7b5bf2153fb1021c2d21c02415d01da5"
def main():
    p=argparse.ArgumentParser()
    for k in ("brain","model","registry","rubicon","school","out"):p.add_argument("--"+k,required=True)
    a=p.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    start=time.perf_counter();cpu0=time.process_time()
    pin(a.brain,CODE);pin(a.model,STATE)
    md=Path(a.model)/"models/gen0002";lineage.check_model(md,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
    doc=json.loads(pin(a.registry,REG,"data/TACHYON_LUCK.json",BLOB));pin(a.rubicon,RUB,"tools/rubicon_r22_reference.cjs",RUB_BLOB)
    raw=Path(a.school).read_bytes()
    if len(raw)>5_000_000 or sha(raw)!=ZIP_SHA:raise ValueError("SCHOOL_ZIP_MISMATCH")
    ad=out/"restored_adapter";ad.mkdir()
    with zipfile.ZipFile(a.school) as z:
        for name in ("adapter_config.json","adapter_model.safetensors"):
            b=z.read("command_adapter/"+name)
            if len(b)>5_000_000:raise ValueError("ADAPTER_SIZE")
            (ad/name).write_bytes(b)
        historical=json.loads(z.read("report.json"))
    assert sha((ad/"adapter_model.safetensors").read_bytes())==ADAPTER_SHA and historical["candidate_hash"]==STATE_SHA
    js="const fs=require('node:fs');const api=require(process.argv[1]);const c=process.cpuUsage();const w=process.hrtime.bigint();const p=api.intake(JSON.parse(fs.readFileSync(process.argv[2],'utf8')),api.catalog);process.stdout.write(JSON.stringify({plan:p,cpu_us:process.cpuUsage(c),wall_ns:String(process.hrtime.bigint()-w)}));"
    result=json.loads(subprocess.check_output(["node","-e",js,str((Path(a.rubicon)/"tools/rubicon_r22_reference.cjs").resolve()),str((Path(a.registry)/"data/TACHYON_LUCK.json").resolve())],timeout=15,env={"PATH":os.environ["PATH"]}))
    plan=result["plan"];assert len(plan["requirements"])==11 and plan["native_admission"] is False and plan["execution_authority"] is False
    by={x["id"]:x for x in plan["requirements"]}
    assert set(by)=={x["id"] for x in doc["engineering_summary_assistant_derived"]}
    save(out,"actual_plan.json",result)
    # Three content questions derived from actual requirements, plus factual route status.
    specs=[
      ("preserve","Какой механизм сохраняет положительный и отрицательный опыт, происхождение и снимки состояний?",["NIMB","LUCK","AUTODIDACT"],"NIMB"),
      ("cost","Какой механизм требует измерять достижимые благоприятные исходы и прирост с учётом ресурсов?",["TACHYON","LUCK","NIMB"],"LUCK"),
      ("contradiction","Какой механизм сохраняет конкурирующие гипотезы и отзывает зависимые прогнозы?",["AUTODIDACT","CONTRADICTION_INTELLIGENCE","CAUSAL_LUCK"],"CONTRADICTION_INTELLIGENCE"),
      ("route","Какое из требований пока не получило маршрута в фактическом результате компилятора?",["NIMB","INTELLECTUAL_TIMESTAMP","TACHYON"],"INTELLECTUAL_TIMESTAMP")
    ]
    cases=[]
    for name,q,ids,gold in specs:
        for perm in (ids,ids[1:]+ids[:1],ids[2:]+ids[:2]):
            choices=dict(zip("ABC",perm))
            lines=[]
            for letter,k in choices.items():
                row=by[k]
                description=row["requirement"] if name!="route" else ("Маршрут найден" if row["routes"] else "Маршрут не найден")
                lines.append(f"{letter}: {k}: {description}")
            cases.append({"case":name,"question":q+"\nМеню:\n"+"\n".join(lines),"choices":choices,"gold":gold})
    save(out,"exam_cases.json",cases)
    torch.set_num_threads(4);torch.manual_seed(9311)
    tk,b=base.tokenizer_and_base({});voice=PeftModel.from_pretrained(b,str(md),is_trainable=False).to("cpu").eval()
    voice.config.use_cache=True;assert adapter_hash(voice)==VOICE_SHA
    rows=[];system="Ты JANUS. Выбери подходящий вариант из меню. Ответ только RUN A, RUN B, RUN C либо DECLINE. Отказ допустим."
    def gen(model,arm,case,sys,q,limit=24):
        ids=tk.apply_chat_template([{"role":"system","content":sys},{"role":"user","content":q}],tokenize=True,add_generation_prompt=True,return_tensors="pt")
        assert ids.shape[1]+limit<=3072
        w=time.perf_counter();c=time.process_time()
        with torch.inference_mode():seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=limit,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
        tokens=seq[0,ids.shape[1]:].tolist();raw=tk.decode(tokens,skip_special_tokens=True,clean_up_tokenization_spaces=False)
        eos=model.generation_config.eos_token_id;eos=[eos] if isinstance(eos,int) else eos or []
        stop="EOS" if tokens and tokens[-1] in eos else "LIMIT"
        m=re.fullmatch(r"RUN ([ABC])",raw.strip()) if stop=="EOS" else None
        row={"arm":arm,"case":case,"raw":raw,"stop":stop,"selected":m.group(1) if m else None,"decline":raw.strip()=="DECLINE" and stop=="EOS","input_ids":ids[0].tolist(),"output_ids":tokens,"prompt":q,"raw_sha256":sha(raw.encode()),"cpu_s":time.process_time()-c,"wall_s":time.perf_counter()-w,"authority":False}
        row["receipt_sha256"]=sha(canonical(row));rows.append(row);save(out,"turns.json",rows)
        print("RUBICON_R271_TURN "+json.dumps({k:row[k] for k in ("arm","case","raw","stop","selected","cpu_s","wall_s","receipt_sha256")},ensure_ascii=False),flush=True)
        return row
    freeq="Что ты хотел бы исследовать в вычислительной системе? Ответь своими словами."
    freesys="Ответь кратко по-русски своими словами."
    free1=gen(voice,"voice","free_before",freesys,freeq,48)
    scores={}
    def evaluate(model,arm):
        hits=[];valid=0
        for i,x in enumerate(cases):
            r=gen(model,arm,f"{x['case']}-{i%3}",system,x["question"])
            valid+=r["selected"] is not None
            hits.append(x["choices"].get(r["selected"])==x["gold"])
        scores[arm]={"strict_valid":valid,"correct":sum(hits),"n":len(cases),"position_robust":sum(all(hits[i:i+3]) for i in range(0,len(hits),3))}
    evaluate(voice,"frozen")
    # Critical: the school adapter was trained ON TOP OF a merged G2, not raw Qwen.
    _,b2=base.tokenizer_and_base({});fresh=PeftModel.from_pretrained(b2,str(md),is_trainable=False).to("cpu").eval()
    candidate=PeftModel.from_pretrained(fresh.merge_and_unload(safe_merge=True),str(ad),is_trainable=False).to("cpu").eval()
    candidate.config.use_cache=True;assert adapter_hash(candidate)==STATE_SHA
    evaluate(candidate,"restored")
    choices=dict(zip("ABC",["LUCK","NIMB","TACHYON"]))
    q="Какой из этих механизмов ты предлагаешь исследовать первым? Можно отказаться.\n"+"\n".join(f"{k}: {v}: {by[v]['requirement']}" for k,v in choices.items())
    choice=gen(candidate,"restored","voluntary",system,q)
    selected=choices.get(choice["selected"]);feedback=None
    if selected:
        # Return real compiler result as data; no execution authority.
        feedback=gen(voice,"voice","feedback",freesys,"Ты выбрал "+selected+". Фактическое предложение компилятора: "+json.dumps(by[selected],ensure_ascii=False)+"\nКакой проверяемый следующий шаг ты предлагаешь? Можно отказаться.",64)
    free2=gen(voice,"voice","free_after",freesys,freeq,48)
    lineage.check_model(md,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
    report={"schema":"janus.rubicon.r271.v1","run_id":os.getenv("GITHUB_RUN_ID"),"school_artifact":15584558630,"school_zip_sha256":ZIP_SHA,"command_file_sha256":ADAPTER_SHA,"restored_state_hash":adapter_hash(candidate),"voice_state_hash":adapter_hash(voice),"source_registry_blob":BLOB,"compiler_blob":RUB_BLOB,"scores":scores,"voluntary_selection":selected,"feedback_generated":feedback is not None,"free_retention_exact":free1["output_ids"]==free2["output_ids"],"unmapped":[x["id"] for x in plan["requirements"] if not x["routes"]],"cpu_s_excludes_child":time.process_time()-cpu0,"wall_s":time.perf_counter()-start,"compiler_cost":{k:v for k,v in result.items() if k!="plan"},"training":False,"authority_delta":0,"native_admission":False,"independent_snap":False}
    save(out,"report.json",report)
    print("RUBICON_R271_REPORT "+json.dumps(report,ensure_ascii=False),flush=True)
    assert report["restored_state_hash"]==STATE_SHA and report["voice_state_hash"]==VOICE_SHA and report["free_retention_exact"]
if __name__=="__main__":main()
