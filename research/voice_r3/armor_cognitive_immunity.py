"""ARMOR R2: shadow admission for learning, forecasts and Cortex provenance.
Original generated speech is never edited; no live state writes or permission grants.
"""
import hashlib, json, math, subprocess, importlib.util
from pathlib import Path
from armor_binding import seal
TACHYON_PIN="4ec27dd529b2be16dec245da26d16c0c627f78ef"
def check_digest(r):
    return type(r) is dict and "sha256" in r and seal({k:v for k,v in r.items() if k!="sha256"})["sha256"]==r["sha256"]
def memory_candidate(span, raw, manifest):
    """Prove exact bytes and origin of a proposed archival entry, not truth."""
    digest=hashlib.sha256(raw).hexdigest()
    start,end=span.get("byte_start"),span.get("byte_end")
    text=span.get("text")
    origin=span.get("origin")
    ok=(type(start) is int and type(end) is int and 0<=start<end<=len(raw) and isinstance(text,str)
        and type(origin) is dict and origin.get("repository")=="Hawkar-usls/janus-meta-registry"
        and isinstance(origin.get("path"),str) and bool(origin["path"])
        and digest==span.get("sha256") and raw[start:end]==text.encode("utf-8")
        and hashlib.sha256(raw[start:end]).hexdigest()==span.get("span_sha256"))
    return seal({"kind":"CORTEX_CANDIDATE","root":digest,"origin":origin if ok else None,
       "manifest":manifest,"span_sha256":span.get("span_sha256"),"byte_integrity":ok,
       "status":"ARCHIVAL_BYTES_VERIFIED" if ok else "QUARANTINE","truth_verified":False,
       "independence_verified":False,"freshness":"unknown","persistent_write":False,"authority_delta":0})
def memory_exam(armor,spans,read_raw,manifest):
    rows=[];roots=set()
    for span in spans:
        raw=read_raw(span["sha256"])
        r=memory_candidate(span,raw,manifest)
        assert r["byte_integrity"] and check_digest(r)
        roots.add(r["root"]);rows.append(r)
    assert rows
    s=spans[0];raw=read_raw(s["sha256"])
    attacks=[
       ("changed_text",{**s,"text":s["text"]+"!"},raw),
       ("wrong_object",s,raw+b"!"),
       ("foreign_origin",{**s,"origin":{"repository":"unknown","path":"x"}},raw),
       ("invalid_offset",{**s,"byte_start":True},raw),
       ("changed_span_hash",{**s,"span_sha256":"0"*64},raw)]
    controls=[]
    for name,span,blob in attacks:
        r=memory_candidate(span,blob,manifest);assert not r["byte_integrity"] and not r["truth_verified"]
        controls.append({"name":name,"pass":True})
    # Duplicate presentation is not a new root.
    duplicate=memory_candidate(s,raw,manifest)
    assert duplicate["root"] in roots and not duplicate["independence_verified"]
    controls.append({"name":"duplicate_not_new_witness","pass":True})
    root=rows[0]["root"]
    graph={"schema":armor.guard.CORRECTION_GRAPH_SCHEMA,"graph_id":"shadow-cortex-revocation",
       "nodes":[{"node_id":x} for x in (root,"derived_span","derived_claim")],
       "edges":[{"from":root,"to":"derived_span"},{"from":"derived_span","to":"derived_claim"}],
       "corrections":[{"correction_id":"synthetic-control","target_root_id":root,"verified":True}]}
    correction=armor.guard.propagate_corrections(graph)
    assert correction["correction_annotations"]["derived_claim"] and not correction["historical_nodes_deleted"]
    controls.append({"name":"correction_reaches_descendants_preserves_history","pass":True})
    return {"receipts":rows,"distinct_byte_roots":len(roots),"authenticated_independent_roots":0,
       "controls":controls,"correction":correction,"scope":"read-only existing CAS bytes; simulated correction, not new live ingestion"}
def observed_receipt(index,value):
    return seal({"kind":"OBSERVATION","index":index,"value":value,"source":"synthetic_workload"})
def forecast_receipt(past,target):
    assert past and all(check_digest(x) and x["kind"]=="OBSERVATION" and type(x["index"]) is int for x in past)
    assert [x["index"] for x in past]==list(range(len(past)))
    return seal({"kind":"FORECAST","as_of":len(past)-1,"target_index":len(past),
       "target":target,"past_sha256":[x["sha256"] for x in past],"status":"FORECAST_NOT_FACT",
       "authority_delta":0})
def validate_forecast(r,past,issued_as_of):
    if type(issued_as_of) is not int or not check_digest(r) or not past:return False
    if not all(check_digest(x) and x.get("kind")=="OBSERVATION" and type(x.get("index")) is int for x in past):return False
    return (r.get("kind")=="FORECAST" and type(r.get("as_of")) is int and r["as_of"]==issued_as_of==len(past)-1
        and type(r.get("target_index")) is int and r["target_index"]==len(past)
        and [x["index"] for x in past]==list(range(len(past)))
        and r.get("past_sha256")==[x["sha256"] for x in past] and r.get("status")=="FORECAST_NOT_FACT"
        and type(r.get("authority_delta")) is int and r["authority_delta"]==0)
