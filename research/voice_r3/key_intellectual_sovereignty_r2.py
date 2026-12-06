"""Native G2 skill acquisition with a local teaching oracle and offline transfer exam.
Prior external retrieval evidence motivates the skill; not admitted as training data."""
import copy,hashlib,json,random,socket,time,os
from pathlib import Path
import torch
from peft.utils import get_peft_model_state_dict,set_peft_model_state_dict
from gear_score_r34_immunity import dataset,digest,SYS
NAME="adaptive_r23"
def cases(prefix,n,seed,names,colors):
    rnd=random.Random(seed);rows=[]
    for i in range(n):
        people=rnd.sample(names,3);attrs=rnd.sample(colors,3);target=rnd.randrange(3)
        # Synthetic relation lookup; no third-party content or model outputs.
        q="; ".join(p+" has "+a for p,a in zip(people,attrs))+". Who has "+attrs[target]+"?"
        for rot in range(3):
            opts=people[rot:]+people[:rot];gold="ABC"[opts.index(people[target])]
            rows.append({"id":f"{prefix}-{i}-{rot}","group":f"{prefix}-{i}","prompt":q+"\n"+"\n".join(k+". "+v for k,v in zip("ABC",opts))+"\nAnswer:","gold":gold,"oracle_evidence":people[target]+" has "+attrs[target]})
    return rows
