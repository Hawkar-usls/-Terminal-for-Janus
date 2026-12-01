"""R2 controlled neural review allocation + original TACHYON scheduling.
All review arms have equal call and generation-token ceilings; actual costs measured.
Closed task pool, deterministic synthetic task families; no external independence claim.
"""
import argparse, hashlib, importlib.util, json, math, random, re, statistics, subprocess, time
from pathlib import Path
import torch
from peft import PeftModel
from grounded_g2 import CODE, STATE
from tools import essence_v46_oracle_descendant as base
from tools import essence_v48_recurrent_state as lineage
TACHYON="4ec27dd529b2be16dec245da26d16c0c627f78ef"
N=16
REVIEWS=8
LIMIT=32
def pin(path,rev):
    assert subprocess.check_output(["git","-C",str(path),"rev-parse","HEAD"],text=True).strip()==rev
def sha(x):
    return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
def make_tasks(seed):
    r=random.Random(seed);rows=[]
    def add(group,q,answer,kind="integer"):
        rows.append({"group":group,"q":q,"gold":str(answer),"kind":kind})
    for i in range(4):
        a,b,c=r.randint(3,19),r.randint(2,8),r.randint(1,15)
        add("arithmetic",f"Вычисли ({a} + {b}) * {c} - {b}.", (a+b)*c-b)
        # Truth labels and surface names vary across cases.
        entail=bool(r.randrange(2));x,y,z=("К","М","Р") if i%2==0 else ("Л","Т","С")
        q=(f"Все {x} входят в {y}. Все {y} входят в {z}. Следует ли, что все {x} входят в {z}?" if entail
           else f"Все {x} входят в {y}. Некоторые {y} входят в {z}. Обязательно ли все {x} входят в {z}?")
        add("logic",q,"да" if entail else "нет","boolean")
        k=r.randint(3,7);m=r.randint(2,5)
        add("python",f"Python: print(sum(i*{m} for i in range({k})))",m*k*(k-1)//2)
        voltage,current=r.randint(2,8)*r.randint(2,6),r.randint(2,5)
        # Integer physics answer, explicit units in question.
        resistance=r.randint(2,9);voltage=current*resistance
        add("physics",f"Ток {current} А, напряжение {voltage} В. Найди сопротивление в омах.",resistance)
    assert len(rows)==N
    return rows
def parse(raw,kind):
    s=raw.strip().casefold().rstrip(".!?").strip()
    if kind=="integer" and re.fullmatch(r"[+-]?\d{1,10}",s):return str(int(s))
    if kind=="boolean" and s in ("да","нет"):return s
    return None
def review_selection(rows,mode):
    if mode=="fixed":return [r["id"] for r in rows[::2]][:REVIEWS]
    return [r["id"] for r in sorted(rows,key=lambda r:(r["parsed"] is not None,r["confidence"],r["id"]))[:REVIEWS]]
def control():
    tasks=make_tasks(9301)
    assert len(tasks)==16 and all(parse(r["gold"],r["kind"])==r["gold"] for r in tasks)
    assert parse("5 или 7","integer") is None and parse("да.","boolean")=="да"
    a=[{"id":i,"parsed":None if i%2 else "1","confidence":i/16} for i in range(16)]
    assert len(set(review_selection(a,"fixed")))==8
    assert all(i%2 for i in review_selection(a,"adaptive"))
def main():
    control()
    p=argparse.ArgumentParser()
    for k in ("brain","model","tachyon","out"):p.add_argument("--"+k,required=True)
    a=p.parse_args()
    for path,rev in ((a.brain,CODE),(a.model,STATE),(a.tachyon,TACHYON)):pin(path,rev)
    out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    path=Path(a.tachyon)/"research/tachyon/chronos_native_r20.py"
    spec=importlib.util.spec_from_file_location("tachyon_r20",path)
    t=importlib.util.module_from_spec(spec);spec.loader.exec_module(t)
    assert t.prefix_contract()==24
    md=Path(a.model)/"models/gen0002";lineage.check_model(md,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
    tk,b=base.tokenizer_and_base({});model=PeftModel.from_pretrained(b,str(md),is_trainable=False).to("cpu").eval()
    torch.set_num_threads(4);model.config.use_cache=True
    specials=set(tk.all_special_ids)
    def infer(task,previous=None):
        kind=task["kind"];q=task["q"]
        system="Реши задачу. Ответь только одним "+("целым числом." if kind=="integer" else "словом: да или нет.")
        prompt=q if previous is None else q+"\nПредыдущий ответ (не эталон): "+json.dumps(previous,ensure_ascii=False)+"\nРеши самостоятельно заново, проверь вычисление или логический вывод. Верни только ответ."
        msgs=[{"role":"system","content":system},{"role":"user","content":prompt}]
        ids=tk.apply_chat_template(msgs,tokenize=True,add_generation_prompt=True,return_tensors="pt")
        cpu=time.process_time();wall=time.perf_counter()
        with torch.inference_mode():
            g=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=LIMIT,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True,return_dict_in_generate=True,output_scores=True)
        toks=g.sequences[0,ids.shape[1]:].tolist()
        lp=[float(s[0].float().log_softmax(-1)[token]) for s,token in zip(g.scores,toks) if token not in specials]
        raw=tk.decode(toks,skip_special_tokens=True,clean_up_tokenization_spaces=False)
        return {"raw":raw,"parsed":parse(raw,kind),"confidence":math.exp(sum(lp)/len(lp)) if lp else 0.,
                "tokens":toks,"input_tokens":int(ids.shape[1]),"output_tokens":len(toks),"cpu_s":time.process_time()-cpu,"wall_s":time.perf_counter()-wall}
    def trial(tasks,stream,mode,predict):
        # Gold excluded from every inference input and allocation policy.
        public=[{k:v for k,v in x.items() if k!="gold"} for x in tasks]
        pending={};observed=set();first=[];work=[];reviewed=[];prefetch=used=0
        pred=t.Predictor("symbiosis")
        cpu=time.process_time();wall=time.perf_counter()
        def calc(i,stage,previous=None):
            r=infer(public[i],previous);work.append({"id":i,"stage":stage,**r});return r
        for i in stream:
            start=time.perf_counter()
            if i in pending:r=pending.pop(i);used+=1
            else:r=calc(i,"first_demand")
            first.append({"id":i,**r,"service_s":time.perf_counter()-start})
            observed.add(i)
            target=pred.observe(i) if predict else None
            # No future order, answer key, or arrival gap available; bounded pending pool.
            if target is not None and 0<=target<N and target not in observed and target not in pending and len(pending)<4:
                pending[target]=calc(target,"first_speculative");prefetch+=1
        assert not pending and prefetch==used and len(work)==N
        selected=review_selection(first,mode)
        assert len(selected)==REVIEWS and len(set(selected))==REVIEWS
        by_id={r["id"]:r for r in first}
        for i in selected:
            r=calc(i,"review",by_id[i]["raw"]);reviewed.append({"id":i,**r})
        rev={r["id"]:r for r in reviewed}
        results=[]
        for x in first:
            i=x["id"];y=rev.get(i);final=y if y is not None and y["parsed"] is not None else x
            gold=tasks[i]["gold"]
            results.append({"id":i,"group":tasks[i]["group"],"question":tasks[i]["q"],"expected":gold,
                            "first":x["raw"],"review":y["raw"] if y else None,"final":final["raw"],
                            "first_correct":x["parsed"]==gold,"final_correct":final["parsed"]==gold})
        assert len(work)==N+REVIEWS
        return {"mode":mode,"predict":predict,"first_exact":sum(r["first_correct"] for r in results),
                "final_exact":sum(r["final_correct"] for r in results),"corrected":sum(not r["first_correct"] and r["final_correct"] for r in results),
                "regressed":sum(r["first_correct"] and not r["final_correct"] for r in results),
                "n":N,"calls":len(work),"review_calls":REVIEWS,"per_call_output_cap":LIMIT,
                "input_tokens":sum(r["input_tokens"] for r in work),"output_tokens":sum(r["output_tokens"] for r in work),
                "total_cpu_s":time.process_time()-cpu,"total_wall_s":time.perf_counter()-wall,"median_first_service_s":statistics.median(x["service_s"] for x in first),
                "prefetch":prefetch,"prefetch_used":used,"selection":selected,"first_hash":sha([(r["id"],r["tokens"]) for r in first]),
                "results":results,"work":work}
    rows=[]
    for seed,family in ((9301,"ordered"),(9302,"shuffled")):
        tasks=make_tasks(seed);stream=list(range(N))
        if family=="shuffled":random.Random(seed+1).shuffle(stream)
        arms=[("fixed",False),("adaptive",False),("adaptive",True)]
        random.Random(seed+2).shuffle(arms)
        for mode,predict in arms:
            r=trial(tasks,stream,mode,predict);r.update(seed=seed,family=family);rows.append(r)
            save(out/"r2_runs.json",rows)
            print("JANUS_TACHYON_R2 "+json.dumps({k:v for k,v in r.items() if k not in ("results","work")}),flush=True)
    comparisons=[]
    for family in ("ordered","shuffled"):
        fixed,adaptive,tach=[next(r for r in rows if r["family"]==family and r["mode"]==m and r["predict"]==p) for m,p in (("fixed",False),("adaptive",False),("adaptive",True))]
        comparisons.append({"family":family,"same_first_tokens":fixed["first_hash"]==adaptive["first_hash"]==tach["first_hash"],
            "same_adaptive_selection":adaptive["selection"]==tach["selection"],"fixed_exact":fixed["final_exact"],
            "adaptive_exact":adaptive["final_exact"],"tachyon_exact":tach["final_exact"],
            "adaptive_cpu_s":adaptive["total_cpu_s"],"tachyon_cpu_s":tach["total_cpu_s"],
            "adaptive_wall_s":adaptive["total_wall_s"],"tachyon_wall_s":tach["total_wall_s"]})
    lineage.check_model(md,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
    verdict={"comparisons":comparisons,"scope":"two synthetic task sets, 16 unique tasks each, exact typed scoring, equal call and output cap not identical FLOPs; review batch after first-pass completion; known pool and one permutation per family; no real idle time",
        "native_aura":False,"native_i0":False,"external_snap":False,"production_promoted":False,"source_model_unchanged":True,"predictor_commit":TACHYON}
    save(out/"r2_verdict.json",verdict)
    print("JANUS_TACHYON_R2_PAIRED "+json.dumps(verdict),flush=True)
if __name__=="__main__":main()
