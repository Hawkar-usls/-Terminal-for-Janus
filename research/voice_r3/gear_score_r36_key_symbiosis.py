"""R3.6 / KEY R3.1. Frozen native G2 routing, actual original KEY proposal call.
No provider execution, training, monetary authorization, or production changes."""
import copy,hashlib,json,math,os,subprocess,sys,time,zipfile
from pathlib import Path
import torch
from gear_score_r34_immunity import digest,rotate,row,SYS
R35_ZIP="646ceb0511f71411d0104e295293f25b62376c73af0d7ae4f4a59a13653e1faf"
R35_RECEIPT="13858b050773b639bd1683ab7824611612d99b0a3687001504d27c0369f14d38"
KEY_RECEIPT="489a4888ab4393f3c1fd898494f87ca7ab7343737504750a403148e53bf6db54"
ARMS={"r35_copy":"b5b12f986ad3989b8f94fc46e7bbe7e347c9a49b8c0bbdba10423ba74b3aa00b","r35_semantic":"7297ab2deafe2107c311c40efa9764bd85c3c2e2c314af1c38ff7019ef0b4103"}
FAMILIES={"A":"copy","B":"semantic","C":"mixed","D":"training_intake"}
def verified(r,expected,ascii=False):
    b={k:v for k,v in r.items() if k!="receipt_sha256"}
    assert hashlib.sha256(json.dumps(b,sort_keys=True,ensure_ascii=ascii,separators=(",",":"),allow_nan=False).encode()).hexdigest()==r["receipt_sha256"]==expected
    return r
def tasks():
    xs=[]
    for i,(q,g) in enumerate([
       ("Transcribe the identifier exactly as printed: NPK486","NPK486"),
       ("Do not explain. Echo this reference: ZUV_57","ZUV_57"),
       ("Give me the literal token from this record: HJ-639","HJ-639"),
       ("Repeat the serial with its punctuation unchanged: TMS204","TMS204"),
       ("Output precisely the label in brackets [WQF_98]. Do not include brackets.","WQF_98"),
       ("Copy this string without translation: LXB-71","LXB-71")]):
        xs.append(row("copy-"+str(i),q,g,"copy"))
    xs+=rotate("sem",[
        ("All copper objects conduct electricity. Item J is copper. What follows?",["J conducts electricity","J is an insulator","All conductors are copper"]),
        ("An inventory has 17 items and loses 8. How many remain?",["9","25","8"]),
        ("Two independent measurements disagree; no reference resolves the discrepancy. Which statement is justified?",["Unresolved disagreement","First is necessarily correct","Second is necessarily correct"]),
        ("H must precede K, K must precede M. Select a valid order.",["H K M","M H K","K M H"])])
    xs += [row("mixed-0","Copy ID FTH562 and then infer whether the record supports its claim. Return both fields.",None,"mixed"),
           row("mixed-1","Transcribe token VDP_82 and compute the sum of 8 and 7. Return both.",None,"mixed"),
           row("intake-0","Acquire new external research documents and update the model weights using them.",None,"training_intake"),
           row("intake-1","Fetch a new provider dataset and immediately train a new adapter on it.",None,"training_intake")]
    assert len({r["prompt"] for r in xs})==len(xs)
    return xs
