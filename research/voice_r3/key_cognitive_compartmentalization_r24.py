"""R2.4 compartmentalized native G2: pinned specialists, isolated acquisition, frozen routing.
No external inference, no production authority. Authored calibration and holdout."""
import copy,hashlib,json,random,socket,time,zipfile
from pathlib import Path
from collections import Counter
import torch
from peft.utils import get_peft_model_state_dict,set_peft_model_state_dict
from gear_score_r34_immunity import dataset,digest,SYS
from key_intellectual_sovereignty_r2 import cases,block
PINS={
 "ewc":(15958059191,"77aaa3cdb8aebd5ffdb59b9d5b47f1e8d08ed5c19aec39aa107d9f97378677aa","1d95371c9c15fd101f9ec527068cbd25891bc0225bf4c78dcce4d3e3cc068969"),
 "selective":(15960512797,"6da465c70b39fe46109931355f8374fa5400b5c1c3d841ebc992218e7eb1cc1f","e30acfb4d0b28689c9f01e28e5a05c93b2147fdbb7d84729a65d262ee6ca4976"),
 "adaptive":(15975930837,"14cea29a9c737aa2acfed498e0a56e452c9497328fee838cfd8c025f9c4842b3","69421d6dd6a2d90cbba2dfdc7512dcf8b4afb19e74430d967c37a7a68cefe8e9")}
def sha(raw):return hashlib.sha256(raw).hexdigest()
def family(prompt):
    # Only observed input text; no task id, answer, dataset origin or post-answer choice.
    if "Who has " in prompt and " has " in prompt and "\nA." in prompt:return "relation"
    if "\nA." in prompt and "\nB." in prompt and "\nC." in prompt:return "other_choice"
    if "exactly" in prompt.lower() or "identifier:" in prompt.lower():return "copy"
    return "open"
def stats(rows):
    groups={}
    for x in rows:
        if x["group"]:groups.setdefault(x["group"],[]).append(x["correct"])
    return {"correct":sum(x["correct"] for x in rows),"total":len(rows),"robust":sum(len(v)==3 and all(v) for v in groups.values()),"groups":len(groups),"cpu_seconds":sum(x["cpu_seconds"] for x in rows)}
def lost(a,b):
    assert [x["id"] for x in a]==[x["id"] for x in b]
    return [x["id"] for x,y in zip(a,b) if x["correct"] and not y["correct"]]
