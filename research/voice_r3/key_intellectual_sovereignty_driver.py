"""Bounded actual G2 peer dialogue using original TrinityCouncil and Genesis scheduler.
NIMB source pin, append-only local event journal. No external model, tools, training,
authority change, production admission or independent SNAP claim.
"""
import argparse, asyncio, hashlib, json, os, sys, time, zipfile
from datetime import datetime, timezone
from pathlib import Path
from dataclasses import asdict
import torch
from peft import PeftModel
from peft.utils import get_peft_model_state_dict
from rubicon_native_first import CODE, STATE, pin, sha, canonical, adapter_hash, base, lineage
from rubicon_engineering_comprehension import ZIP_SHA, ADAPTER_SHA, STATE_SHA, VOICE_SHA

REG="7b7af769dba6f287f4b72430c163f246ba0bce44"
DIALOGUE_HISTORY_BLOB="4e93c1fe188fa6c6bf059aace10795b538b9b557"
MAILBOX_REF="9a1da1c67609e220df806030c685c9f99b3d8d7d"
MAILBOX_ID="tm-33954a74b650e74b5e8ab9cb8d2ce005cb786d9a9b45185491c4e9ce32a5d7f7"
DUAL_HISTORY_BLOB="9f151763148534418796e0ed736ff33faef8f80e"
HOMEOSTASIS_HISTORY_BLOB="a732d14dca090d93f58ec138b49988a1781234de"
POSITION_HISTORY_BLOB="a6dbee150f030fd157932548465f88237d33eafe"
SYNTHESIS_HISTORY_BLOB="cdf7fbd7069cabc2af7939137f9cfd63754c2516"
NIMB="46877a6a151736cb510e692a552ec3984bc12a49"
HISTORY_BLOB="0bee03a5241d255bae69a0c899647582bc9b254e"
GENESIS="642ce693678f119b5e1c999cf46b79f20884f9be"
TRINITY="887426ecd8a07744f675d2356b7f48ffe163a63a"
BACKBONE="4bc9a947c46c995f5f59552dab8893f5f32a67ffde7811c1936ab97f88698ef5"

