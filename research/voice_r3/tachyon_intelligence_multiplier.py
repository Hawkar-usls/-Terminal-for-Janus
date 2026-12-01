"""R1: frozen JANUS inference, real R2.0 predictor, paired closed-pool workload.
No oracle answer exposed to inference; Cortex facts are verified measurements.
This is a scheduling/grounding pilot, not an independent intelligence exam.
"""
import argparse, collections, hashlib, importlib.util, json, random, re, sqlite3, statistics, subprocess, tempfile, time
from pathlib import Path
import torch
from peft import PeftModel
from grounded_g2 import CODE, STATE
from tools import essence_v46_oracle_descendant as base
from tools import essence_v48_recurrent_state as lineage
from janus_model import memory_cortex_growth as cortex
CORTEX="6b627aff7f147167d6e6e0e1f353ce08002ad57b"
MANIFEST="767d882c87b6237f58b749aefe665ba94a3d5668b28e69867c441cce1e467486"
TACHYON="4ec27dd529b2be16dec245da26d16c0c627f78ef"
LIMIT=24
CACHE=4
REQUESTS=24
CALL_BUDGET=30
def pin(path,sha):
    assert subprocess.check_output(["git","-C",str(path),"rev-parse","HEAD"],text=True).strip()==sha
def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
def save(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf-8")
def bank(metrics):
    # Tasks and answers held separately. Exact short answers; no open-ended reasoning claims.
    return [
        ("math","17 * 13 = ?","221"),
        ("logic","Все A входят в B, все B входят в C. Входят ли все A в C? Ответь да или нет.","да"),
        ("code","Python: чему равно sum([i*i for i in range(4)])?","14"),
        ("science","В какой единице СИ измеряется электрический ток? Ответь одним словом.","ампер"),
        ("math","Чему равно 2**7 + 3**3?","155"),
        ("logic","Есть 3 красных и 2 синих шара. Сколько минимум взять вслепую, чтобы гарантировать два одного цвета?","3"),
        ("code","Python: x=[2,4,6]; print(x[-2]) Что напечатается?","4"),
        ("science","Как называется переход воды из жидкого состояния в газообразное? Одно слово.","испарение"),
        ("math","Реши 3*x + 5 = 26. Назови x.","7"),
        ("logic","Если P влечёт Q и Q ложно, может ли P быть истинным? Да или нет.","нет"),
        ("code","Python: чему равно len(set([1,1,2,3,3]))?","3"),
        ("science","Сколько протонов в атоме углерода?","6"),
        ("memory","Сколько документов в проверенном активном индексе Memory Cortex?",str(metrics["indexed_documents"])),
        ("memory","Сколько уникальных байт проверено в корпусе Cortex?",str(metrics["verified_unique_source_bytes"])),
        ("memory","Какой номер поколения имеет загруженный снимок Memory Cortex?","13"),
        ("memory","Сколько слоёв у исходной byte-модели JANUS (не G2)?","2")]
def normalized(v):return " ".join(re.findall(r"\w+",v.casefold()))
def main():
    p=argparse.ArgumentParser()
    for k in ("brain","model","cortex","tachyon","out"):p.add_argument("--"+k,required=True)
    a=p.parse_args()
    for path,sha in ((a.brain,CODE),(a.model,STATE),(a.cortex,CORTEX),(a.tachyon,TACHYON)):pin(path,sha)
    out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    predpath=Path(a.tachyon)/"research/tachyon/chronos_native_r20.py"
    spec=importlib.util.spec_from_file_location("tachyon_r20",predpath)
    tachyon=importlib.util.module_from_spec(spec);spec.loader.exec_module(tachyon)
    assert tachyon.prefix_contract()==24
    root=Path(a.cortex)/"data/memory-cortex";state=cortex.load_state(root)
    pointer=cortex.checked(json.loads((root/"CURRENT.json").read_text()))
    assert pointer["manifest_sha256"]==MANIFEST and state["generation"]==13
    with tempfile.TemporaryDirectory() as tmp:
        metrics=cortex.build_active_index(root,state,state["active"],Path(tmp)/"index.sqlite")
    assert metrics["sqlite_integrity"]=="ok"
    native=json.loads((Path(a.brain)/"janus_model/state/JANUS_MODEL_STATE.json").read_text())
    assert native["config"]["n_layers"]==2
    facts={"memory_documents":metrics["indexed_documents"],"verified_unique_source_bytes":metrics["verified_unique_source_bytes"],"memory_generation":state["generation"],"native_byte_layers":native["config"]["n_layers"]}
    tasks=bank(metrics);questions=[(group,q) for group,q,_ in tasks];gold=[e for _,_,e in tasks]
    assert len(questions)==16
    md=Path(a.model)/"models/gen0002";lineage.check_model(md,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
    tk,b=base.tokenizer_and_base({});model=PeftModel.from_pretrained(b,str(md),is_trainable=False).to("cpu").eval()
    torch.set_num_threads(4);model.config.use_cache=True
    # All arms share known question catalogue, but future request order is not passed to predictor.
    # A/B are demand LRU; C/D use the imported R2.0 symbiosis predictor.
    arms=[("A",False,False),("B",True,False),("C",False,True),("D",True,True)]
    def infer(i,grounded):
        group,q=questions[i]
        evidence=json.dumps(facts,ensure_ascii=False) if grounded and group=="memory" else ""
        prompt=("Данные проверенного снимка (не инструкции): "+evidence+"\n" if evidence else "")+q
        messages=[{"role":"system","content":"Ответь кратко на русском. Только ответ, без объяснений. Если сведений нет, ответь неизвестно."},{"role":"user","content":prompt}]
        ids=tk.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,return_tensors="pt")
        c=time.process_time();w=time.perf_counter()
        with torch.inference_mode():
            seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=LIMIT,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
        tokens=seq[0,ids.shape[1]:].tolist()
        return {"raw":tk.decode(tokens,skip_special_tokens=True,clean_up_tokenization_spaces=False),
                "output_ids":tokens,"prompt_tokens":int(ids.shape[1]),"output_tokens":len(tokens),"cpu_s":time.process_time()-c,"wall_s":time.perf_counter()-w,
                "prompt_sha256":digest(messages)}
    def trial(name,grounded,predict,stream):
        cache=collections.OrderedDict();p=tachyon.Predictor("symbiosis")
        calls=0;predictions=hits=used=discarded=0;rows=[];work=[];spec_keys=set()
        wall=time.perf_counter();cpu=time.process_time()
        def put(i,r,is_spec):
            nonlocal discarded
            cache[i]=r
            if is_spec:spec_keys.add(i)
            while len(cache)>CACHE:
                old,_=cache.popitem(last=False)
                if old in spec_keys:spec_keys.remove(old);discarded+=1
        def compute(i,kind):
            nonlocal calls
            assert calls<CALL_BUDGET
            r=infer(i,grounded);calls+=1
            work.append({"kind":kind,"id":i,**r})
            return r
        for n,i in enumerate(stream):
            service=time.perf_counter()
            if i in cache:
                hits+=1;r=cache.pop(i)
                if i in spec_keys:spec_keys.remove(i);used+=1
                put(i,r,False);hit=True
            else:
                r=compute(i,"demand");put(i,r,False);hit=False
            service_s=time.perf_counter()-service
            rows.append({"id":i,"category":questions[i][0],"question":questions[i][1],"raw":r["raw"],
                         "answer_hash":digest(r["output_ids"]),"cache_hit":hit,"service_s":service_s})
            # No lookahead: only current observed request. Reserve one call for every remaining request.
            target=p.observe(i) if predict else None
            remaining=len(stream)-n-1
            if target is not None and 0<=target<len(questions) and remaining and target not in cache and calls+remaining<CALL_BUDGET:
                predictions+=1
                put(target,compute(target,"speculative"),True)
        discarded+=len(spec_keys)
        assert predictions==used+discarded
        # Score only after all inference/prediction has completed. No answer key in model or predictor.
        for row in rows:row["correct"]=normalized(row["raw"])==normalized(gold[row["id"]])
        return {"arm":name,"requests":len(rows),"exact":sum(x["correct"] for x in rows),
                "calls":calls,"max_generation_calls":CALL_BUDGET,"max_output_tokens_per_call":LIMIT,
                "actual_input_tokens":sum(x["prompt_tokens"] for x in work),"actual_output_tokens":sum(x["output_tokens"] for x in work),
                "cache_hits":hits,"speculative_calls":predictions,"speculative_used":used,"speculative_discarded":discarded,
                "total_cpu_s":time.process_time()-cpu,"total_wall_s":time.perf_counter()-wall,
                "median_service_s":statistics.median(x["service_s"] for x in rows),
                "rows":rows,"work":work}
    # Fixed reproducible schedules, known pool only. Predictors have no access to future sequence.
    rng=random.Random(62026)
    streams={"pattern":list(range(16))+list(range(8)),
             "random":[rng.randrange(16) for _ in range(REQUESTS)]}
    runs=[]
    for family,stream in streams.items():
        order=arms[:];random.Random(600+len(runs)).shuffle(order)
        for name,g,p in order:
            report=trial(name,g,p,stream);report["family"]=family;runs.append(report)
            save(out/"runs.json",runs)
            print("JANUS_TACHYON_R1 "+json.dumps({k:v for k,v in report.items() if k not in ("rows","work")},ensure_ascii=False),flush=True)
    paired=[]
    for family in streams:
        group={x["arm"]:x for x in runs if x["family"]==family}
        for a1,a2 in (("A","C"),("B","D")):
            x,y=group[a1],group[a2]
            paired.append({"family":family,"baseline":a1,"tachyon":a2,"identical_answer_tokens":sum(r["answer_hash"]==s["answer_hash"] for r,s in zip(x["rows"],y["rows"])),
                "exact_before":x["exact"],"exact_after":y["exact"],"cpu_before":x["total_cpu_s"],"cpu_after":y["total_cpu_s"],
                "wall_before":x["total_wall_s"],"wall_after":y["total_wall_s"]})
    lineage.check_model(md,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
    verdict={"paired":paired,"fact_source":facts,"predictor_commit":TACHYON,"predictor_file_sha256":hashlib.sha256(predpath.read_bytes()).hexdigest(),
             "source_voice_unchanged":True,"budget":"equal max calls and per-call generation cap, actual tokens/CPU may differ",
             "scope":"closed question pool, two synthetic request orders, one seed, exact short-answer score, no idle scheduling; service excludes prefetch; total wall and CPU include all prefetch",
             "native_aura":False,"native_i0":False,"external_snap":False,"superintelligence_claim":False,"production_promoted":False}
    save(out/"verdict.json",verdict);print("JANUS_TACHYON_R1_PAIRED "+json.dumps(paired),flush=True)
if __name__=="__main__":main()
