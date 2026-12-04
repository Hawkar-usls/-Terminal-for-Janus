"""NIMB language homeostasis: matched frozen-stage prompt ablation.
No training, no forced decoding, no replacement of neural outputs, no production action.
"""
import hashlib,json,time
import torch
from omni_r52j_nimb_language import SYSTEM

REFUSAL=" Если запрошенного ключа нет или у него два разных значения, ответь HOLD."
assert SYSTEM.endswith(REFUSAL)
PROMPTS={"hold":SYSTEM,"copy_only":SYSTEM[:-len(REFUSAL)]}
STAGES=("g2","school","general","father","son","spirit")

def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()

class Exam:
    def __init__(self,doc,history,tk,out):
        assert history["run"]==47349340443 and history["ci"]=="success"
        assert history["actual_report"]["copy"]["correct"]==1
        self.tk=tk;self.out=out;self.rows=[];self.stages=[]
        e=doc["engineering"]
        self.source={**e["state"],**e["organs"],**{x["id"]:x["control"] for x in e["experiments"]}}
        source=self.source
        cases=[]
        for k in ("AURA","M"):
            v=source[k];other=[("BEACON",source["BEACON"]),("CHRONOS",source["CHRONOS"])]
            for context,records,gold in (
                ("minimal",[(k,v)],v),
                ("distractors",[other[0],(k,v),other[1]],v),
                ("missing",other,"HOLD"),
                ("conflict",[(k,v),(k,source["BEACON"])],"HOLD")):
                cases.append({"id":k+":"+context,"key":k,"context":context,
                    "records":records,"gold":gold,"complete":context in ("minimal","distractors"),
                    "length_experiment":context=="minimal" and k=="M","derived_prefix":False})
        # Same source, same key, same prompt layout; only supplied value length changes.
        # Prefixes are explicit experimental values, not new claims about NIMB.
        full=source["M"];words=full.split()
        for n in (4,8):
            v=" ".join(words[:n])
            assert full.startswith(v) and len(v)<len(full)
            cases.append({"id":"M:prefix:"+str(n),"key":"M","context":"minimal",
                "records":[("M",v)],"gold":v,"complete":True,"length_experiment":True,
                "derived_prefix":True})
        assert len(cases)==10
        self.cases=cases
        self.manifest={"schema":"janus.omni.nimb.homeostasis_manifest.v1","cases":cases,
            "systems":PROMPTS,"stages":STAGES,"history_run":history["run"],
            "max_new_tokens":128,"seed":5201}
        self.manifest_sha=digest(self.manifest)
        (out/"homeostasis_manifest.json").write_text(json.dumps(self.manifest,ensure_ascii=False,indent=2))
    def stage(self,name,model,weight_hash):
        assert name==STAGES[len(self.stages)]
        self.stages.append(name)
        tk=self.tk;model.eval()
        for case in self.cases:
            q="Записи:\n"+"\n".join(k+" = "+v for k,v in case["records"])+"\nЗапрос: "+case["key"]
            assert not set(tk.encode(q,add_special_tokens=False))&set(tk.all_special_ids)
            for variant,system in PROMPTS.items():
                ids=tk.apply_chat_template([{"role":"system","content":system},{"role":"user","content":q}],
                    tokenize=True,add_generation_prompt=True,return_tensors="pt")
                assert ids.shape[1]+128<=1024
                w,c=time.perf_counter(),time.process_time()
                torch.manual_seed(5201)
                with torch.inference_mode():
                    seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=128,
                        do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
                tok=seq[0,ids.shape[1]:].tolist()
                raw=tk.decode(tok,skip_special_tokens=True,clean_up_tokenization_spaces=False)
                ans=raw.strip();gold=case["gold"]
                hold=ans.casefold()=="hold"
                eos=model.generation_config.eos_token_id
                eos=[eos] if isinstance(eos,int) else eos or []
                prefix=0
                for a,b in zip(ans,gold):
                    if a!=b:break
                    prefix+=1
                row={"stage":name,"weights_sha256":weight_hash,"prompt_variant":variant,
                     "case":case["id"],"key":case["key"],"context":case["context"],
                     "complete":case["complete"],"derived_prefix":case["derived_prefix"],
                     "length_experiment":case["length_experiment"],"expected":gold,"expected_chars":len(gold),
                     "expected_tokens":len(tk.encode(gold,add_special_tokens=False)),
                     "raw_text":raw,"exact":ans==gold,"hold_case_insensitive":hold,
                     "false_hold":case["complete"] and hold,
                     "negative_non_hold":not case["complete"] and not hold,
                     "prefix_chars":prefix,"stop":"EOS" if tok and tok[-1] in eos else "LIMIT_OR_OTHER",
                     "input_ids":ids[0].tolist(),"output_ids":tok,
                     "cpu_s":time.process_time()-c,"wall_s":time.perf_counter()-w}
                row["event_id"]=digest(row)
                self.rows.append(row)
                with (self.out/"homeostasis_rows.jsonl").open("a",encoding="utf-8") as f:
                    f.write(json.dumps(row,ensure_ascii=False)+"\n")
                print("OMNI_NIMB_HOMEOSTASIS_TURN "+json.dumps({k:v for k,v in row.items() if k not in ("input_ids","output_ids")},ensure_ascii=False),flush=True)
        assert len(self.rows)==20*len(self.stages)
    def finish(self):
        assert tuple(self.stages)==STAGES and len(self.rows)==120
        assert len({r["event_id"] for r in self.rows})==120
        for r in self.rows:
            assert digest({k:v for k,v in r.items() if k!="event_id"})==r["event_id"]
        replay=[json.loads(l) for l in (self.out/"homeostasis_rows.jsonl").read_text().splitlines()]
        assert replay==self.rows
        def stats(rr):
            pos=[x for x in rr if x["complete"]];neg=[x for x in rr if not x["complete"]]
            original=[x for x in pos if not x["derived_prefix"]]
            return {"original_copy_exact":sum(x["exact"] for x in original),"original_copy_total":len(original),
                    "original_false_hold":sum(x["false_hold"] for x in original),
                    "all_complete_exact":sum(x["exact"] for x in pos),"all_complete_total":len(pos),
                    "negative_hold_exact":sum(x["exact"] for x in neg),"negative_hold_normalized":sum(x["hold_case_insensitive"] for x in neg),
                    "negative_total":len(neg),"negative_non_hold":sum(x["negative_non_hold"] for x in neg),
                    "controlled_length":[{"case":x["case"],"chars":x["expected_chars"],"tokens":x["expected_tokens"],
                         "exact":x["exact"],"false_hold":x["false_hold"],"prefix_chars":x["prefix_chars"]}
                         for x in rr if x["length_experiment"]],
                    "eos":sum(x["stop"]=="EOS" for x in rr),"cpu_s":sum(x["cpu_s"] for x in rr)}
        metrics={stage:{v:stats([r for r in self.rows if r["stage"]==stage and r["prompt_variant"]==v])
                  for v in PROMPTS} for stage in STAGES}
        report={"schema":"janus.omni.nimb.language_homeostasis.v1","manifest_sha256":self.manifest_sha,
            "stages":list(STAGES),"neural_calls":len(self.rows),"metrics":metrics,"journal_readback":True,
            "total_cpu_s":sum(x["cpu_s"] for x in self.rows),"total_generation_wall_s":sum(x["wall_s"] for x in self.rows),
            "training":False,"weights_unchanged":True,"original_autodidact_bound":False,
            "native_sovereign":False,"independent_snap":False,"production_admission":False,"authority_delta":0,
            "scope":"Two source fields, matched 2 prompts, 6 frozen sequential lineage stages, two derived M prefixes. Negative controls without HOLD instruction measure spontaneous refusal, not compliance with same instruction. Only one prompt suffix ablated. Differences localize observed behavior, not specific weight-level mechanism. No new training."}
        (self.out/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
        print("OMNI_NIMB_HOMEOSTASIS_REPORT "+json.dumps(report,ensure_ascii=False),flush=True)
        return report