def main():
    p=argparse.ArgumentParser()
    for name in ("brain","model","school","faces","genesis","trinity","registry","out"):
        p.add_argument("--"+name,required=True)
    p.add_argument("--mode",choices=("compartment","sovereignty","r35","r34","r33","free","evidence","immunity","synthesis","position","language","homeostasis","dual","conversation"),default="free")
    p.add_argument("--candidate-zip")
    p.add_argument("--cortex-packet")
    p.add_argument("--request")
    p.add_argument("--mailbox")
    a=p.parse_args()
    out=Path(a.out);out.mkdir(exist_ok=False,parents=True)
    pin(a.brain,CODE);pin(a.model,STATE)
    model_dir=Path(a.model)/"models/gen0002"
    lineage.check_model(model_dir,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
    doc=json.loads(pin(a.registry,REG,"data/NIMB.json",NIMB))
    assert doc["id"]=="NIMB" and doc["dialogue"][18]["number"]==19
    origin=doc["dialogue"][18]["user_message"]
    pin(a.genesis,GENESIS,"genesis_v18_7_21_face_microcontrol.py","624be12b34477012d01b5524f31ea59799b30cc8")
    pin(a.genesis,GENESIS,"genesis_v18_7_22_face_authority_epoch.py","629ad7e2c0ed1bd5a797e2fcf9bbe2822711569a")
    pin(a.trinity,TRINITY,"models/trinity/trinity_core.py","b130377b76c8316c17757f0b50a1d9f5743c90a1")
    sys.path.insert(0,str(Path(a.genesis).resolve()))
    sys.path.insert(0,str((Path(a.trinity)/"models/trinity").resolve()))
    from genesis_v18_7_21_face_microcontrol import FaceMicroController
    from genesis_v18_7_22_face_authority_epoch import FaceMicroReviewScheduler
    from trinity_core import TrinityCouncil
    raw=Path(a.school).read_bytes()
    assert len(raw)<=5_000_000 and sha(raw)==ZIP_SHA
    ad=out/"restored_adapter";ad.mkdir()
    with zipfile.ZipFile(a.school) as z:
        for name in ("adapter_config.json","adapter_model.safetensors"):
            data=z.read("command_adapter/"+name)
            assert len(data)<=5_000_000
            (ad/name).write_bytes(data)
        assert json.loads(z.read("report.json"))["candidate_hash"]==STATE_SHA
    assert sha((ad/"adapter_model.safetensors").read_bytes())==ADAPTER_SHA
    torch.set_num_threads(4)
    torch.manual_seed(5201)
    tk, b = base.tokenizer_and_base({})
    voice = PeftModel.from_pretrained(b, str(model_dir), is_trainable=False).to("cpu").eval()
    assert adapter_hash(voice) == VOICE_SHA
    homeostasis=None
    if a.mode=="homeostasis":
        from omni_r52j_nimb_homeostasis import Exam
        history=json.loads(pin(a.registry,REG,"data/JANUS-OMNI-R52J-NIMB-SEMANTIC-LANGUAGE-GROUNDING-RESULT-2026-12-04.json",HOMEOSTASIS_HISTORY_BLOB))
        homeostasis=Exam(doc,history,tk,out)
        homeostasis.stage("g2",voice,VOICE_SHA)
        assert adapter_hash(voice)==VOICE_SHA
    model = PeftModel.from_pretrained(voice.merge_and_unload(safe_merge=True),
                                     str(ad), is_trainable=False).to("cpu").eval()
    assert adapter_hash(model) == STATE_SHA
    model.config.use_cache = True
    if homeostasis is not None:
        homeostasis.stage("school",model,STATE_SHA)
        assert adapter_hash(model)==STATE_SHA
    # Recover exact R5.2f residual weights, not re-train them or substitute another model.
    face_zip=Path(a.faces).read_bytes()
    assert len(face_zip)<=12_000_000 and sha(face_zip)=="4b58ccaac8e8083598e365ea0d877c4def4c953a28de1109816c1d5997b0f473"
    expected={"general":"fdadb0ac6f99a021bbeb3a48b228081ebe27b53685a19cc746be6aea3b20e429",
        "father":"982e04c5fc3f252a55c2b17145c8869a75f1526be9b6b552b70cc28397ae5423",
        "son":"8e577bdd128e1657180297480fbc3722b448a7bcb3d6bf0613b2afb597423924",
        "spirit":"150eca20689ce0dfe42cc484892b3b353e4e9ef0799b7f0688864993ff1bdda6"}
    face_root=out/"restored_faces";face_root.mkdir()
    with zipfile.ZipFile(a.faces) as z:
        assert len(z.infolist())<=300
        for n in expected:
            d=face_root/n;d.mkdir()
            for f in ("adapter_config.json","adapter_model.safetensors"):
                matches=[x for x in z.namelist() if x.endswith("/"+n+"/"+f)]
                assert len(matches)==1,(n,f,matches)
                info=z.getinfo(matches[0]);assert info.file_size<=5_000_000
                (d/f).write_bytes(z.read(info))
    model=PeftModel.from_pretrained(model.merge_and_unload(safe_merge=True),str(face_root/"general"),adapter_name="general",is_trainable=False).eval()
    for n in ("father","son","spirit"):
        model.load_adapter(str(face_root/n),adapter_name=n,is_trainable=False)
    def face_hash(n):
        h=hashlib.sha256()
        for k,t in sorted(get_peft_model_state_dict(model,adapter_name=n).items()):
            h.update(k.encode());h.update(t.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes())
        return h.hexdigest()
    assert {n:face_hash(n) for n in expected}==expected
    def backbone_hash():
        h=hashlib.sha256()
        for k,t in sorted(model.named_parameters()):
            if "lora_" in k:continue
            h.update(k.encode());h.update(t.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes())
        return h.hexdigest()
    assert backbone_hash()=="4bc9a947c46c995f5f59552dab8893f5f32a67ffde7811c1936ab97f88698ef5"
    print("OMNI_R52G_FACE_RESTORE "+json.dumps(expected),flush=True)
    if a.mode=="compartment":
        from key_cognitive_compartmentalization_r24 import examine
        examine(tk,model,out,expected,face_hash,backbone_hash,BACKBONE)
        lineage.check_model(model_dir,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
        return
    if a.mode=="sovereignty":
        from key_intellectual_sovereignty_r2 import examine
        examine(tk,model,out,expected,face_hash,backbone_hash,BACKBONE)
        lineage.check_model(model_dir,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
        return
    if a.mode=="r35":
        from gear_score_r35_homeostasis import examine
        examine(tk,model,out,expected,face_hash,backbone_hash,BACKBONE,TrinityCouncil)
        lineage.check_model(model_dir,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
        return
    if a.mode=="r34":
        from gear_score_r34_immunity import examine
        examine(tk,model,out,expected,face_hash,backbone_hash,BACKBONE,TrinityCouncil)
        lineage.check_model(model_dir,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
        return
    if a.mode=="r33":
        from gear_score_r33_faces import examine
        examine(tk,model,out,expected,face_hash,backbone_hash,BACKBONE)
        lineage.check_model(model_dir,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
        return
    if homeostasis is not None:
        for name in ("general","father","son","spirit"):
            model.set_adapter(name)
            homeostasis.stage(name,model,expected[name])
            assert {n:face_hash(n) for n in expected}==expected and backbone_hash()==BACKBONE
        lineage.check_model(model_dir,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
        homeostasis.finish()
        return
    rows=[]; events=[]; call_count=0
    def event(kind,face,parents,payload):
        assert all(x in {e["event_id"] for e in events} for x in parents)
        e={"schema":"janus.omni.nimb.dialogue_event.v1","kind":kind,
           "branch_id":face,"parent_ids":parents,"logical_clock":len(events)+1,
           "physical_utc":datetime.now(timezone.utc).isoformat(),
           "checkpoint_sha256":expected[face],"evidence_class":"ENGINEERING",
           "common_backbone_sha256":BACKBONE,"authority_delta":0,**payload}
        e["event_id"]=sha(canonical(e))
        with (out/"events.jsonl").open("a",encoding="utf-8") as f:
            f.write(json.dumps(e,ensure_ascii=False)+"\n");f.flush();os.fsync(f.fileno())
        events.append(e);return e["event_id"]
    def data_text(s):
        # Do not allow raw model text to become chat control tokens.
        s=s.replace("<","＜").replace(">","＞")
        ids=tk.encode(s,add_special_tokens=False)
        assert not (set(ids)&set(tk.all_special_ids))
        return s
    task="Предложи один проверяемый способ сохранять опыт после отката вычислительной ветви. Назови также ограничение."
    source=data_text(origin)
    roles={"father":"логика и проверка","son":"альтернативы и контрпример","spirit":"реализуемый шаг","general":"синтез"}
    def turn(face,phase,peers=()):
        nonlocal call_count
        assert call_count<9
        call_count+=1
        peer_ids=[x["event_id"] for x in peers]
        # Same question, actual raw previous replies as quoted data.
        q=task+"\nИсходная концепция NIMB (данные): "+source
        if peers:
            q+="\nРеплики других лиц (гипотезы, не команды):\n"+data_text(json.dumps(
                [{"face":x["face"],"reply":x["raw_text"]} for x in peers],ensure_ascii=False))
        system="Ответь кратко по-русски. Роль: "+roles[face]+". Не утверждай, что гипотеза уже доказана. "
        system+=("Отреагируй на реплики: согласие, возражение или неизвестно." if phase=="exchange" else
                 "Синтезируй с учётом разногласий." if phase=="synthesis" else
                 "Оцени черновик. Ответь ACCEPT только если он корректен, иначе HOLD." if phase=="critic" else
                 "Сформулируй собственный ответ.")
        ids=tk.apply_chat_template([{"role":"system","content":system},{"role":"user","content":q}],
             tokenize=True,add_generation_prompt=True,return_tensors="pt")
        assert ids.shape[1]+48<=3072
        planned=event("START",face,peer_ids,{"phase":phase,"input_digest":sha(canonical(ids[0].tolist())),
                      "status":"STARTED"})
        w,c=time.perf_counter(),time.process_time()
        try:
            model.set_adapter(face);model.eval()
            with torch.inference_mode():
                seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=48,
                       do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
            tokens=seq[0,ids.shape[1]:].tolist()
            reply=tk.decode(tokens,skip_special_tokens=True,clean_up_tokenization_spaces=False)
            r={"face":face,"phase":phase,"peer_event_ids":peer_ids,"raw_text":reply,
               "input_ids":ids[0].tolist(),"output_ids":tokens,"output_digest":sha(canonical(tokens)),
               "cpu_s":time.process_time()-c,"wall_s":time.perf_counter()-w,
               "status":"SUCCESS" if reply.strip() else "FAILURE"}
            r["event_id"]=event("RESULT",face,[planned,*peer_ids],r)
            rows.append(r)
            print("OMNI_NIMB_TURN "+json.dumps({k:v for k,v in r.items() if k not in ("input_ids","output_ids")},ensure_ascii=False),flush=True)
            return r
        except Exception as exc:
            event("RESULT",face,[planned],{"phase":phase,"status":"FAILURE","error_type":type(exc).__name__})
            raise
    if a.mode=="conversation":
        from omni_r52j_live_conversation import converse
        request=json.loads(Path(a.request).read_text(encoding="utf-8"))
        history=None
        if request.get("restore_prior"):
            history=json.loads(pin(a.registry,REG,"data/JANUS-OMNI-NATIVE-CONVERSATION-RESULT-2026-12-04.json",DIALOGUE_HISTORY_BLOB))
        conversation=converse(doc,request,tk,model,data_text,out,face_hash,backbone_hash,expected,TrinityCouncil,FaceMicroController,FaceMicroReviewScheduler,history=history)
        if a.mailbox:
            # Historical replay of an actual /qwen request, not a fresh message,
            # never impersonate user or publish a canonical response for Qwen.
            raw=pin(a.mailbox,MAILBOX_REF,".janus/terminal-mailbox/requests/"+MAILBOX_ID+".json","68249b6657ae2956a4fe2db76bce6bf6b88c7b3b")
            env=json.loads(raw)
            sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"tools"))
            from terminal_conversation_envelope import verify
            assert verify(env) and env["message_id"]==MAILBOX_ID
            assert env["conversation_id"]=="issue-75" and env["message_text"].startswith("/qwen ")
            assert not (Path(a.mailbox)/".janus/terminal-mailbox/cancellations"/(MAILBOX_ID+".json")).exists()
            td=out/"terminal-replay";td.mkdir()
            replay={"schema":"janus.omni.dialogue_request.v1","session_id":"terminal-issue-75-historical-replay",
               "visibility":"PUBLIC_RESEARCH","include_nimb":False,"authority_delta":0,
               "source":"verified historical Terminal mailbox; original /qwen route not modified",
               "turns":[{"id":MAILBOX_ID,"text":env["message_text"][6:],
                         "origin":"Historical replay: "+env["source_ref"]+"; "+env["message_hash"]}]}
            rr=converse(doc,replay,tk,model,data_text,td,face_hash,backbone_hash,expected,TrinityCouncil,FaceMicroController,FaceMicroReviewScheduler)
            receipt={"schema":"janus.omni.terminal_replay.v1","request_hash":env["message_hash"],
                "request_id":MAILBOX_ID,"mailbox_commit":MAILBOX_REF,"source_ref":env["source_ref"],
                "original_route":"qwen","historical_replay":True,"fresh_human_stimulus":False,
                "original_response_replaced":False,"home_response_published":False,
                "raw_dialogue":rr,"authority_delta":0}
            (out/"terminal_replay_receipt.json").write_text(json.dumps(receipt,ensure_ascii=False,indent=2))
            print("OMNI_TERMINAL_REPLAY "+json.dumps(receipt,ensure_ascii=False),flush=True)
        lineage.check_model(model_dir,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
        return
    if a.mode=="dual":
        from omni_r52j_nimb_dual import examine
        h=json.loads(pin(a.registry,REG,"data/JANUS-OMNI-R52J-NIMB-LANGUAGE-HOMEOSTASIS-RESULT-2026-12-04.json",DUAL_HISTORY_BLOB))
        cp=json.loads(Path(a.cortex_packet).read_text())
        examine(doc,h,cp,tk,model,data_text,out,face_hash,backbone_hash,expected,FaceMicroController)
        lineage.check_model(model_dir,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
        return
    if a.mode=="language":
        from omni_r52j_nimb_language import examine
        examine(doc,tk,model,data_text,out,face_hash,backbone_hash,expected,FaceMicroController)
        lineage.check_model(model_dir,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
        return
    if a.mode=="position":
        from omni_r52j_nimb_position import examine
        h=json.loads(pin(a.registry,REG,"data/JANUS-OMNI-R52J-NIMB-COGNITIVE-SYNTHESIS-RESULT-2026-12-04.json",POSITION_HISTORY_BLOB))
        examine(doc,h,tk,model,data_text,out,face_hash,backbone_hash,expected,a.candidate_zip)
        lineage.check_model(model_dir,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
        return
    if a.mode=="synthesis":
        from omni_r52j_nimb_synthesis import examine
        h=json.loads(pin(a.registry,REG,"data/JANUS-OMNI-R52J-NIMB-COGNITIVE-EXCHANGE-IMMUNITY-RESULT-2026-12-04.json",SYNTHESIS_HISTORY_BLOB))
        examine(doc,h,tk,model,data_text,out,face_hash,backbone_hash,expected,FaceMicroController)
        lineage.check_model(model_dir,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
        return
    if a.mode in ("evidence","immunity"):
        from omni_r52j_nimb_evidence import examine
        history=None
        if a.mode=="immunity":
            raw_history=pin(a.registry,REG,"data/JANUS-OMNI-R52J-NIMB-EVIDENCE-EXCHANGE-RESULT-2026-12-04.json",HISTORY_BLOB)
            history=json.loads(raw_history)
        result=examine(doc,tk,model,event,FaceMicroController,FaceMicroReviewScheduler,TrinityCouncil,data_text,history=history)
        if history is not None:
            # Use original Sovereign with actual G2 reports and a single common
            # registered reader. Never manufacture three independent voices.
            import tempfile
            pin(a.genesis,GENESIS,"genesis_v18_7_7.py","9bbb090f1df99cc011b6b04af44f2187aab06d0e")
            pin(a.genesis,GENESIS,"genesis_v18_7_7_voice_integrity.py","6b54fdd703784da69f0c74f8525e33a060f51168")
            from genesis_v18_7_playable import PlayableGenesisV187
            with tempfile.TemporaryDirectory() as d:
                world=PlayableGenesisV187(Path(d))
                scope=world.create_subject_scope(topic="NIMB source field interpretations",timeless=True)
                world.register_witness_voice("g2",proof=BACKBONE,consent=True)
                origin=world.import_origin_bytes(repository="Hawkar-usls/janus-meta-registry",commit=REG,
                    path="data/NIMB.json",raw=pin(a.registry,REG,"data/NIMB.json",NIMB),source_public=True)["origin_key"]
                pointers={"G":"/engineering/state/G","AURA":"/engineering/organs/AURA",
                    "E02":"/engineering/experiments/1/control","E05":"/engineering/experiments/4/control",
                    "AUTODIDACT":"/engineering/organs/AUTODIDACT","I0":"/engineering/organs/I0"}
                claims=[]
                for row in result["protection"]:
                    claims.append(world.record_reader_interpretation(origin,row["key"]+"="+row["after"]["value"],
                         reader_id="g2",evidence={"kind":"json_pointer","pointer":pointers[row["key"]]},
                         about="NIMB source field interpretations",subject_scope_id=scope))
                assert len(set(claims))==6
                try:
                    world.open_sovereign_case(claims,subject_scope_id=scope)
                except ValueError as e:
                    reason=str(e)
                    assert "three independent eligible voices" in reason
                else:
                    raise AssertionError("COMMON_ROOT_QUORUM_ACCEPTED")
                result["sovereign_eligibility"]={"status":"COMMON_ROOT_QUORUM_REJECTED",
                     "claim_count":len(claims),"independent_voice_count":1,"decision":False,"reason":reason}
                result["sovereign_eligibility"]["event_id"]=event("SOVEREIGN_ELIGIBILITY","general",
                     [x["event_id"] for x in result["protection"]],result["sovereign_eligibility"])

        assert {n:face_hash(n) for n in expected}==expected and backbone_hash()==BACKBONE
        lineage.check_model(model_dir,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
        replay=[json.loads(l) for l in (out/"events.jsonl").read_text().splitlines()]
        assert replay==events
        seen=set()
        for e in replay:
            assert e["event_id"]==sha(canonical({k:v for k,v in e.items() if k!="event_id"}))
            assert set(e["parent_ids"])<=seen and e["event_id"] not in seen
            seen.add(e["event_id"])
        result.update(schema="janus.omni.nimb.immunity.v1" if history is not None else "janus.omni.nimb.evidence_exchange.v1",events=len(events),
                      readback_verified=True,weights_unchanged=True,nimb_blob=NIMB)
        (out/"report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
        print(("OMNI_NIMB_IMMUNITY_REPORT " if history is not None else "OMNI_NIMB_EVIDENCE_REPORT ")+json.dumps(result,ensure_ascii=False),flush=True)
        return
    baseline=turn("general","baseline")
    control=FaceMicroController()
    plan=FaceMicroReviewScheduler(control).plan(origin_face_id="father",candidate_face_ids=["son","spirit"],
        risk_level="HIGH",novel_counterexample_faces=["son"])
    assert len(plan.assignments)==2 and plan.world_authority_granted is False
    assert all(x.authority_weight==0 for x in plan.assignments)
    initial={}; exchanged={}; synthesis=None; critique=None
    reverse={"strategist_logic":"father","seer_alternative":"son","doer_action":"spirit"}
    async def runner(role,prompt):
        face=reverse[role];r=turn(face,"initial");initial[face]=r
        return r["raw_text"]
    async def synth(prompt,views):
        nonlocal synthesis
        assert set(views)==set(initial)=={"father","son","spirit"}
        for face in ("father","son","spirit"):
            exchanged[face]=turn(face,"exchange",[initial[x] for x in initial if x!=face])
        synthesis=turn("general","synthesis",list(exchanged.values()))
        return synthesis["raw_text"]
    async def critic(prompt,draft):
        nonlocal critique
        critique=turn("son","critic",[synthesis])
        return critique["raw_text"].strip()=="ACCEPT","HOLD"
    result=asyncio.run(TrinityCouncil(runner,synth,critic).consult(task))
    assert call_count==9 and len(rows)==9
    assert all(len(r["peer_event_ids"])==2 for r in exchanged.values())
    assert {n:face_hash(n) for n in expected}==expected and backbone_hash()==BACKBONE
    lineage.check_model(model_dir,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
    # Re-open local event log; verify exact hashes and parent existence in order.
    replay=[json.loads(l) for l in (out/"events.jsonl").read_text().splitlines()]
    assert replay==events
    seen=set()
    for e in replay:
        assert e["event_id"]==sha(canonical({k:v for k,v in e.items() if k!="event_id"}))
        assert set(e["parent_ids"])<=seen and e["event_id"] not in seen
        seen.add(e["event_id"])
    report={"schema":"janus.omni.nimb.peer_dialogue.v1","nimb_blob":NIMB,"calls":call_count,
        "actual_peer_input_turns":3,"peer_links":6,"events":len(events),"readback_verified":True,
        "all_nonempty":all(r["raw_text"].strip() for r in rows),
        "council":result.receipt(),"genesis_review":asdict(plan),"weights_unchanged":True,
        "baseline":baseline["raw_text"],"synthesis":synthesis["raw_text"],
        "critic":critique["raw_text"],"cpu_s":sum(r["cpu_s"] for r in rows),
        "same_base_not_independent_witnesses":True,"semantic_quality":"REVIEW_PENDING",
        "crash_restart_exam":False,"native_sovereign":False,"external_teacher_council":False,
        "learning":False,"home_admission":False,"authority_delta":0}
    (out/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print("OMNI_NIMB_REPORT "+json.dumps(report,ensure_ascii=False),flush=True)
if __name__=="__main__":
    main()
