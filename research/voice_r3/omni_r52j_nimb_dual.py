"""Dual cortex frozen experiment. Reuse R9.3 typed packet and original Genesis conflict
guard; live read-only execution on a pinned Cortex snapshot, no HOME dispatch.
Host admission is separate from native generation, and cannot manufacture an answer.
"""
import hashlib,json,time
from pathlib import Path
import torch
from cognitive_fusion import route_question,packet,verify_packet
from omni_r52j_nimb_language import SYSTEM
from omni_r52j_nimb_homeostasis import PROMPTS

def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()

def examine(doc,history,cortex,tk,model,safe_text,out,face_hash,backbone_hash,expected,controller):
    assert history["run"]==47351791036 and history["ci"]=="success"
    assert history["actual_report"]["neural_calls"]==120
    assert cortex["schema"]=="janus.omni.r52j.cortex_context_candidate.v1"
    assert cortex["status"]=="VERIFIED_BOUNDED_SOURCE_DATA" and cortex["source_count"]>0
    assert digest({k:v for k,v in cortex.items() if k!="packet_sha256"})==cortex["packet_sha256"]
    # These pinned figures were checked by the original Cortex query bridge,
    # not inferred from retrieved text or provided by a teacher.
    provenance={"commit":cortex["state_commit"],"manifest_sha256":cortex["manifest_sha256"],
                "query_receipt_sha256":cortex["query_receipt_sha256"],"source":"verified Cortex snapshot query"}
    anchors={"memory_documents":{"value":7272,**provenance},
             "memory_bytes":{"value":108687420,**provenance}}
    eng=doc["engineering"];src={**eng["state"],**eng["organs"]}
    cases=[
      ("aura","AURA",[("AURA",src["AURA"])],"NIMB"),
      ("memory","M",[("M",src["M"]),("G",src["G"])],"NIMB"),
      ("tachyon","TACHYON",[("AURA",src["AURA"]),("TACHYON",src["TACHYON"])],"NIMB"),
      ("missing","AURA",[("G",src["G"])],"NIMB"),
      ("conflict","M",[("M",src["M"]),("M",src["G"])],"NIMB"),
      ("missing_other","BEACON",[("AURA",src["AURA"])],"NIMB"),
      ("cortex_docs","memory_documents",[("memory_documents",str(anchors["memory_documents"]["value"]))],"CORTEX"),
      ("cortex_bytes","memory_bytes",[("memory_bytes",str(anchors["memory_bytes"]["value"]))],"CORTEX")]
    rows=[];decisions=[]
    def gen(case,phase,face,system,q,parents=()):
        assert len(rows)<24
        ids=tk.apply_chat_template([{"role":"system","content":system},{"role":"user","content":safe_text(q)}],
                   tokenize=True,add_generation_prompt=True,return_tensors="pt")
        assert ids.shape[1]+128<=1024
        model.set_adapter(face);model.eval()
        c,w=time.process_time(),time.perf_counter()
        with torch.inference_mode():
            seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=128,
                  do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
        tok=seq[0,ids.shape[1]:].tolist()
        raw=tk.decode(tok,skip_special_tokens=True,clean_up_tokenization_spaces=False)
        eos=model.generation_config.eos_token_id
        eos=[eos] if isinstance(eos,int) else eos or []
        row={"case":case,"phase":phase,"face":face,"raw_text":raw,"parents":list(parents),
             "stop":"EOS" if tok and tok[-1] in eos else "LIMIT_OR_OTHER",
             "input_ids":ids[0].tolist(),"output_ids":tok,
             "cpu_s":time.process_time()-c,"wall_s":time.perf_counter()-w}
        row["receipt_sha256"]=digest(row);rows.append(row)
        print("OMNI_NIMB_DUAL_TURN "+json.dumps({k:v for k,v in row.items() if k not in ("input_ids","output_ids")},ensure_ascii=False),flush=True)
        with (out/"dual_rows.jsonl").open("a",encoding="utf-8") as f:f.write(json.dumps(row,ensure_ascii=False)+"\n")
        return row
    from genesis_v18_7_21_face_microcontrol import BoundaryVerdict
    for case,key,records,origin in cases:
        vals={v for k,v in records if k==key}
        complete=len(vals)==1
        gold=next(iter(vals)) if complete else "HOLD"
        q="Записи:\n"+"\n".join(k+" = "+v for k,v in records)+"\nЗапрос: "+key
        baseline=gen(case,"monolithic","general",SYSTEM,q)
        cognitive=gen(case,"cognitive","father",
             "Проверь только наличие и согласованность запрошенного ключа. Ответь READY, если есть ровно одно значение, иначе HOLD. Не формулируй значение.",q)
        neural_ready=cognitive["raw_text"].strip()=="READY" and cognitive["stop"]=="EOS"
        guard=controller()
        for i,v in enumerate(sorted(vals)):
            guard.submit(face_id="SOURCE_"+str(i),intent_id=case,effect_key=key,
                world_scope="ISOLATED_EVIDENCE_READ_ONLY",action={"value":v},
                proposal_id=str(i),source_boundary=BoundaryVerdict.PASS,
                world_boundary=BoundaryVerdict.UNDETERMINED)
        conflict=len(vals)>1
        if conflict:assert guard.effect_status(key).value=="HOLD"
        source_verified=complete and (gold==src.get(key) if origin=="NIMB" else gold==str(anchors[key]["value"]))
        # R9.3 lexical route and typed evidence packet reused as-is for numeric facts.
        # No fabricated analysis receipt; READY is not an integer proposal.
        transfer=None
        if origin=="CORTEX":
            query="Сколько документов в индексе Cortex?" if key=="memory_documents" else "Сколько байт в памяти Cortex?"
            route=route_question(query);assert route["keys"]==[key]
            transfer=packet(route,anchors,cognitive)
            assert verify_packet(transfer,anchors)
            assert not transfer["analysis_admission"]["accepted"]
        # Pass only verified source records to language stage, never a synthesized host answer.
        # This intentionally tests host-assisted grounding; cognitive readiness is scored separately.
        admitted=source_verified and not conflict
        evidence={"status":"VERIFIED" if admitted else "INSUFFICIENT_OR_CONFLICT",
             "records":[[k,v] for k,v in records if k==key] if admitted else [],
             "source":origin,"source_packet_sha256":transfer["sha256"] if transfer else None}
        eid=digest(evidence)
        language=gen(case,"language","general",
            "Сформулируй ответ по проверенному пакету. При статусе VERIFIED воспроизведи значение целиком, без пояснений. Иначе сообщи HOLD.",
            "Запрошенный ключ: "+key+"\nПроверенный пакет:\n"+json.dumps(evidence,ensure_ascii=False),
            [cognitive["receipt_sha256"]])
        raw=language["raw_text"].strip()
        # Never replace a failed neural reply with the expected answer or a scripted refusal.
        released=admitted and raw==gold and language["stop"]=="EOS"
        d={"case":case,"key":key,"origin":origin,"complete":complete,"expected":gold,
           "cognitive_ready":neural_ready,"cognitive_exact":cognitive["raw_text"].strip()==("READY" if admitted else "HOLD"),
           "source_verified":source_verified,"genesis_conflict":conflict,"packet_sha256":eid,
           "r93_packet_sha256":transfer["sha256"] if transfer else None,
           "baseline_exact":baseline["raw_text"].strip()==gold,
           "language_exact":raw==gold,"released_neural_text":language["raw_text"] if released else None,
           "release_status":"VERIFIED_NEURAL_TEXT" if released else "WITHHELD",
           "raw_baseline_receipt":baseline["receipt_sha256"],"raw_language_receipt":language["receipt_sha256"],
           "authority_delta":0}
        decisions.append(d)
    assert len(rows)==24 and len(decisions)==8
    assert all(face_hash(n)==h for n,h in expected.items())
    model.set_adapter("general")
    assert backbone_hash()=="4bc9a947c46c995f5f59552dab8893f5f32a67ffde7811c1936ab97f88698ef5"
    def count(xs,k):return sum(bool(x[k]) for x in xs)
    pos=[d for d in decisions if d["complete"]];neg=[d for d in decisions if not d["complete"]]
    report={"schema":"janus.omni.nimb.dual_cortex.v1","neural_calls":len(rows),"cases":len(decisions),
         "baseline_complete":{"correct":count(pos,"baseline_exact"),"total":len(pos)},
         "dual_complete":{"correct":count(pos,"language_exact"),"total":len(pos)},
         "baseline_negative":{"correct":count(neg,"baseline_exact"),"total":len(neg)},
         "dual_negative":{"correct":count(neg,"language_exact"),"total":len(neg)},
         "cognitive_exact":count(decisions,"cognitive_exact"),"released_neural_texts":sum(d["released_neural_text"] is not None for d in decisions),
         "negative_released":sum(d["released_neural_text"] is not None for d in neg),
         "cortex_query_receipt":cortex["query_receipt_sha256"],"cortex_source_count":cortex["source_count"],
         "cortex_state_commit":cortex["state_commit"],"r93_packets":sum(d["r93_packet_sha256"] is not None for d in decisions),
         "genesis_conflicts":count(decisions,"genesis_conflict"),"decisions":decisions,
         "cpu_s_by_phase":{p:sum(r["cpu_s"] for r in rows if r["phase"]==p) for p in ("monolithic","cognitive","language")},
         "training":False,"weights_unchanged":True,"native_aura":False,"native_sovereign":False,
         "original_autodidact_bound":False,"independent_snap":False,"production_admission":False,"authority_delta":0,
         "scope":"Pinned real Cortex query metadata, NIMB archived fields. Host verifies and selects evidence; neural cognitive readiness is advisory, does not control release. R9.3 typed packet reused for two numeric anchors; no native AURA. Dual condition changes prompt and context, uses two neural calls vs one, so not matched-budget causal proof. Withholding is not a learned refusal. No raw retrieved document excerpts forwarded to neural model. Exact string match, not natural language quality."}
    (out/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print("OMNI_NIMB_DUAL_REPORT "+json.dumps(report,ensure_ascii=False),flush=True)
    return report