def block(*args,**kwargs):raise RuntimeError("network denied in exam process")
def examine(tk,model,out,expected,face_hash,backbone_hash,backbone):
    variant=os.environ["JANUS_R23_VARIANT"];assert variant in ("ewc_control","adaptive")
    raw=Path("key-history-source/key-history/metabolism/47562749657-r25-1b.json").read_bytes()
    assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()=="fd56fec5c143d50a365fa87557c2a290d96d2dbb"
    receipt=json.loads(raw);assert receipt["training_admitted"] is False and receipt["result"]["unique_top1_correct"]==6 and receipt["local_baseline"]["unique_top1_correct"]==2
    # Only synthetic authored examples, no provider data used in loss.
    train=cases("train",8,201,["Mira","Nora","Eli","Tom","Ira","Max","Ada","Leo"],["red","green","blue","white","black","orange"])
    test=cases("test",8,202,["June","Paul","Rose","Omar","Finn","Luna","Ruth","Ivan"],["gold","silver","pink","brown","violet","gray"])
    prior_test=test
    test=cases("fresh",8,2106,["Zara","Hugo","Liam","Esme","Cleo","Drew","Inez","Jude"],["teal","navy","cream","amber","plum","coral"])
    previous_fresh=test
    test=cases("r22",8,2206,["Anya","Boris","Cora","Dante","Eva","Felix","Gina","Hank"],["ivory","cyan","olive","peach","mint","ruby"])
    prior_r22_test=test
    test=cases("r23",8,2306,["Ariel","Bruno","Celia","Dorian","Enid","Flora","Galen","Helena"],["ochre","indigo","salmon","tan","azure","beige"])
    prior_r22=json.loads(Path("prior-registry/data/JANUS-KEY-R22-SELECTIVE-PLASTICITY-RESULT-RAW.json").read_text())
    assert prior_r22["lost"]==[] and len(prior_r22["previous_fresh_lost"])==3 and not prior_r22["research_gate"]
    prior_r21=json.loads(Path("prior-registry/data/JANUS-KEY-R21-PROTECTED-RESOURCE-ASSIMILATION-RESULT-RAW.json").read_text())
    assert len(prior_r21["lost"])==4 and prior_r21["candidate_offline_reloaded"]["correct"]==15 and not prior_r21["research_gate"]
    old_train,dev_pool,old,replay=dataset()
    dev=dev_pool[:4]+dev_pool[8:14]
    assert len(dev)==10
    assert not {x["prompt"] for x in dev}&{x["prompt"] for x in old_train+replay+train+test+prior_r22_test+previous_fresh+prior_test+old}
    replay=old_train+replay
    assert not {x["prompt"] for x in replay+train}&{x["prompt"] for x in prior_test+previous_fresh+prior_r22_test+test+old}
    prior=json.loads(Path("prior-registry/data/JANUS-KEY-R2-INTELLECTUAL-SOVEREIGNTY-RESULT-RAW.json").read_text())
    assert prior["lost"]==["old-sem-2-0","old-sem-8-0","old-sem-15-0"] and not prior["research_gate"]
    arxiv=json.loads(Path("prior-registry/data/JANUS-KEY-ARXIV-SCIENTIFIC-METABOLISM-R1-RAW-RECEIPT.json").read_text())
    assert len(arxiv["new_metadata"])==5 and all(not x["training_admitted"] for x in arxiv["new_metadata"])
    assert not {x["prompt"] for x in train+replay}&{x["prompt"] for x in test+old}
    manifest={"variant":variant,"prior_r22":prior_r22["receipt_sha256"],"prior_r22_test":prior_r22_test,"development":dev,"block_size":6,"mask_schedule":[0.1,0.2,0.3],"ewc_schedule":[5,10,20],"forecast_rule":"previous block rejected or previous conflict rate >= 0.75","rollback":"restore weights and optimizer if any development-baseline/accepted-correct answer lost","prior_r21":prior_r21["receipt_sha256"],"previous_fresh":previous_fresh,"mask_high_fisher_fraction":0.2,"distill_temperature":2.0,"train":train,"test":test,"retention":old,"replay":replay,"prior_test":prior_test,"steps":36,"seed":2201,"ewc_lambda":10.0,"fisher_examples":len(replay),"resource_receipts":[prior["receipt_sha256"],arxiv["receipt_sha256"],receipt["receipt_sha256"]],"external_receipt":receipt["receipt_sha256"],"external_training_admitted":False}
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2))
    # Deny Python socket connections after all trusted artifacts have been restored.
    socket.socket.connect=block;socket.socket.connect_ex=block;socket.create_connection=block
    try:socket.create_connection(("127.0.0.1",1))
    except RuntimeError:pass
    else:raise AssertionError("network guard")
    events=[]
    def event(kind,payload):
        e={"seq":len(events)+1,"previous":events[-1]["id"] if events else None,"kind":kind,"payload":copy.deepcopy(payload)}
        e["id"]=digest(e);events.append(e)
        with (out/"experience.jsonl").open("a",encoding="utf-8") as f:f.write(json.dumps(e,ensure_ascii=False)+"\n")
    event("MANIFEST",{"sha":digest(manifest)})
    def ids(q):return tk.apply_chat_template([{"role":"system","content":SYS},{"role":"user","content":q}],tokenize=True,add_generation_prompt=True,return_tensors="pt")
    def infer(face,r,assisted=False):
        model.set_adapter(face);model.eval()
        q=r["prompt"]
        if assisted:q="Relevant evidence selected by local symbolic oracle: "+r["oracle_evidence"]+"\n"+q
        x=ids(q);t=time.process_time()
        with torch.inference_mode():
            seq=model.generate(x,attention_mask=torch.ones_like(x),max_new_tokens=16 if r.get("kind") in ("old_voice","copy") else 4,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
        tokens=seq[0,x.shape[1]:].tolist();reply=tk.decode(tokens,skip_special_tokens=True,clean_up_tokenization_spaces=False)
        correct=reply.strip().casefold()==r["gold"].casefold() if r.get("kind")=="old_voice" else reply.strip()==r["gold"]
        z={"id":r["id"],"group":r.get("group"),"face":face,"assisted":assisted,"reply":reply,"tokens":tokens,"correct":correct,"cpu_seconds":time.process_time()-t,"input_sha":digest(x[0].tolist())}
        event("ANSWER",z);return z
    def evaluate(face,rows,assisted=False):return [infer(face,r,assisted) for r in rows]
    def score(rows):
        groups={g:[r for r in rows if r["group"]==g] for g in {r["group"] for r in rows if r["group"]}}
        return {"correct":sum(r["correct"] for r in rows),"total":len(rows),"robust":sum(len(v)==3 and all(r["correct"] for r in v) for v in groups.values()),"groups":len(groups),"cpu_seconds":sum(r["cpu_seconds"] for r in rows)}
    before=evaluate("general",test);reg0=evaluate("general",prior_test);fresh0=evaluate("general",previous_fresh);ret0=evaluate("general",old);r220=evaluate("general",prior_r22_test);dev0=evaluate("general",dev);assisted=evaluate("general",test,True)
    event("BASELINE",{"offline":score(before),"local_oracle_assisted":score(assisted),"retention":score(ret0)})
    def sequence(r):
        p=ids(r["prompt"]);a=tk.encode(r["gold"],add_special_tokens=False)+[tk.eos_token_id]
        z=torch.cat([p,torch.tensor([a],dtype=torch.long)],dim=1);y=z.clone();y[:,:p.shape[1]]=-100
        return z,y,p.shape[1]
    teacher={}
    if variant=="adaptive":
        model.set_adapter("general");model.eval()
        with torch.no_grad():
            for anchor in replay:
                z,y,n=sequence(anchor)
                logits=model(input_ids=z,attention_mask=torch.ones_like(z),use_cache=False).logits[0,n-1:-1].float()
                teacher[anchor["id"]]=torch.softmax(logits/2.0,dim=-1).cpu().clone()
    if variant=="adaptive":
        assert all(not torch.is_inference(t) and not t.requires_grad for t in teacher.values())
        probe=torch.zeros_like(next(iter(teacher.values())),requires_grad=True)
        torch.nn.functional.kl_div(torch.log_softmax(probe,dim=-1),next(iter(teacher.values())),reduction="batchmean").backward()
        assert probe.grad is not None and torch.isfinite(probe.grad).all()
    torch.manual_seed(2201);model.add_adapter(NAME,copy.deepcopy(model.peft_config["general"]))
    set_peft_model_state_dict(model,{k:v.detach().clone() for k,v in get_peft_model_state_dict(model,adapter_name="general").items()},adapter_name=NAME)
    assert face_hash(NAME)==expected["general"];model.set_adapter(NAME)
    params=[v for k,v in model.named_parameters() if v.requires_grad]
    assert params and all("lora_" in k and "."+NAME+"." in k for k,v in model.named_parameters() if v.requires_grad)
    opt=torch.optim.AdamW(params,lr=0.0002)
    def loss(r):
        p=ids(r["prompt"]);a=tk.encode(r["gold"],add_special_tokens=False)+[tk.eos_token_id]
        z=torch.cat([p,torch.tensor([a],dtype=torch.long)],dim=1);y=z.clone();y[:,:p.shape[1]]=-100
        return model(input_ids=z,attention_mask=torch.ones_like(z),labels=y,use_cache=False).loss
    theta=[p.detach().clone() for p in params]
    fisher=[torch.zeros_like(p) for p in params]
    model.eval();t=time.process_time()
    for anchor in replay:
        opt.zero_grad(set_to_none=True)
        loss(anchor).backward()
        for p,f in zip(params,fisher):
            if p.grad is not None:f.add_(p.grad.detach().square()/len(replay))
    opt.zero_grad(set_to_none=True)
    fisher_mass=sum(float(f.sum()) for f in fisher)
    assert fisher_mass>0 and all(torch.isfinite(f).all() for f in fisher)
    event("FISHER",{"examples":len(replay),"mass":fisher_mass,"lambda":10.0})
    def mask_at(fraction):
        result=[]
        for f in fisher:
            flat=f.flatten()
            k=max(1,int(flat.numel()*fraction))
            mask=torch.ones_like(flat,dtype=torch.bool)
            # Single deterministic ranking makes masks nested even at ties.
            mask[torch.argsort(flat,descending=True,stable=True)[:k]]=False
            result.append(mask.reshape_as(f))
        return result
    mask_bank={k:mask_at(k) for k in (.1,.2,.3)} if variant=="adaptive" else {}
    permanent=mask_bank.get(.1,[])
    level=1
    fractions=(.1,.2,.3);lambdas=(5.,10.,20.)
    masks=mask_bank.get(.2,[])
    guard={r["id"] for r in dev0 if r["correct"]}
    assert guard, "development control must have at least one correct baseline"
    block_history=[];accepted_updates=0;rejected_updates=0
    def gradients(loss_value,retain=False):
        return [g.detach() if g is not None else torch.zeros_like(p) for p,g in zip(params,torch.autograd.grad(loss_value,params,allow_unused=True,retain_graph=retain))]
    order=list(range(len(train)));random.Random(2201).shuffle(order)
    replay_order=list(range(len(replay)));random.Random(2202).shuffle(replay_order)
    model.train()
    conflicts=0; projected=0; cosine_history=[]; forecast=[]
    for i in range(36):
        if i%6==0:
            # Commit prediction before the next proposed block.
            risk=bool(block_history and (block_history[-1]["regression"] or block_history[-1]["conflict_rate"]>=.75))
            if variant=="adaptive":
                if block_history:level=min(2,level+1) if risk else max(0,level-1)
                masks=mask_bank[fractions[level]]
                saved=[p.detach().clone() for p in params];saved_opt=copy.deepcopy(opt.state_dict())
            block_conflicts=conflicts
            event("BLOCK_PLAN",{"block":i//6+1,"predicted_dev_regression":risk,"level":level if variant=="adaptive" else None,"ewc_lambda":lambdas[level] if variant=="adaptive" else 10.,"mask_fraction":fractions[level] if variant=="adaptive" else 0.,"guard_ids":sorted(guard)})
        r=train[order[i%len(order)]];anchor=replay[replay_order[i%len(replay)]]
        opt.zero_grad(set_to_none=True);ce=loss(r)
        penalty=sum((f*(p-a).square()).sum() for p,a,f in zip(params,theta,fisher))
        kl=None; cosine=None; scale=None
        if variant=="ewc_control":
            re=loss(anchor);(ce*.4+re*.6+5.0*penalty).backward()
        else:
            z,y,n=sequence(anchor)
            o=model(input_ids=z,attention_mask=torch.ones_like(z),labels=y,use_cache=False)
            re=o.loss
            logits=o.logits[0,n-1:-1].float()
            kl=torch.nn.functional.kl_div(torch.log_softmax(logits/2.0,dim=-1),teacher[anchor["id"]],reduction="batchmean")*4.0
            gn=gradients(ce)
            gp=gradients(.6*re+.3*kl+(.5*lambdas[level])*penalty)
            gn=[g*m for g,m in zip(gn,masks)];gp=[g*m for g,m in zip(gp,masks)]
            dot=sum(float((a*b).sum()) for a,b in zip(gn,gp))
            pn=sum(float(b.square().sum()) for b in gp);nn=sum(float(a.square().sum()) for a in gn)
            cosine=dot/max((pn*nn)**.5,1e-12)
            pred=bool(cosine_history and sum(cosine_history[-5:])/len(cosine_history[-5:])<0)
            if cosine_history:forecast.append({"predicted_conflict":pred,"actual_conflict":dot<0})
            cosine_history.append(cosine)
            if dot<0:
                conflicts+=1
                if pn>1e-12:
                    gn=[a-(dot/pn)*b for a,b in zip(gn,gp)];projected+=1
            # Adaptive intensity uses only observed training conflict, never heldout.
            scale=(.55,.35,.15)[level] * (.6 if dot<0 else 1.)
            for p,a,b in zip(params,gn,gp):p.grad=scale*a+b
        assert torch.isfinite(ce) and torch.isfinite(re)
        # Temporarily masked parameters stay at their pre-update value, including AdamW decay.
        step_saved=[p.detach().clone() for p in params] if variant=="adaptive" else []
        torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True);opt.step()
        if variant=="adaptive":
            with torch.no_grad():
                for p,a,m in zip(params,step_saved,masks):p.copy_(torch.where(m,p,a))
            assert all(torch.equal(p[~m],a[~m]) for p,a,m in zip(params,step_saved,masks))
        event("UPDATE",{"step":i+1,"train":r["id"],"replay":anchor["id"],"ce":float(ce.detach()),"replay_ce":float(re.detach()),"ewc_penalty":float(penalty.detach()),"distill_kl":None if kl is None else float(kl.detach()),"gradient_cosine":cosine,"new_loss_scale":scale})
        if i%6==5:
            observed=evaluate(NAME,dev)
            correct={r["id"] for r in observed if r["correct"]}
            losses=sorted(guard-correct)
            reg=bool(losses)
            rec={"block":i//6+1,"predicted":risk,"regression":reg,"lost_dev":losses,"conflict_rate":(conflicts-block_conflicts)/6,"accepted":variant!="adaptive" or not reg}
            if variant=="adaptive" and reg:
                with torch.no_grad():
                    for p,a in zip(params,saved):p.copy_(a)
                opt.load_state_dict(saved_opt)
                assert all(torch.equal(p,a) for p,a in zip(params,saved))
                rejected_updates+=6
            else:
                accepted_updates+=6
                if variant=="adaptive":guard|=correct
            block_history.append(rec);event("BLOCK_RESULT",rec)
            model.set_adapter(NAME);model.train()
    if variant=="adaptive":
        assert all(torch.equal(p[~m],a[~m]) for p,a,m in zip(params,theta,permanent))
    cpu=time.process_time()-t
    assert accepted_updates+rejected_updates==36
    # Save and reload separately, no assistance or retrieval during candidate exam.
    model.save_pretrained(str(out/"candidate"),selected_adapters=[NAME],safe_serialization=True)
    trained=face_hash(NAME);model.load_adapter(str(out/"candidate"/NAME),adapter_name="offline_reload",is_trainable=False)
    assert face_hash("offline_reload")==trained
    after=evaluate("offline_reload",test);reg1=evaluate("offline_reload",prior_test);fresh1=evaluate("offline_reload",previous_fresh);r221=evaluate("offline_reload",prior_r22_test);ret1=evaluate("offline_reload",old)
    assert [r["id"] for r in ret0]==[r["id"] for r in ret1]
    lost=[a["id"] for a,b in zip(ret0,ret1) if a["correct"] and not b["correct"]]
    assert {n:face_hash(n) for n in expected}==expected and backbone_hash()==backbone
    rollback=evaluate("general",old[-4:]);assert all(a["tokens"]==b["tokens"] for a,b in zip(ret0[-4:],rollback))
    disk=[json.loads(l) for l in (out/"experience.jsonl").read_text().splitlines()];assert disk==events
    for i,e in enumerate(disk):assert e["previous"]==(disk[i-1]["id"] if i else None) and e["id"]==digest({k:v for k,v in e.items() if k!="id"})
    b,a=score(before),score(after)
    report={"schema":"janus.key.adaptive.plasticity.r23.v1","prior_r22_receipt":prior_r22["receipt_sha256"],"r22_before":score(r220),"r22_after":score(r221),"r22_lost":[a["id"] for a,b in zip(r220,r221) if a["correct"] and not b["correct"]],"development_baseline":score(dev0),"block_history":block_history,"accepted_updates":accepted_updates,"rejected_updates":rejected_updates,"dev_forecast_correct":sum(x["predicted"]==x["regression"] for x in block_history[1:]),"dev_forecast_total":len(block_history)-1,"dev_forecast_majority":max(sum(x["regression"] for x in block_history[1:]),sum(not x["regression"] for x in block_history[1:])),"variant":variant,"previous_fresh_before":score(fresh0),"previous_fresh_after":score(fresh1),"previous_fresh_lost":[a["id"] for a,b in zip(fresh0,fresh1) if a["correct"] and not b["correct"]],"prior_r21_receipt":prior_r21["receipt_sha256"],"prior_r21_lost_recovered":[x["id"] for x in ret1 if x["id"] in prior_r21["lost"] and x["correct"]],"gradient_conflicts":conflicts,"projected_conflicts":projected,"forecast_total":len(forecast),"forecast_correct":sum(x["predicted_conflict"]==x["actual_conflict"] for x in forecast),"forecast_majority_negative":sum(x["actual_conflict"] for x in forecast),"frozen_parameters_exact":variant=="adaptive","prior_regression_before":score(reg0),"prior_regression_after":score(reg1),"prior_lost_recovered":[x["id"] for x in ret1 if x["id"] in prior["lost"] and x["correct"]],"fisher_mass":fisher_mass,"fisher_examples":len(replay),"ewc_lambda":10.0,"arxiv_receipt":arxiv["receipt_sha256"],"baseline_offline":b,"baseline_local_oracle_assisted":score(assisted),"candidate_offline_reloaded":a,"retention_before":score(ret0),"retention_after":score(ret1),"lost":lost,"research_gate":a["correct"]>b["correct"] and a["robust"]>b["robust"] and not lost and not any(a["correct"] and not b["correct"] for a,b in zip(reg0,reg1)) and not any(a["correct"] and not b["correct"] for a,b in zip(fresh0,fresh1)) and not any(a["correct"] and not b["correct"] for a,b in zip(r220,r221)) and score(fresh1)["correct"]>=15 and score(r221)["correct"]>=17,"training_steps":36,"training_cpu_seconds":cpu,"candidate_hash":trained,"journal_events":len(events),"journal_head":events[-1]["id"],"network_guard":"Python socket guard during exam, not OS isolation","external_receipt":receipt["receipt_sha256"],"external_training_admitted":False,"actual_external_teacher":False,"provider_calls":0,"paid_operations":0,"original_weights_unchanged":True,"rollback_exact":True,"native_autodidact":False,"native_nimb":False,"independent_snap":False,"production_changed":False,"gs_delta":None,"scope":"Actual G2 LoRA, 36 proposed updates, same examples; adaptive branch uses gradient projection, dynamic nested masks, local distillation, block-level development regression forecast and transactional rollback of weights/optimizer. Development labels are used for guard, never loss; heldout remains separate. Unequal accepted steps and compute; no independent SNAP or native organs."}
    report["receipt_sha256"]=digest(report)
    (out/"report.json").write_text(json.dumps(report,indent=2));print("KEY_ADAPTIVE_R23 "+json.dumps(report),flush=True)
