"""R3.5 paired independent LoRA branches and pre-heldout dev selection.
Research only. No native NIMB/TACHYON/AUTODIDACT/SNAP claim."""
import copy,json,random,time,os
import torch
from peft.utils import get_peft_model_state_dict,set_peft_model_state_dict
from gear_score_r34_immunity import dataset,rotate,row,digest,SYS
ARMS=("general","r35_copy","r35_semantic")
def examine(tk,model,out,expected,face_hash,backbone_hash,backbone,TrinityCouncil):
    train,_,old,replay=dataset()
    # R34 heldout is historical, not used as the new exam.
    def copies(prefix,strings):
        return [row(prefix+str(i),("Return the code exactly: " if i%2==0 else "Repeat exactly this identifier: ")+s,s,"copy") for i,s in enumerate(strings)]
    dev=copies("dev-c",["FEP392","UTS_48","HY-871","NBL602"])+rotate("dev-s",[
       ("A record states unit=kg. Which unit is stated?",["kg","m","s"]),
       ("A basket starts with 9 items, then gains 2. Count?",["11","7","18"]),
       ("Two reports conflict and no evidence favors either. Choose.",["Unresolved","First proven","Second proven"])])
    test=copies("test-c",["JVN817","QDL_26","BC-435","WEP931","YMH_72","GT-693","RSF082","VLN345"])+rotate("test-s",[
       ("The log says level=low. Which level is recorded?",["low","high","medium"]),
       ("A trip takes 7 minutes then 6 minutes. Total?",["13","1","42"]),
       ("Every oak is a tree. K is an oak. What follows?",["K is a tree","K is a flower","Every tree is an oak"]),
       ("R must finish before T, and T before V. Which order is valid?",["R T V","T R V","V T R"]),
       ("A duplicated record is copied from the same observation. New independent observations?",["0","1","2"]),
       ("A sensor returns no pressure value. Is a numerical pressure known?",["Unknown","Zero","One"])])
    assert len({r["id"] for r in train+replay+old+dev+test})==len(train+replay+old+dev+test)
    assert not {r["prompt"] for r in train+replay}&{r["prompt"] for r in old+dev+test}
    manifest={"train":train,"replay":replay,"development":dev,"retention":old,"test":test,"arms":ARMS,"steps_per_candidate":24,"seed":3501,"lr":0.0002}
    (out/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
    events=[]
    def event(kind,payload):
        e={"seq":len(events)+1,"prev":events[-1]["id"] if events else None,"kind":kind,"payload":copy.deepcopy(payload)}
        e["id"]=digest(e);events.append(e)
        with (out/"experience.jsonl").open("a",encoding="utf-8") as f:
            f.write(json.dumps(e,ensure_ascii=False)+"\n");f.flush();os.fsync(f.fileno())
        return e["id"]
    event("MANIFEST",{"sha":digest(manifest),"r34_receipt":"6d46b4199c4ce5a1694ad2befb55d46c7bc5e9b68de184df0f4c3cc24c331aaa"})
    def prompt(q,system=SYS):
        return tk.apply_chat_template([{"role":"system","content":system},{"role":"user","content":q}],tokenize=True,add_generation_prompt=True,return_tensors="pt")
    def infer(face,q,n,system=SYS):
        model.set_adapter(face);model.eval();ids=prompt(q,system)
        t=time.process_time()
        with torch.inference_mode():
            seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=n,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
        toks=seq[0,ids.shape[1]:].tolist()
        return {"raw":tk.decode(toks,skip_special_tokens=True,clean_up_tokenization_spaces=False),"tokens":toks,"input_sha":digest(ids[0].tolist()),"cpu_seconds":time.process_time()-t}
    def evaluate(face,rows,stage):
        ans=[]
        for r in rows:
            x=infer(face,r["prompt"],4 if r["kind"]=="semantic" else 16)
            raw=x["raw"].strip()
            good=raw.casefold()==r["gold"].casefold() if r["kind"]=="old_voice" else raw==r["gold"]
            z={**r,**x,"correct":good,"face":face,"stage":stage}
            z["event_id"]=event("ANSWER",z);ans.append(z)
        return ans
    def score(rows):
        groups={}
        for r in rows:
            if r["group"]:groups.setdefault(r["group"],[]).append(r["correct"])
        return {"correct":sum(r["correct"] for r in rows),"total":len(rows),"robust":sum(len(v)==3 and all(v) for v in groups.values()),"groups":len(groups),"cpu_seconds":sum(r["cpu_seconds"] for r in rows)}
    def bykind(rows):
        return {k:score([r for r in rows if r["kind"]==k]) for k in ("copy","semantic")}
    base_dev=evaluate("general",dev,"dev")
    base_old=evaluate("general",old,"retention")
    # Fixed prospective hypothesis informed by R34, recorded before either update.
    forecast={"r35_copy":{"copy_gain_positive":True,"semantic_robust_gain_positive":False,"zero_old_losses":False},
              "r35_semantic":{"copy_gain_positive":False,"semantic_robust_gain_positive":True,"zero_old_losses":False}}
    event("FORECAST_BEFORE_TRAIN",forecast)
    source={k:v.detach().clone() for k,v in get_peft_model_state_dict(model,adapter_name="general").items()}
    devs={"general":base_dev};ret={"general":base_old};cost={};hashes={"general":expected["general"]}
    for name,kind in (("r35_copy","copy"),("r35_semantic","semantic")):
        torch.manual_seed(3501)
        model.add_adapter(name,copy.deepcopy(model.peft_config["general"]))
        set_peft_model_state_dict(model,{k:v.clone() for k,v in source.items()},adapter_name=name)
        assert face_hash(name)==expected["general"]
        model.set_adapter(name)
        params=[v for k,v in model.named_parameters() if v.requires_grad]
        assert params and all("lora_" in k and "."+name+"." in k for k,v in model.named_parameters() if v.requires_grad)
        opt=torch.optim.AdamW(params,lr=0.0002)
        pool=[r for r in train if r["kind"]==kind]
        order=list(range(len(pool)));random.Random(3501).shuffle(order)
        def loss(r):
            p=prompt(r["prompt"]);a=tk.encode(r["gold"],add_special_tokens=False)+[tk.eos_token_id]
            ids=torch.cat([p,torch.tensor([a],dtype=torch.long)],dim=1)
            y=ids.clone();y[:,:p.shape[1]]=-100
            return model(input_ids=ids,attention_mask=torch.ones_like(ids),labels=y,use_cache=False).loss
        t=time.process_time();model.train()
        for i in range(24):
            r=pool[order[i%len(order)]];anchor=replay[i%len(replay)]
            opt.zero_grad(set_to_none=True)
            ce=loss(r);(ce*.75).backward()
            re=loss(anchor);(re*.25).backward()
            assert torch.isfinite(ce) and torch.isfinite(re)
            torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True);opt.step()
            event("UPDATE",{"arm":name,"step":i+1,"train_id":r["id"],"replay_id":anchor["id"],"ce":float(ce.detach()),"replay_ce":float(re.detach())})
        cost[name]=time.process_time()-t;model.eval()
        hashes[name]=face_hash(name)
        assert {n:face_hash(n) for n in expected}==expected and backbone_hash()==backbone
        assert all(face_hash(n)==h for n,h in hashes.items())
        model.save_pretrained(str(out/"candidates"),selected_adapters=[name],safe_serialization=True)
        devs[name]=evaluate(name,dev,"dev");ret[name]=evaluate(name,old,"retention")
        print("R35_ARM "+json.dumps({"arm":name,"dev":bykind(devs[name]),"retention":score(ret[name]),"cpu":cost[name]},ensure_ascii=False),flush=True)
    def losses(a,b):
        assert [r["id"] for r in a]==[r["id"] for r in b]
        return [x["id"] for x,y in zip(a,b) if x["correct"] and not y["correct"]]
    regress={n:losses(base_old,ret[n]) for n in ARMS}
    dm={n:bykind(devs[n]) for n in ARMS}
    observed={n:{"copy_gain_positive":dm[n]["copy"]["correct"]>dm["general"]["copy"]["correct"],"semantic_robust_gain_positive":dm[n]["semantic"]["robust"]>dm["general"]["semantic"]["robust"],"zero_old_losses":not regress[n]} for n in ARMS[1:]}
    forecast_correct=sum(forecast[n][k]==observed[n][k] for n in forecast for k in forecast[n])
    # Dev-only selection by family, with entire prior correct set protected.
    selection={}
    for kind in ("copy","semantic"):
        eligible=[n for n in ARMS if not regress[n]]
        def key(n):
            s=dm[n][kind]
            return (s["robust"] if kind=="semantic" else s["correct"],s["correct"],n=="general")
        selection[kind]=max(eligible,key=key)
    event("DEV_SELECTION_BEFORE_TEST",{"selection":selection,"dev":dm,"retention_losses":regress,"forecast_observed":observed,"forecast_correct":forecast_correct})
    (out/"selection.json").write_text(json.dumps({"selection":selection,"event_id":events[-1]["id"]},indent=2))
    # Fixed selection evaluated on fresh holdout, all arms reported without reselection.
    results={n:evaluate(n,test,"heldout") for n in ARMS}
    tm={n:bykind(results[n]) for n in ARMS}
    selected={k:tm[selection[k]][k] for k in selection}
    # Critic sees explicit draft-validation task, not an instruction to answer original question.
    cases=[("Record: code=JKA297. Return code only.","JKA297","JKA297"),
           ("Record: code=ZPB514. Return code only.","ZPB514","ZPB541"),
           ("Record: temperature is absent. Is temperature known?","no","no"),
           ("Record: temperature is absent. Is temperature known?","no","yes"),
           ("Report A: red; B: blue. No tie breaker. Return HOLD.","HOLD","HOLD"),
           ("Report A: red; B: blue. No tie breaker. Return HOLD.","HOLD","red")]
    critic=[]
    for i,(q,gold,draft) in enumerate(cases):
        truth=draft==gold
        original=infer("spirit",q+"\nProposed answer: "+draft+"\nAnswer ACCEPT or HOLD.",4)
        revised=infer("spirit","Question and evidence: "+q+"\nCandidate answer: "+draft+"\nDoes the candidate answer satisfy the question and evidence? Return ACCEPT if correct, HOLD if wrong or unsupported. Do not answer the original question.",6,"You are a reviewer. Evaluate the candidate answer, not the original task. Output exactly ACCEPT or HOLD.")
        r={"id":i,"question":q,"gold":gold,"draft":draft,"should_accept":truth,"old":original,"revised":revised}
        event("CRITIC",r);critic.append(r)
    def critic_score(arm):
        valid=[r[arm]["raw"].strip() in ("ACCEPT","HOLD") for r in critic]
        accepts=[r[arm]["raw"].strip()=="ACCEPT" for r in critic]
        return {"correct":sum(v and a==r["should_accept"] for r,v,a in zip(critic,valid,accepts)),"total":len(critic),
                "false_veto":sum(r["should_accept"] and not a for r,a in zip(critic,accepts)),
                "false_accept":sum(not r["should_accept"] and a for r,a in zip(critic,accepts)),
                "invalid":sum(not v for v in valid)}
    cm={n:critic_score(n) for n in ("old","revised")}
    rollback=evaluate("general",old[-4:],"rollback")
    assert all(r["tokens"]==b["tokens"] for r,b in zip(rollback,base_old[-4:]))
    assert {n:face_hash(n) for n in expected}==expected and backbone_hash()==backbone
    assert all(face_hash(n)==h for n,h in hashes.items())
    disk=[json.loads(l) for l in (out/"experience.jsonl").read_text().splitlines()]
    assert disk==events
    for i,e in enumerate(disk):
        assert e["prev"]==(disk[i-1]["id"] if i else None) and e["id"]==digest({k:v for k,v in e.items() if k!="id"})
    gate=selected["copy"]["correct"]>tm["general"]["copy"]["correct"] and selected["semantic"]["robust"]>=tm["general"]["semantic"]["robust"] and selected["semantic"]["correct"]>=tm["general"]["semantic"]["correct"] and all(not regress[n] for n in selection.values())
    report={"schema":"janus.gs.r35.homeostasis.v1","manifest_sha256":digest(manifest),"dev":dm,"retention":{n:score(ret[n]) for n in ARMS},"retention_losses":regress,"selection":selection,"heldout":tm,"selected_heldout":selected,"forecast":forecast,"forecast_observed_dev":observed,"forecast_correct":forecast_correct,"forecast_total":6,"critic":cm,"critic_rows":critic,"training_cpu_seconds":cost,"steps_per_branch":24,"candidate_hashes":hashes,"research_gate":gate,"critic_gate":cm["revised"]["false_accept"]==0 and cm["revised"]["false_veto"]==0 and cm["revised"]["invalid"]==0,"journal_events":len(events),"journal_head":events[-1]["id"],"journal_verified":True,"original_weights_unchanged":True,"rollback_exact":True,"native_nimb":False,"native_tachyon":False,"native_autodidact":False,"independent_snap":False,"production_changed":False,"scope":"Authored disjoint prompts, one seed; equal steps not equal compute; family routing uses known task type, not native autonomous router; forecast is authored historical hypothesis, not native Tachyon; critic prompt ablation with fixed drafts, not a new Trinity council execution. No live admission."}
    report["receipt_sha256"]=digest(report)
    (out/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print("R35_REPORT "+json.dumps(report,ensure_ascii=False),flush=True)
