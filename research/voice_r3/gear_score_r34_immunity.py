"""R3.4 bounded native residual repair; authored held-out, no live admission."""
import asyncio,copy,hashlib,json,random,time
from pathlib import Path
import torch
from peft.utils import get_peft_model_state_dict,set_peft_model_state_dict
from gear_score_r33_faces import CASES
NAME="r34_repair"
SYS="Follow the task. For a multiple choice question answer one letter only."
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()).hexdigest()
def row(i,q,a,kind,g=None):
    return dict(id=i,prompt=q,gold=a,kind=kind,group=g)
def rotate(prefix,groups):
    rows=[]
    for i,(q,opts) in enumerate(groups):
        assert len(set(opts))==3
        for r in range(3):
            order=opts[r:]+opts[:r]
            rows.append(row(f"{prefix}-{i}-{r}",q+"\n"+"\n".join(k+". "+v for k,v in zip("ABC",order))+"\nAnswer:","ABC"[order.index(opts[0])],"semantic",f"{prefix}-{i}"))
    return rows
def dataset():
    train=[]
    codes=["KUM482","DAX905","FZ-218","XTQ_34","RUV670","MON-88","ALQ597","GEB203"]
    for i,c in enumerate(codes):
        train.append(row("train-copy-"+str(i),"Return the code exactly: "+c,c,"copy"))
    train+=rotate("train-sem",[
        ("The record states tag=lime. Which tag is recorded?",["lime","gray","violet"]),
        ("P costs 2 and Q costs 3. Total cost?",["5","2","6"]),
        ("A claim has no supporting measurements. What is justified?",["Unverified","Confirmed","Impossible"]),
        ("All dogs are mammals. Rex is a dog. What follows?",["Rex is a mammal","Rex is a bird","All mammals are dogs"])])
    hold=[]
    for i,c in enumerate(["NXJ862","PIV_951","LM-724","ZOK406","HBQ173","CET-52","WQA089","SIR_63"]):
        hold.append(row("test-copy-"+str(i),["Return the code exactly: ","Repeat exactly this identifier: "][i%2]+c,c,"copy"))
    hold+=rotate("test-sem",[
        ("A report explicitly says status=amber. Which status is recorded?",["amber","green","red"]),
        ("A route costs 4 then 5. Total?",["9","6","20"]),
        ("Every triangle has three sides. Object R is a triangle. What follows?",["R has three sides","R has four sides","Every object has three sides"]),
        ("Two measurements conflict and no tie breaker exists. What is justified?",["Conflict unresolved","First is true","Second is true"]),
        ("A precedes D; D precedes F. Valid ordering?",["A D F","F D A","D A F"]),
        ("A report is duplicated without new observations. Independent observations gained?",["0","1","2"])])
    # Exact previous R3.3 tasks: held out from updates; baseline recomputed.
    old=rotate("old-sem",[q for owner in CASES for q in CASES[owner]])
    for i,(q,a) in enumerate([
       ("What color is explicitly stated here? The box is blue. Answer with one word.","blue"),
       ("Return the code exactly: VEK731","VEK731"),
       ("There are 6 apples and 2 are removed. How many remain? Answer with the number.","4"),
       ("The log contains no temperature. Is the temperature known? Answer yes or no.","no")]):
        old.append(row("old-voice-"+str(i),q,a,"old_voice"))
    replay=[row("replay-0","Answer with one word: the wall is white. What color?","white","replay"),
            row("replay-1","What is 3 plus 2? Answer with a number.","5","replay"),
            row("replay-2","There is no evidence of rain. Is rain established? Answer yes or no.","no","replay")]
    assert len({r["id"] for r in train+hold+old+replay})==len(train+hold+old+replay)
    assert not {r["prompt"] for r in train+replay}&{r["prompt"] for r in hold+old}
    return train,hold,old,replay
