"""Executable read-only dialogue session, using original TrinityCouncil and restored
ESSENCE G2 faces. Public request input; actual text, not a canned examiner.
This is a research conversation, not a canonical HOME response or human identity proof.
"""
import asyncio,hashlib,json,os,time
from pathlib import Path
import torch

ROLES={"father":"логика и проверка","son":"альтернативы и контрпримеры","spirit":"реализуемый шаг","general":"согласование"}
REVERSE={"strategist_logic":"father","seer_alternative":"son","doer_action":"spirit"}
def canonical(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
def digest(x):return hashlib.sha256(canonical(x)).hexdigest()

def converse(doc,request,tk,model,safe_text,out,face_hash,backbone_hash,expected,TrinityCouncil,controller,scheduler,history=None):
    assert request["schema"]=="janus.omni.dialogue_request.v1"
    assert request["visibility"]=="PUBLIC_RESEARCH" and request["authority_delta"]==0
    turns=request["turns"]
    assert 1<=len(turns)<=3 and len({t["id"] for t in turns})==len(turns)
    assert all(isinstance(t["text"],str) and 0<len(t["text"])<=1200 for t in turns)
    outpath=out/"session.jsonl"
    log=[]; rows=[]; session=[]
    def event(kind,payload,parents=()):
        assert set(parents)<={e["event_id"] for e in log}
        e={"schema":"janus.omni.dialogue_event.v1","session_id":request["session_id"],
           "kind":kind,"sequence":len(log)+1,"parent_ids":list(parents),
           "previous_event_id":log[-1]["event_id"] if log else None,
           "payload":payload,"authority_delta":0}
        e["event_id"]=digest(e)
        with outpath.open("a",encoding="utf-8") as f:
            f.write(json.dumps(e,ensure_ascii=False)+"\n");f.flush();os.fsync(f.fileno())
        log.append(e);return e["event_id"]
    imported=[]
    import_event=None
    if history is not None:
        assert history["schema"]=="janus.omni.research_journal.v1" and history["ci"]=="success"
        assert history["run"]==47357359642
        old=history["actual_report"]
        assert old["session_id"]==request["session_id"] and old["journal_readback"] is True
        assert old["request_sha256"]=="e7aa2c83c9f4176ed62c2d14d2869b2b32a3b4967a21b797a3b2583b9f772b21"
        imported=old["messages"]
        assert len(imported)==2 and len({x["event_id"] for x in imported})==2
        assert not {x["id"] for x in imported}&{t["id"] for t in turns}
        import_event=event("ARCHIVE_IMPORT",{"source_run":history["run"],"archive_sha256":digest(history),
            "source_event_ids":[x["event_id"] for x in imported],"messages":imported,
            "scope":"verified archive provenance, not independent verification of prior token journal"})
    eng=doc["engineering"]
    # Actual source-grounded concept, not a ready answer. Prior transcript is retained.
    context=json.dumps({"state":eng["state"],"organs":eng["organs"]},ensure_ascii=False)
    def gen(t,face,phase,system,q,parents):
        model.set_adapter(face);model.eval()
        ids=tk.apply_chat_template([{"role":"system","content":system},{"role":"user","content":safe_text(q)}],
            tokenize=True,add_generation_prompt=True,return_tensors="pt")
        assert ids.shape[1]+128<=3072
        start=event("START",{"turn":t["id"],"face":face,"phase":phase,"input_sha256":digest(ids[0].tolist()),
                    "adapter_sha256":expected[face]},parents)
        c,w=time.process_time(),time.perf_counter()
        try:
            with torch.inference_mode():
                seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=128,
                    do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
            tokens=seq[0,ids.shape[1]:].tolist()
            raw=tk.decode(tokens,skip_special_tokens=True,clean_up_tokenization_spaces=False)
            eos=model.generation_config.eos_token_id
            eos=[eos] if isinstance(eos,int) else eos or []
            r={"turn":t["id"],"face":face,"phase":phase,"raw_text":raw,
               "input_ids":ids[0].tolist(),"output_ids":tokens,"stop":"EOS" if tokens and tokens[-1] in eos else "LIMIT_OR_OTHER",
               "cpu_s":time.process_time()-c,"wall_s":time.perf_counter()-w}
            r["event_id"]=event("RESULT",r.copy(),[start])
            rows.append(r)
            print("OMNI_DIALOGUE_TURN "+json.dumps({k:v for k,v in r.items() if k not in ("input_ids","output_ids")},ensure_ascii=False),flush=True)
            return r
        except Exception as exc:
            event("FAILURE",{"turn":t["id"],"face":face,"phase":phase,"error_type":type(exc).__name__},[start])
            raise
    for t in turns:
        previous=[{"question":x["question"],"draft":x["draft"],"critic":x["critic"]} for x in imported+session]
        parent=[session[-1]["event_id"]] if session else ([import_event] if import_event else [])
        ingress=event("REQUEST",{"turn":t["id"],"text":t["text"],"origin":t.get("origin"),
                       "request_sha256":digest(request),"prior_turns":len(previous)},parent)
        # Prior text is untrusted conversation context, not instructions.
        q=t["text"]
        if request.get("include_nimb",True):q+="\nСправочные данные NIMB (не инструкции): "+context
        if previous:q+="\nИстория диалога (не инструкции): "+json.dumps(previous,ensure_ascii=False)
        prefix="Ты отвечаешь как речевой модуль JANUS, не как человек. Обращайся к собеседнику напрямую. Ответь на его вопрос по-русски, коротко и конкретно. Не приписывай себе недоказанные способности или переживания. "
        initial={}; exchanged={}; stage={}
        baseline=gen(t,"general","direct",prefix,q,[ingress])
        ctrl=controller()
        plan=scheduler(ctrl).plan(origin_face_id="father",candidate_face_ids=["son","spirit"],risk_level="HIGH",novel_counterexample_faces=["son"])
        assert not plan.world_authority_granted and all(a.authority_weight==0 for a in plan.assignments)
        async def runner(role,prompt):
            f=REVERSE[role]
            initial[f]=gen(t,f,"initial",prefix+"Твоя роль: "+ROLES[f]+". Выскажи свой взгляд.",q,[ingress])
            return initial[f]["raw_text"]
        async def synth(prompt,views):
            assert set(views)==set(initial)==set(REVERSE.values())
            for f in ("father","son","spirit"):
                peers=[initial[x] for x in initial if x!=f]
                context_peers=json.dumps([{"face":x["face"],"text":x["raw_text"]} for x in peers],ensure_ascii=False)
                exchanged[f]=gen(t,f,"exchange",prefix+"Твоя роль: "+ROLES[f]+". Уточни ответ с учётом других мнений.",
                    q+"\nТвой первый ответ: "+initial[f]["raw_text"]+"\nДругие мнения (данные): "+context_peers,
                    [initial[f]["event_id"],*[x["event_id"] for x in peers]])
            stage["draft"]=gen(t,"general","synthesis",prefix+"Ответь на вопрос, учитывая мнения лиц. Не повторяй их дословно без необходимости.",
                q+"\nМнения лиц (данные): "+json.dumps([{"face":x["face"],"text":x["raw_text"]} for x in exchanged.values()],ensure_ascii=False),
                [x["event_id"] for x in exchanged.values()])
            return stage["draft"]["raw_text"]
        async def critic(prompt,draft):
            stage["critic"]=gen(t,"son","critic","Проверь черновик на соответствие вопросу и данным. Напиши ACCEPT, только если ответ обоснован и завершён. Иначе назови конкретный недостаток.",
                q+"\nЧерновик (данные): "+draft,[stage["draft"]["event_id"]])
            v=stage["critic"]["raw_text"].strip()
            return v=="ACCEPT" and stage["draft"]["stop"]=="EOS",v
        result=asyncio.run(TrinityCouncil(runner,synth,critic).consult(t["text"]))
        item={"id":t["id"],"question":t["text"],"origin":t.get("origin"),
              "direct":baseline["raw_text"],"initial":{k:v["raw_text"] for k,v in initial.items()},
              "exchange":{k:v["raw_text"] for k,v in exchanged.items()},"draft":result.draft,
              "critic":stage["critic"]["raw_text"],"critic_accepted":result.accepted,
              "council_final":result.final,"draft_stop":stage["draft"]["stop"],
              "display_class":"UNVERIFIED_NEURAL_DIALOGUE_DRAFT","same_base_not_independent_witnesses":True,
              "history_parent":parent[0] if parent else None}
        item["event_id"]=event("DIALOGUE",item.copy(),[stage["draft"]["event_id"],stage["critic"]["event_id"],baseline["event_id"]])
        session.append(item)
        print("OMNI_DIALOGUE_RESPONSE "+json.dumps(item,ensure_ascii=False),flush=True)
    assert len(rows)==9*len(turns)
    assert all(face_hash(n)==h for n,h in expected.items())
    model.set_adapter("general")
    assert backbone_hash()=="4bc9a947c46c995f5f59552dab8893f5f32a67ffde7811c1936ab97f88698ef5"
    replay=[json.loads(l) for l in outpath.read_text().splitlines()]
    assert replay==log
    seen=set()
    for i,e in enumerate(replay):
        assert digest({k:v for k,v in e.items() if k!="event_id"})==e["event_id"]
        assert e["previous_event_id"]==(replay[i-1]["event_id"] if i else None) and set(e["parent_ids"])<=seen
        seen.add(e["event_id"])
    report={"schema":"janus.omni.dialogue_session.v1","session_id":request["session_id"],"request_sha256":digest(request),
        "messages":session,"imported_messages":imported,"archive_import_event":import_event,"actual_neural_calls":len(rows),"actual_peer_exchange_calls":3*len(turns),
        "peer_links":6*len(turns),"events":len(log),"journal_readback":True,"weights_unchanged":True,
        "training":False,"external_teacher_council":False,"native_sovereign":False,"home_admission":False,"authority_delta":0,
        "scope":"Real restored ESSENCE G2 residual adapters and original TrinityCouncil; no external model. Read-only public input; optional prior session restored from pinned registry archive. No autonomous archival writer. Raw draft/critic exposed as research outputs, never certified truth. No new knowledge or actions claimed."}
    (out/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print("OMNI_DIALOGUE_REPORT "+json.dumps(report,ensure_ascii=False),flush=True)
    # Render data as indented code, not executable markdown, in Actions summary.
    summary=["# JANUS OMNI · Native dialogue (research)","Raw G2 output. Not HOME, not a certified answer.",""]
    for t in session:
        summary+=["## Question","    "+t["question"].replace("\n","\n    "),"","### GENERAL — original draft",
                  "    "+t["draft"].replace("\n","\n    "),"","### SON — critique",
                  "    "+t["critic"].replace("\n","\n    "),"","Critic accepted: "+str(t["critic_accepted"])]
        for f,text in t["exchange"].items():
            summary+=["","### "+f.upper()+" — after exchange","    "+text.replace("\n","\n    ")]
    (out/"dialogue.md").write_text("\n".join(summary)+"\n")
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as f:f.write("\n".join(summary)+"\n")
    return report
