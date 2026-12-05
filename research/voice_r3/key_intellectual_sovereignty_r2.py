"""Native G2 skill acquisition with a local teaching oracle and offline transfer exam.
Prior external retrieval evidence motivates the skill; not admitted as training data."""
import copy,hashlib,json,random,socket,time
from pathlib import Path
import torch
from peft.utils import get_peft_model_state_dict,set_peft_model_state_dict
from gear_score_r34_immunity import dataset,digest,SYS
NAME="protected_r21"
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
    raw=Path("key-history-source/key-history/metabolism/47562749657-r25-1b.json").read_bytes()
    assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()=="fd56fec5c143d50a365fa87557c2a290d96d2dbb"
    receipt=json.loads(raw);assert receipt["training_admitted"] is False and receipt["result"]["unique_top1_correct"]==6 and receipt["local_baseline"]["unique_top1_correct"]==2
    # Only synthetic authored examples, no provider data used in loss.
    train=cases("train",8,201,["Mira","Nora","Eli","Tom","Ira","Max","Ada","Leo"],["red","green","blue","white","black","orange"])
    test=cases("test",8,202,["June","Paul","Rose","Omar","Finn","Luna","Ruth","Ivan"],["gold","silver","pink","brown","violet","gray"])
    prior_test=test
    test=cases("fresh",8,2106,["Zara","Hugo","Liam","Esme","Cleo","Drew","Inez","Jude"],["teal","navy","cream","amber","plum","coral"])
    old_train,_,old,replay=dataset()
    replay=old_train+replay
    assert not {x["prompt"] for x in replay+train}&{x["prompt"] for x in prior_test+test+old}
    prior=json.loads(Path("prior-registry/data/JANUS-KEY-R2-INTELLECTUAL-SOVEREIGNTY-RESULT-RAW.json").read_text())
    assert prior["lost"]==["old-sem-2-0","old-sem-8-0","old-sem-15-0"] and not prior["research_gate"]
    arxiv=json.loads(Path("prior-registry/data/JANUS-KEY-ARXIV-SCIENTIFIC-METABOLISM-R1-RAW-RECEIPT.json").read_text())
    assert len(arxiv["new_metadata"])==5 and all(not x["training_admitted"] for x in arxiv["new_metadata"])
    assert not {x["prompt"] for x in train+replay}&{x["prompt"] for x in test+old}
    manifest={"train":train,"test":test,"retention":old,"replay":replay,"prior_test":prior_test,"steps":36,"seed":2201,"ewc_lambda":10.0,"fisher_examples":len(replay),"resource_receipts":[prior["receipt_sha256"],arxiv["receipt_sha256"],receipt["receipt_sha256"]],"external_receipt":receipt["receipt_sha256"],"external_training_admitted":False}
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
            seq=model.generate(x,attention_mask=torch.ones_like(x),max_new_tokens=16 if r.get("kind")=="old_voice" else 4,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
        tokens=seq[0,x.shape[1]:].tolist();reply=tk.decode(tokens,skip_special_tokens=True,clean_up_tokenization_spaces=False)
        correct=reply.strip().casefold()==r["gold"].casefold() if r.get("kind")=="old_voice" else reply.strip()==r["gold"]
        z={"id":r["id"],"group":r.get("group"),"face":face,"assisted":assisted,"reply":reply,"tokens":tokens,"correct":correct,"cpu_seconds":time.process_time()-t,"input_sha":digest(x[0].tolist())}
        event("ANSWER",z);return z
    def evaluate(face,rows,assisted=False):return [infer(face,r,assisted) for r in rows]
    def score(rows):
        groups={g:[r for r in rows if r["group"]==g] for g in {r["group"] for r in rows if r["group"]}}
        return {"correct":sum(r["correct"] for r in rows),"total":len(rows),"robust":sum(len(v)==3 and all(r["correct"] for r in v) for v in groups.values()),"groups":len(groups),"cpu_seconds":sum(r["cpu_seconds"] for r in rows)}
    before=evaluate("general",test);reg0=evaluate("general",prior_test);ret0=evaluate("general",old);assisted=evaluate("general",test,True)
    event("BASELINE",{"offline":score(before),"local_oracle_assisted":score(assisted),"retention":score(ret0)})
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
    order=list(range(len(train)));random.Random(2201).shuffle(order)
    replay_order=list(range(len(replay)));random.Random(2202).shuffle(replay_order)
    model.train()
    for i in range(36):
        r=train[order[i%len(order)]];anchor=replay[replay_order[i%len(replay)]]
        opt.zero_grad(set_to_none=True);ce=loss(r);(ce*.4).backward();re=loss(anchor);(re*.6).backward()
        penalty=sum((f*(p-a).square()).sum() for p,a,f in zip(params,theta,fisher));(5.0*penalty).backward()
        assert torch.isfinite(ce) and torch.isfinite(re)
        torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True);opt.step()
        event("UPDATE",{"step":i+1,"train":r["id"],"replay":anchor["id"],"ce":float(ce.detach()),"replay_ce":float(re.detach()),"ewc_penalty":float(penalty.detach())})
    cpu=time.process_time()-t
    # Save and reload separately, no assistance or retrieval during candidate exam.
    model.save_pretrained(str(out/"candidate"),selected_adapters=[NAME],safe_serialization=True)
    trained=face_hash(NAME);model.load_adapter(str(out/"candidate"/NAME),adapter_name="offline_reload",is_trainable=False)
    assert face_hash("offline_reload")==trained
    after=evaluate("offline_reload",test);reg1=evaluate("offline_reload",prior_test);ret1=evaluate("offline_reload",old)
    assert [r["id"] for r in ret0]==[r["id"] for r in ret1]
    lost=[a["id"] for a,b in zip(ret0,ret1) if a["correct"] and not b["correct"]]
    assert {n:face_hash(n) for n in expected}==expected and backbone_hash()==backbone
    rollback=evaluate("general",old[-4:]);assert all(a["tokens"]==b["tokens"] for a,b in zip(ret0[-4:],rollback))
    disk=[json.loads(l) for l in (out/"experience.jsonl").read_text().splitlines()];assert disk==events
    for i,e in enumerate(disk):assert e["previous"]==(disk[i-1]["id"] if i else None) and e["id"]==digest({k:v for k,v in e.items() if k!="id"})
    b,a=score(before),score(after)
    report={"schema":"janus.key.protected.resource.assimilation.r21.v1","prior_regression_before":score(reg0),"prior_regression_after":score(reg1),"prior_lost_recovered":[x["id"] for x in ret1 if x["id"] in prior["lost"] and x["correct"]],"fisher_mass":fisher_mass,"fisher_examples":len(replay),"ewc_lambda":10.0,"arxiv_receipt":arxiv["receipt_sha256"],"baseline_offline":b,"baseline_local_oracle_assisted":score(assisted),"candidate_offline_reloaded":a,"retention_before":score(ret0),"retention_after":score(ret1),"lost":lost,"research_gate":a["correct"]>b["correct"] and a["robust"]>b["robust"] and not lost and score(reg1)["correct"]>=score(reg0)["correct"],"training_steps":36,"training_cpu_seconds":cpu,"candidate_hash":trained,"journal_events":len(events),"journal_head":events[-1]["id"],"network_guard":"Python socket guard during exam, not OS isolation","external_receipt":receipt["receipt_sha256"],"external_training_admitted":False,"actual_external_teacher":False,"provider_calls":0,"paid_operations":0,"original_weights_unchanged":True,"rollback_exact":True,"native_autodidact":False,"native_nimb":False,"independent_snap":False,"production_changed":False,"gs_delta":None,"scope":"Actual G2 LoRA EWC + expanded authored replay; historical external receipts motivate method only, not training material. Fresh authored holdout and prior regression set; no independent SNAP, no native organ admission."}
    report["receipt_sha256"]=digest(report)
    (out/"report.json").write_text(json.dumps(report,indent=2));print("KEY_PROTECTED_R21 "+json.dumps(report),flush=True)