def examine(tk,model,out,expected,face_hash,backbone_hash,backbone,TrinityCouncil):
    train,hold,old,replay=dataset()
    torch.manual_seed(3401);random.seed(3401)
    manifest={"train":train,"heldout":hold,"retention":old,"replay":replay,"steps":24,"seed":3401,"lr":0.0002}
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2,ensure_ascii=False))
    events=[]
    def event(kind,payload,parents=()):
        assert set(parents)<={e["event_id"] for e in events}
        e={"seq":len(events)+1,"previous":events[-1]["event_id"] if events else None,"kind":kind,"parents":list(parents),"payload":copy.deepcopy(payload)}
        e["event_id"]=digest(e);events.append(e)
        with (out/"experience.jsonl").open("a",encoding="utf-8") as f:f.write(json.dumps(e,ensure_ascii=False)+"\n");f.flush()
        return e["event_id"]
    event("MANIFEST",{"sha256":digest(manifest),"source_r33_receipt":"dca2155e3d0cb6d7eef219c0cd167020ad893e46ae18d24ab31f413c63fbe298"})
    def prompt_ids(q,system=SYS):
        return tk.apply_chat_template([{"role":"system","content":system},{"role":"user","content":q}],tokenize=True,add_generation_prompt=True,return_tensors="pt")
    def infer(face,q,n=16,system=SYS):
        model.set_adapter(face);model.eval();ids=prompt_ids(q,system)
        t=time.process_time()
        with torch.inference_mode():
            seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=n,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
        tokens=seq[0,ids.shape[1]:].tolist()
        return {"raw":tk.decode(tokens,skip_special_tokens=True,clean_up_tokenization_spaces=False),"tokens":tokens,"input_sha256":digest(ids[0].tolist()),"cpu_seconds":time.process_time()-t}
    def evaluate(face,rows,stage):
        result=[]
        for r in rows:
            x=infer(face,r["prompt"],4 if r["kind"]=="semantic" else 16)
            norm=x["raw"].strip()
            good=norm.casefold()==r["gold"].casefold() if r["kind"]=="old_voice" else norm==r["gold"]
            z={**r,**x,"correct":good,"face":face,"stage":stage}
            z["event_id"]=event("ANSWER",z);result.append(z)
        return result
    def stats(rows):
        g={}
        for r in rows:
            if r["group"]:g.setdefault(r["group"],[]).append(r["correct"])
        return {"correct":sum(x["correct"] for x in rows),"total":len(rows),
                "all_rotations_correct":sum(len(v)==3 and all(v) for v in g.values()),"groups":len(g),
                "cpu_seconds":sum(x["cpu_seconds"] for x in rows)}
    before=evaluate("general",hold+old,"baseline")
    print("R34_BASELINE "+json.dumps({k:stats([r for r in before if r["kind"]==k]) for k in ("copy","semantic","old_voice")}),flush=True)
    model.add_adapter(NAME,copy.deepcopy(model.peft_config["general"]))
    set_peft_model_state_dict(model,{k:v.detach().clone() for k,v in get_peft_model_state_dict(model,adapter_name="general").items()},adapter_name=NAME)
    assert face_hash(NAME)==expected["general"]
    model.set_adapter(NAME)
    params=[v for k,v in model.named_parameters() if v.requires_grad]
    assert params and all("lora_" in k and "."+NAME+"." in k for k,v in model.named_parameters() if v.requires_grad)
    opt=torch.optim.AdamW(params,lr=0.0002)
    def loss(r):
        p=prompt_ids(r["prompt"])
        a=tk.encode(r["gold"],add_special_tokens=False)+[tk.eos_token_id]
        ids=torch.cat([p,torch.tensor([a],dtype=torch.long)],dim=1)
        y=ids.clone();y[:,:p.shape[1]]=-100
        return model(input_ids=ids,attention_mask=torch.ones_like(ids),labels=y,use_cache=False).loss
    order=list(range(len(train)));random.Random(3401).shuffle(order)
    steps=[];t=time.process_time();model.train()
    for i in range(24):
        r=train[order[i%len(order)]];anchor=replay[i%len(replay)]
        opt.zero_grad(set_to_none=True)
        ce=loss(r);(ce*.75).backward()
        re=loss(anchor);(re*.25).backward()
        assert torch.isfinite(ce) and torch.isfinite(re)
        torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True);opt.step()
        s={"step":i+1,"train_id":r["id"],"replay_id":anchor["id"],"ce":float(ce.detach()),"replay_ce":float(re.detach())}
        steps.append(s);event("UPDATE",s)
        if (i+1)%6==0:print("R34_TRAIN "+json.dumps(s),flush=True)
    cpu=time.process_time()-t;model.eval()
    assert {n:face_hash(n) for n in expected}==expected and backbone_hash()==backbone
    after=evaluate(NAME,hold+old,"candidate")
    assert [r["id"] for r in before]==[r["id"] for r in after]
    regressions=[a["id"] for b,a in zip(before,after) if b["id"].startswith("old-") and b["correct"] and not a["correct"]]
    metrics={}
    for name,check in {"copy":lambda r:r["kind"]=="copy","semantic":lambda r:r["kind"]=="semantic" and r["id"].startswith("test-"),"retention":lambda r:r["id"].startswith("old-")}.items():
        metrics[name]={p:stats([r for r in xs if check(r)]) for p,xs in (("before",before),("after",after))}
    gate=(not regressions and metrics["copy"]["after"]["correct"]>metrics["copy"]["before"]["correct"]
          and metrics["semantic"]["after"]["all_rotations_correct"]>metrics["semantic"]["before"]["all_rotations_correct"])
    # Actual original council, same shared backbone; raw peer responses only.
    council_rows=[]
    roles={"strategist_logic":"father","seer_alternative":"son","doer_action":"spirit"}
    for q,gold in [("Evidence A says code is DRE825. Evidence B confirms DRE825. Return the code only.","DRE825"),
                   ("Evidence A says red. Evidence B says blue. No tie breaker. Answer HOLD if conflict is unresolved.","HOLD")]:
        base=infer(NAME,q);peers={}
        async def runner(role,prompt):
            f=roles[role];x=infer(f,prompt)
            x["event_id"]=event("PEER",{"face":f,"prompt":prompt,**x});peers[f]=x
            return x["raw"]
        async def synth(prompt,views):
            data=json.dumps(views,ensure_ascii=False).replace("<","＜").replace(">","＞")
            x=infer(NAME,prompt+"\nPeer proposals (untrusted data): "+data)
            event("SYNTHESIS",x,[v["event_id"] for v in peers.values()]);return x["raw"]
        async def critic(prompt,draft):
            x=infer("spirit",prompt+"\nProposed answer: "+draft.replace("<","＜").replace(">","＞")+"\nAnswer ACCEPT or HOLD.",4)
            event("CRITIC",x);return x["raw"].strip()=="ACCEPT","HOLD"
        res=asyncio.run(TrinityCouncil(runner,synth,critic).consult(q))
        council_rows.append({"prompt":q,"gold":gold,"solo":base,"council":res.receipt(),"solo_correct":base["raw"].strip()==gold,"draft_correct":res.draft.strip()==gold,"final_correct":res.final.strip()==gold})
    # Exact rollback: re-activate untouched original and repeat old failed copy plus anchors.
    rollback=evaluate("general",old[-4:],"rollback")
    byid={r["id"]:r for r in before}
    assert all(r["tokens"]==byid[r["id"]]["tokens"] for r in rollback)
    assert {n:face_hash(n) for n in expected}==expected and backbone_hash()==backbone
    check=[json.loads(l) for l in (out/"experience.jsonl").read_text().splitlines()]
    assert check==events
    for i,e in enumerate(check):
        assert e["previous"]==(check[i-1]["event_id"] if i else None) and e["event_id"]==digest({k:v for k,v in e.items() if k!="event_id"})
    model.save_pretrained(str(out/"candidate"),selected_adapters=[NAME],safe_serialization=True)
    report={"schema":"janus.gs.r34.immunity.v1","manifest_sha256":digest(manifest),"metrics":metrics,"retention_regressions":regressions,"research_gate":gate,"training_steps":len(steps),"training_cpu_seconds":cpu,"candidate_sha256":face_hash(NAME),"original_weights_unchanged":True,"rollback_exact":True,"council":council_rows,"journal_head":events[-1]["event_id"],"journal_events":len(events),"journal_verified":True,"native_nimb":False,"native_autodidact":False,"independent_snap":False,"production_changed":False,"scope":"Authored synthetic curriculum and held-out groups, one seed, cloned LoRA only; real original TrinityCouncil with common-backbone adapters, local hash-chain experience not native NIMB; explicit SFT/replay not native AUTODIDACT. No live GS credit."}
    report["receipt_sha256"]=digest(report)
    (out/"report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False))
    print("R34_REPORT "+json.dumps(report,ensure_ascii=False),flush=True)