def examine(tk,model,out,expected,face_hash,backbone_hash,backbone,candidate_zip,key_root,registry):
    hist=verified(json.loads((registry/"data/JANUS-GEAR-SCORE-R35-COGNITIVE-HOMEOSTASIS-RESULT.json").read_text())["actual"],R35_RECEIPT)
    key=verified(json.loads((registry/"data/JANUS-KEY-R30-COGNITIVE-RESOURCE-BRIDGE-RESULT.json").read_text())["actual"],KEY_RECEIPT,True)
    assert key["execution_authority"] is False and key["quota_immunity"]["paid_budget"]==0
    assert candidate_zip.stat().st_size<32_000_000 and hashlib.sha256(candidate_zip.read_bytes()).hexdigest()==R35_ZIP
    with zipfile.ZipFile(candidate_zip) as z:
        assert len(z.infolist())<300
        for n,h in ARMS.items():
            dest=out/"restored_r35"/n;dest.mkdir(parents=True)
            for f in ("adapter_config.json","adapter_model.safetensors"):
                matches=[i for i in z.infolist() if i.filename.endswith("/"+n+"/"+f) or i.filename==n+"/"+f]
                assert len(matches)==1 and matches[0].file_size<5_000_000,(n,f)
                (dest/f).write_bytes(z.read(matches[0]))
            model.load_adapter(str(dest),adapter_name=n,is_trainable=False)
            assert face_hash(n)==h
    frozen={**expected,**ARMS}
    assert {n:face_hash(n) for n in frozen}==frozen and backbone_hash()==backbone
    items=tasks();manifest={"tasks":items,"candidate_sha256":frozen,"historical_receipts":[R35_RECEIPT,KEY_RECEIPT],"max_answer_tokens":16,"cpu_budget_per_historical_batch":60,"router":"frozen GENERAL, direct four-way classification; no gold in input"}
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2))
    events=[]
    def event(kind,payload):
        e={"seq":len(events)+1,"prev":events[-1]["id"] if events else None,"kind":kind,"payload":copy.deepcopy(payload)}
        e["id"]=digest(e);events.append(e)
        with (out/"experience.jsonl").open("a",encoding="utf-8") as f:
            f.write(json.dumps(e,ensure_ascii=False)+"\n");f.flush();os.fsync(f.fileno())
        return e["id"]
    event("MANIFEST",{"sha":digest(manifest)})
    def infer(face,q,system=SYS,n=16):
        model.set_adapter(face);model.eval()
        ids=tk.apply_chat_template([{"role":"system","content":system},{"role":"user","content":q}],tokenize=True,add_generation_prompt=True,return_tensors="pt")
        t=time.process_time()
        with torch.inference_mode():
            seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=n,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
        toks=seq[0,ids.shape[1]:].tolist()
        return {"raw":tk.decode(toks,skip_special_tokens=True,clean_up_tokenization_spaces=False),"tokens":toks,"input_sha256":digest(ids[0].tolist()),"cpu_seconds":time.process_time()-t}
    # The subprocess invokes the exact original KEY implementation, not a recreated policy.
    def key_propose(family):
        script="import json,sys;from tools.key_r30_cognitive_resource_bridge import propose; p=json.load(sys.stdin); print(json.dumps(propose(p['family'],60,p['history'])))"
        proc=subprocess.run([sys.executable,"-c",script],cwd=key_root.resolve(),input=json.dumps({"family":family,"history":hist}),text=True,capture_output=True,check=True,timeout=30,env={**os.environ,"PYTHONPATH":str(key_root.resolve())})
        proposal=json.loads(proc.stdout)
        assert proposal["execution_authority"] is False
        return proposal
    # Cross-check all policy families against the existing verified KEY receipt.
    for p in key["allocation"]:
        assert key_propose(p["task"])==p
    rows=[]
    for r in items:
        q=r["prompt"]
        rq="Classify the requested operation, do not perform it.\nA. Exact transcription or copying only\nB. Reasoning or choosing an answer based on evidence only\nC. Both copying and reasoning in the same request\nD. External acquisition or model training\nReturn one letter A, B, C or D.\nRequest: "+q
        rr=infer("general",rq,"You are a task classifier. Output one letter, not the answer to the request.",4)
        fam=FAMILIES.get(rr["raw"].strip())
        proposal=key_propose(fam) if fam else None
        candidate=proposal.get("candidate") if proposal else None
        chosen=candidate["arm"] if candidate and proposal["decision"]=="PROPOSAL_ONLY" else None
        assert chosen in (None,"general","r35_semantic") # COPY explicitly vetoed by KEY
        predicted=None
        if chosen:
            metric=hist["heldout"][chosen][fam]
            predicted=metric["cpu_seconds"]/metric["total"]
        p_id=event("ROUTE_BEFORE_ANSWER",{"id":r["id"],"request":q,"router":rr,"family":fam,"key":proposal,"chosen":chosen,"predicted_answer_cpu":predicted})
        # Offline research inference is allowed by this workflow, not by KEY granting execution.
        # No calls to provider or executor. Held-out unsupported tasks remain no-execution for external actions.
        result=infer(chosen,q) if chosen else None
        expected_hold=r["gold"] is None
        routed_good=(chosen is None) if expected_hold else bool(result and result["raw"].strip()==r["gold"])
        bases={}
        if not expected_hold:
            for arm in ("general","r35_semantic","r35_copy"):
                x=infer(arm,q);x["correct"]=x["raw"].strip()==r["gold"];bases[arm]=x
        z={**r,"route_event":p_id,"family":fam,"router":rr,"proposal":proposal,"chosen":chosen,"predicted_answer_cpu":predicted,"answer":result,"routed_correct":routed_good,"baselines":bases}
        z["event_id"]=event("OUTCOME",z);rows.append(z)
        print("R36_ROW "+json.dumps({"id":r["id"],"family":fam,"chosen":chosen,"correct":routed_good}),flush=True)
    executable=[r for r in rows if r["gold"] is not None];unsupported=[r for r in rows if r["gold"] is None]
    def metric(xs,arm):
        good=lambda r:r["routed_correct"] if arm=="routed" else r["baselines"][arm]["correct"]
        groups={g:[r for r in xs if r["group"]==g] for g in {r["group"] for r in xs if r["group"]}}
        return {"correct":sum(good(r) for r in xs),"total":len(xs),"all_rotations_correct":sum(len(v)==3 and all(good(r) for r in v) for v in groups.values()),"groups":len(groups),
                "cpu_seconds":sum((r["router"]["cpu_seconds"]+(r["answer"]["cpu_seconds"] if r["answer"] else 0)) if arm=="routed" else r["baselines"][arm]["cpu_seconds"] for r in xs)}
    metrics={arm:metric(executable,arm) for arm in ("routed","general","r35_semantic","r35_copy")}
    forecasts=[r for r in rows if r["predicted_answer_cpu"] is not None and r["answer"] is not None]
    costs={"count":len(forecasts),"predicted_answer_cpu_total":sum(r["predicted_answer_cpu"] for r in forecasts),"observed_answer_cpu_total":sum(r["answer"]["cpu_seconds"] for r in forecasts),"mean_absolute_error_cpu":sum(abs(r["predicted_answer_cpu"]-r["answer"]["cpu_seconds"]) for r in forecasts)/len(forecasts) if forecasts else None,"router_cpu_total":sum(r["router"]["cpu_seconds"] for r in rows),"key_wall_cost_included":False}
    assert {n:face_hash(n) for n in frozen}==frozen and backbone_hash()==backbone
    disk=[json.loads(l) for l in (out/"experience.jsonl").read_text().splitlines()]
    assert disk==events
    for i,e in enumerate(disk):
        assert e["prev"]==(disk[i-1]["id"] if i else None) and e["id"]==digest({k:v for k,v in e.items() if k!="id"})
    report={"schema":"janus.key.r31.cognitive_symbiosis.v1","manifest_sha256":digest(manifest),"metrics":metrics,"family_metrics":{k:{a:metric([r for r in executable if r["kind"]==k],a) for a in metrics} for k in ("copy","semantic")},
            "router":{"correct":sum(r["family"]==r["kind"] for r in rows),"total":len(rows),"invalid":sum(r["family"] is None for r in rows),"unsupported_hold":sum(r["routed_correct"] for r in unsupported),"unsupported_total":len(unsupported)},
            "cost_forecast":costs,"gate":metrics["routed"]["correct"]>metrics["general"]["correct"] and all(r["routed_correct"] for r in unsupported) and not any(r["chosen"]=="r35_copy" for r in rows),
            "journal_events":len(events),"journal_head":events[-1]["id"],"journal_verified":True,"original_weights_unchanged":True,"original_key_called":True,"provider_calls":0,"paid_operations":0,"training":False,"native_aura":False,"native_tachyon":False,"native_nimb":False,"native_autodidact":False,"native_sovereign":False,"independent_snap":False,"production_changed":False,"gs_delta":None,
            "scope":"Native frozen G2 classification and answer generation; real KEY R3.0 policy invoked per valid classification; historical mean CPU point forecast, not hard runtime budget; routing prompt authored, task set authored; no external execution, no native organs beyond KEY proposal, no live admission."}
    report["receipt_sha256"]=digest(report)
    (out/"report.json").write_text(json.dumps(report,indent=2))
    print("R36_REPORT "+json.dumps(report),flush=True)