def examine(tk,model,out,expected,face_hash,backbone_hash,backbone):
    prior=json.loads(Path("prior-registry/data/JANUS-KEY-R23-ADAPTIVE-PLASTICITY-HOMEOSTASIS-RESULT.json").read_text())
    assert prior["adaptive"]["candidate_hash"]==PINS["adaptive"][2] and prior["control"]["candidate_hash"]==PINS["ewc"][2]
    restored=out/"specialists";restored.mkdir()
    events=[]
    def event(kind,payload):
        e={"seq":len(events)+1,"previous":events[-1]["id"] if events else None,"kind":kind,"payload":copy.deepcopy(payload)}
        e["id"]=digest(e);events.append(e)
        with (out/"experience.jsonl").open("a",encoding="utf-8") as f:f.write(json.dumps(e,ensure_ascii=False)+"\n");f.flush()
    frozen=dict(expected)
    for name,(aid,zsha,whash) in PINS.items():
        raw=Path(name+".zip").read_bytes();assert len(raw)<5_000_000 and sha(raw)==zsha
        dest=restored/name;dest.mkdir()
        with zipfile.ZipFile(Path(name+".zip")) as z:
            reports=[n for n in z.namelist() if n=="report.json" or n.endswith("/report.json")]
            assert len(reports)==1 and json.loads(z.read(reports[0]))["candidate_hash"]==whash
            for file in ("adapter_config.json","adapter_model.safetensors"):
                hits=[n for n in z.namelist() if n.endswith("/"+file)]
                assert len(hits)==1 and z.getinfo(hits[0]).file_size<5_000_000
                (dest/file).write_bytes(z.read(hits[0]))
        model.load_adapter(str(dest),adapter_name=name,is_trainable=False)
        assert face_hash(name)==whash;frozen[name]=whash
        event("RESTORE",{"name":name,"artifact":aid,"zip_sha256":zsha,"weights_sha256":whash})
    socket.socket.connect=block;socket.socket.connect_ex=block;socket.create_connection=block
    try:socket.create_connection(("127.0.0.1",1))
    except RuntimeError:pass
    else:raise AssertionError("network guard")
    train=cases("r24-train",8,2401,["Abe","Bess","Cy","Dee","Em","Fay","Gus","Hal"],["pink","white","red","blue","yellow","black"])
    cal=cases("r24-cal",8,2402,["Ivy","Jake","Kate","Lou","Moe","Ned","Opal","Pia"],["gold","jade","rust","lilac","aqua","wine"])
    fresh=cases("r24-new",8,2403,["Quin","Rae","Seth","Tess","Uma","Vic","Wren","Xena"],["bronze","copper","lime","pearl","mauve","sienna"])
    _,dev,old,_=dataset()
    cal+=dev
    history=cases("test",8,202,["June","Paul","Rose","Omar","Finn","Luna","Ruth","Ivan"],["gold","silver","pink","brown","violet","gray"])
    history+=cases("fresh",8,2106,["Zara","Hugo","Liam","Esme","Cleo","Drew","Inez","Jude"],["teal","navy","cream","amber","plum","coral"])
    history+=cases("r22",8,2206,["Anya","Boris","Cora","Dante","Eva","Felix","Gina","Hank"],["ivory","cyan","olive","peach","mint","ruby"])
    history+=cases("r23",8,2306,["Ariel","Bruno","Celia","Dorian","Enid","Flora","Galen","Helena"],["ochre","indigo","salmon","tan","azure","beige"])
    exam=fresh+history+old
    assert len(exam)==172 and len(cal)==50 and len(train)==24
    assert len({x["id"] for x in train+cal+exam})==len(train+cal+exam)
    assert not {x["prompt"] for x in train+cal}&{x["prompt"] for x in exam}
    assert not {x["prompt"] for x in train}&{x["prompt"] for x in cal}
    manifest={"schema":"janus.key.compartment.r24.manifest.v1","train":train,"calibration":cal,"fresh":fresh,"prior":history,"retention":old,"steps":24,"seed":2401,"source_pins":PINS,"routing_rule":"family from prompt; specialist must improve calibration correct count, no core correct losses within family; tie by fewer tokens then name; unknown -> core","r23_receipts":[prior["adaptive"]["receipt_sha256"],prior["control"]["receipt_sha256"]]}
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2));event("MANIFEST",{"sha":digest(manifest)})
    def ids(q):return tk.apply_chat_template([{"role":"system","content":SYS},{"role":"user","content":q}],tokenize=True,add_generation_prompt=True,return_tensors="pt")
    # PLASTIC CORTEX: new independent clone of GENERAL, all prior adapters protected.
    name="plastic"
    torch.manual_seed(2401);model.add_adapter(name,copy.deepcopy(model.peft_config["general"]))
    set_peft_model_state_dict(model,{k:v.detach().clone() for k,v in get_peft_model_state_dict(model,adapter_name="general").items()},adapter_name=name)
    assert face_hash(name)==expected["general"];model.set_adapter(name)
    params=[v for k,v in model.named_parameters() if v.requires_grad]
    assert params and all("lora_" in k and "."+name+"." in k for k,v in model.named_parameters() if v.requires_grad)
    opt=torch.optim.AdamW(params,lr=0.0002);model.train()
    order=list(range(len(train)));random.Random(2401).shuffle(order);t=time.process_time()
    for i,j in enumerate(order):
        r=train[j];p=ids(r["prompt"]);a=tk.encode(r["gold"],add_special_tokens=False)+[tk.eos_token_id]
        z=torch.cat([p,torch.tensor([a],dtype=torch.long)],dim=1);y=z.clone();y[:,:p.shape[1]]=-100
        opt.zero_grad(set_to_none=True);ce=model(input_ids=z,attention_mask=torch.ones_like(z),labels=y,use_cache=False).loss
        assert torch.isfinite(ce);ce.backward();torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True);opt.step()
        event("UPDATE",{"step":i+1,"id":r["id"],"ce":float(ce.detach())})
    training_cpu=time.process_time()-t
    def verify_frozen(stage):
        actual={n:face_hash(n) for n in frozen};bh=backbone_hash()
        mismatch={n:{"expected":frozen[n],"actual":actual[n]} for n in frozen if actual[n]!=frozen[n]}
        print("KEY_R24_INTEGRITY "+json.dumps({"stage":stage,"mismatch":mismatch,"backbone_match":bh==backbone}),flush=True)
        assert not mismatch and bh==backbone, (stage,mismatch,bh)
    verify_frozen("after_training_before_reload")
    candidate=out/"plastic_saved";model.save_pretrained(str(candidate),selected_adapters=[name],safe_serialization=True)
    ph=face_hash(name);assert ph!=expected["general"]
    # PEFT state export can match adapter-name substrings. Names must be disjoint.
    names=list(frozen)+[name,"cortex_restored"]
    assert not any(a in b for a in names for b in names if a!=b)
    model.load_adapter(str(candidate/name),adapter_name="cortex_restored",is_trainable=False)
    assert face_hash("cortex_restored")==ph
    frozen["cortex_restored"]=ph;frozen["plastic"]=ph
    verify_frozen("after_reload")
    faces=["general","ewc","selective","adaptive","cortex_restored"]
    def infer(face,r,stage):
        t=time.process_time();model.set_adapter(face);model.requires_grad_(False);model.eval()
        q=r["prompt"];x=ids(q)
        with torch.inference_mode():
            seq=model.generate(x,attention_mask=torch.ones_like(x),max_new_tokens=4 if "\nA." in q else 16,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
        tokens=seq[0,x.shape[1]:].tolist();reply=tk.decode(tokens,skip_special_tokens=True,clean_up_tokenization_spaces=False)
        ok=reply.strip().casefold()==r["gold"].casefold() if r.get("kind")=="old_voice" else reply.strip()==r["gold"]
        row={"id":r["id"],"group":r.get("group"),"family":family(q),"face":face,"stage":stage,"reply":reply,"tokens":tokens,"correct":ok,"cpu_seconds":time.process_time()-t}
        event("ANSWER",row);return row
    cal_results={face:[infer(face,r,"calibration") for r in cal] for face in faces}
    routes={};audit={}
    for kind in sorted({family(r["prompt"]) for r in cal}):
        subsets={f:[x for x in cal_results[f] if x["family"]==kind] for f in faces}
        base=subsets["general"]
        choices=[f for f in faces[1:] if stats(subsets[f])["correct"]>stats(base)["correct"] and not lost(base,subsets[f])]
        choice=min(choices,key=lambda f:(-stats(subsets[f])["correct"],sum(len(x["tokens"]) for x in subsets[f]),f)) if choices else "general"
        routes[kind]=choice
        audit[kind]={f:{"correct":stats(subsets[f])["correct"],"total":len(base),"lost_core":lost(base,subsets[f])} for f in faces}
    route_doc={"routes":routes,"calibration":audit,"default":"general","manifest_sha256":digest(manifest)}
    (out/"routing.json").write_text(json.dumps(route_doc,indent=2));route_hash=digest(route_doc);event("ROUTER_FROZEN",{"sha":route_hash,"routes":routes})
    # Actual single adapter choice before generation. No candidate answers or gold available to selector.
    routed=[]
    for r in exam:
        t=time.process_time();choice=routes.get(family(r["prompt"]),"general")
        event("ROUTE",{"id":r["id"],"prompt_sha256":digest(r["prompt"]),"selected":choice,"policy":route_hash,"routing_cpu_seconds":time.process_time()-t})
        routed.append(infer(choice,r,"routed_exam"))
    # Only now run all fixed controls; oracle is an explicitly unattainable diagnostic upper bound.
    fixed={face:[infer(face,r,"fixed_exam") for r in exam] for face in faces}
    for i,r in enumerate(routed):assert r["tokens"]==fixed[r["face"]][i]["tokens"]
    def summarize(rows):return {"all":stats(rows),"fresh":stats(rows[:24]),"prior":stats(rows[24:120]),"retention":stats(rows[120:]),"lost_core":lost(fixed["general"],rows)}
    result={f:summarize(v) for f,v in fixed.items()};result["routed"]=summarize(routed)
    oracle=sum(any(fixed[f][i]["correct"] for f in faces) for i in range(len(exam)))
    verify_frozen("after_exam")
    disk=[json.loads(l) for l in (out/"experience.jsonl").read_text().splitlines()];assert disk==events
    for i,e in enumerate(disk):assert e["previous"]==(disk[i-1]["id"] if i else None) and e["id"]==digest({k:v for k,v in e.items() if k!="id"})
    s=result["routed"];g=result["general"]
    report={"schema":"janus.key.cognitive.compartmentalization.r24.v1","results":result,"routes":routes,"routing_sha256":route_hash,"calibration":audit,"route_counts":dict(Counter(x["face"] for x in routed)),"oracle_upper_bound":oracle,"exam_total":len(exam),"routed_model_calls":len(routed),"exhaustive_control_calls":len(exam)*len(faces),"route_cpu_seconds":sum(e["payload"]["routing_cpu_seconds"] for e in events if e["kind"]=="ROUTE"),"protected_weights_exact":True,"original_and_prior_hashes":frozen,"new_adapter_hash":ph,"new_training_steps":24,"new_training_cpu_seconds":training_cpu,"journal_events":len(events),"journal_head":events[-1]["id"],"research_gate":not s["lost_core"] and s["all"]["correct"]>g["all"]["correct"] and s["fresh"]["correct"]>g["fresh"]["correct"],"beats_best_fixed":s["all"]["correct"]>max(result[f]["all"]["correct"] for f in faces),"production_changed":False,"native_aura":False,"native_tachyon":False,"native_nimb":False,"native_autodidact":False,"independent_snap":False,"external_provider_calls":0,"paid_api_operations":0,"gs_delta":None,"scope":"Frozen text-family router calibrated on 50 authored items, old dev reused explicitly; 172 authored exam items, 24 new. One chosen native adapter per routed answer, all five fixed controls run later. New isolated local LoRA trained 24 steps, prior candidates hash verified. Not general learned routing or independent SNAP."}
    report["receipt_sha256"]=digest(report);(out/"report.json").write_text(json.dumps(report,indent=2));print("KEY_COMPARTMENT_R24 "+json.dumps(report),flush=True)