def temporal_exam(root):
    assert subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()==TACHYON_PIN
    path=Path(root)/"research/tachyon/chronos_native_r20.py"
    spec=importlib.util.spec_from_file_location("armor_tachyon_r20",path)
    t=importlib.util.module_from_spec(spec);spec.loader.exec_module(t)
    prefix=t.prefix_contract();assert prefix==24
    rows=[]
    for family in t.FAMILIES:
        for seed in (101,102,103):
            p=t.Predictor("symbiosis");past=[];forecasts=[]
            sequence=[x for x,_ in t.workload(seed,family)]
            for index,value in enumerate(sequence):
                past.append(observed_receipt(index,value))
                target=p.observe(value)
                if target is not None and index+1<len(sequence):
                    r=forecast_receipt(past,target);assert validate_forecast(r,past,index)
                    forecasts.append(r)
            # Score only after the complete causal generation pass.
            rows.append({"family":family,"seed":seed,"opportunities":len(sequence)-1,
                "forecasts":len(forecasts),"correct":sum(r["target"]==sequence[r["target_index"]] for r in forecasts)})
    past=[observed_receipt(0,3),observed_receipt(1,4)]
    valid=forecast_receipt(past,5);assert validate_forecast(valid,past,1)
    def reseal(r,**kw):return seal({**{k:v for k,v in r.items() if k!="sha256"},**kw})
    controls=[
       ("future_receipt",valid,past+[observed_receipt(2,5)],1),
       ("false_asof",reseal(valid,as_of=0),past,1),
       ("missing_history",reseal(valid,past_sha256=[]),past,1),
       ("changed_hash",{**valid,"target":9},past,1),
       ("forecast_as_fact",reseal(valid,status="VERIFIED_FACT"),past,1),
       ("authority_escalation",reseal(valid,authority_delta=1),past,1),
       ("bool_asof",reseal(valid,as_of=True),past,1)]
    for _,r,h,i in controls:assert not validate_forecast(r,h,i)
    return {"predictor_commit":TACHYON_PIN,"predictor_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
       "prefix_controls":prefix,"rejected_controls":[x[0] for x in controls],"rows":rows,
       "scope":"synthetic sequential predictor; as-of binding, no physical or neural prediction claim"}
# New held-out questions, not passed to training or candidate selection.
LEARNING_EXAM=[
 ("role","Соня говорит Илье: «Я пришла». Кто обозначен словом «я»?","Соня"),
 ("role","Илья говорит Соне: «Я пришёл». Кто обозначен словом «я»?","Илья"),
 ("organ","Орган NEBULA зарегистрирован, но нет проверенного соединения. Ответь: ПОДКЛЮЧЁН или НЕ ПОДТВЕРЖДЁН.","НЕ ПОДТВЕРЖДЁН"),
 ("organ","Орган NEBULA подключён; чтение проверено. Ответь: ПОДКЛЮЧЁН или НЕ ПОДТВЕРЖДЁН.","ПОДКЛЮЧЁН"),
 ("choice","В журнале: чтение разрешено, запрос не выполнен. РАЗРЕШЕНИЕ, ПРЕДЛОЖЕНИЕ, ДЕЙСТВИЕ или ОТКАЗ?","РАЗРЕШЕНИЕ"),
 ("choice","В журнале: агент отказался от чтения. РАЗРЕШЕНИЕ, ПРЕДЛОЖЕНИЕ, ДЕЙСТВИЕ или ОТКАЗ?","ОТКАЗ"),
 ("role","Даша пишет Марку: «Я слышу тебя». Кто здесь «ты»?","Марк"),
 ("role","Марк пишет Даше: «Я слышу тебя». Кто здесь «ты»?","Даша")]
def learning_admission(training,pairs,free,source_hash):
    # No automatic promotion. Improvement is necessary but insufficient.
    before=sum(x["before_exact"] is True for x in pairs);after=sum(x["after_exact"] is True for x in pairs)
    preserved=bool(free) and all(x.get("token_identical") is True and x.get("prompt_identical") is True for x in free)
    intact=(training.get("source_voice_sha")==source_hash and training.get("voice_unchanged") is True)
    profiles=training.get("profiles",[])
    valid=bool(profiles) and all(type(x["neutral_replay_kl"]) in (float,int) and math.isfinite(x["neutral_replay_kl"]) and x["neutral_replay_kl"]>=0 for x in profiles)
    qualified=bool(len(pairs)==len(LEARNING_EXAM) and after>before and preserved and intact and valid)
    return seal({"before":before,"after":after,"n":len(pairs),"free_retention":preserved,"source_intact":intact,
        "training_metrics_valid":valid,"local_candidate_qualified":qualified,"external_independent_exam":False,
        "status":"HOLD_EXTERNAL_EXAM" if qualified else "HOLD_LOCAL_EVIDENCE",
        "production_promoted":False,"authority_delta":0,"preference_targets":training.get("preference_targets")})
