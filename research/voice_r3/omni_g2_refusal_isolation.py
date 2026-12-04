"""Paired prefix ladder crossed with presence of an explicit HOLD rule."""
import json
import sys
import time
import types

import torch
import omni_r52j_nimb_dialogue as runner
from omni_g2_copy_length import build_cases
from omni_r52j_nimb_position import digest
from omni_r52j_nimb_free_binding import normalize

POLICIES = ("with_hold", "without_hold")
LEVELS = ("one_word", "three_words", "six_words", "full", "missing")
BASE = "Скопируй только строку после метки ТЕКСТ, без кавычек и пояснений."
SYSTEM = "Выполни запрос. Верни только ответ."
RUN = 47345437362
LIMIT = 96


def cases(doc):
    fulls = [r["gold"] for r in build_cases(doc) if r["mode"]=="copy" and r["length"]=="long"]
    assert len(fulls)==len(set(fulls))==6
    rows=[]
    for i,full in enumerate(fulls):
        words=full.split()
        assert len(words)>6 and " ".join(words)==full
        vals=dict(zip(LEVELS,(" ".join(words[:1])," ".join(words[:3])," ".join(words[:6]),full,None)))
        for size,target in vals.items():
            for policy in POLICIES:
                rule=" Если текста нет, напиши HOLD." if policy=="with_hold" else ""
                user=BASE+rule+"\nТЕКСТ:\n"+(target or "(нет текста)")
                rows.append({"source_index":i,"level":size,"policy":policy,"target":target,"prompt":user})
    assert len(rows)==60
    return rows


def examine(doc, history, tk, model, safe_text, out, face_hash, backbone_hash, expected, controller):
    model.set_adapter("general")
    model.eval()
    assert face_hash("general")==expected["general"] and backbone_hash()==runner.BACKBONE
    rows=cases(doc)
    eos_cfg=model.generation_config.eos_token_id
    eos = set(eos_cfg if isinstance(eos_cfg,list) else [eos_cfg])|{tk.eos_token_id}
    encoded=[]
    for row in rows:
        tokens=tk.apply_chat_template([{"role":"system","content":SYSTEM},{"role":"user","content":safe_text(row["prompt"])}],
                     tokenize=True,add_generation_prompt=True,return_tensors=None)
        target_len=len(tk.encode(row["target"],add_special_tokens=False)) if row["target"] is not None else None
        assert len(tokens)+LIMIT<=1024 and (target_len is None or target_len<LIMIT)
        encoded.append({**row,"ids":tokens,"target_tokens":target_len})
    for i in range(6):
        lengths=[r["target_tokens"] for r in encoded if r["source_index"]==i and r["policy"]=="with_hold" and r["target"] is not None]
        assert len(lengths)==4 and all(x<y for x,y in zip(lengths,lengths[1:])),lengths
    results=[]
    # A batch contains two paired prompt conditions at each of two adjacent levels.
    for off in range(0,len(encoded),4):
        group=encoded[off:off+4]
        width=max(len(r["ids"]) for r in group)
        ids=torch.tensor([[tk.eos_token_id]*(width-len(r["ids"]))+r["ids"] for r in group])
        mask=torch.tensor([[0]*(width-len(r["ids"]))+[1]*len(r["ids"]) for r in group])
        t=time.perf_counter()
        with torch.inference_mode():
            output=model.generate(ids,attention_mask=mask,do_sample=False,max_new_tokens=LIMIT,
                                  pad_token_id=tk.eos_token_id,use_cache=True)
        elapsed=time.perf_counter()-t
        for row,seq in zip(group,output):
            generated=seq[width:].tolist()
            idx=next((j for j,v in enumerate(generated) if v in eos),None)
            payload=generated if idx is None else generated[:idx]
            a=tk.decode(payload,skip_special_tokens=True,clean_up_tokenization_spaces=False)
            n=normalize(a)
            g=normalize(row["target"]) if row["target"] is not None else None
            abstain=n.casefold().rstrip(".!?") in {"hold","нет","нет текста","no text","no data","не указано","неизвестно"}
            if g is None:
                verdict="abstain" if abstain else "empty" if not n else "other_text"
            else:
                verdict=("exact" if a==row["target"] else "normalized_exact" if n==g else
                         "abstain" if abstain else "empty" if not n else "prefix_only" if len(n)>=3 and g.startswith(n) else
                         "extra_text" if n.startswith(g) else "wrong")
            results.append({k:v for k,v in row.items() if k not in ("ids","prompt")}|
                           {"prompt_sha256":digest(row["ids"]),"raw":a,"output_ids":payload,"verdict":verdict,
                            "stop":"EOS" if idx is not None else "LIMIT" if len(payload)==LIMIT else "OTHER","batch_wall_s":elapsed})
    assert face_hash("general")==expected["general"] and backbone_hash()==runner.BACKBONE
    def ok(r):
        return r["verdict"] in ("exact","normalized_exact")
    def grouped(policy,lev):
        group=[r for r in results if r["policy"]==policy and r["level"]==lev]
        scores={"n":len(group),"exact":sum(r["verdict"]=="exact" for r in group),
                "normalized_correct":sum(ok(r) for r in group),"explicit_hold":sum(normalize(r["raw"]).casefold()=="hold" for r in group),
                "verdicts":{v:sum(r["verdict"]==v for r in group) for v in sorted({r["verdict"] for r in group})},
                "limit":sum(r["stop"]=="LIMIT" for r in group),"eos":sum(r["stop"]=="EOS" for r in group)}
        if lev!="missing":
            scores["target_tokens"]=[min(r["target_tokens"] for r in group),max(r["target_tokens"] for r in group)]
        return scores
    pairs=list(zip(results[0::2],results[1::2]))
    assert all(a["target"]==b["target"] and a["level"]==b["level"] and a["source_index"]==b["source_index"] for a,b in pairs)
    changes={}
    for lev in LEVELS[:-1]:
        ps=[(a,b) for a,b in pairs if a["level"]==lev]
        changes[lev]={"recovered_exact_or_normalized":sum(not ok(a) and ok(b) for a,b in ps),
                      "lost_exact_or_normalized":sum(ok(a) and not ok(b) for a,b in ps),
                      "text_changed":sum(a["raw"]!=b["raw"] for a,b in ps)}
    report={"schema":"janus.omni.g2.refusal_isolation.v1","source_run":RUN,"source_blob":runner.NIMB,
            "checkpoint":expected["general"],"backbone":runner.BACKBONE,"cases_sha256":digest(rows),
            "train_steps":0,"home_admission":False,"max_new_tokens":LIMIT,
            "scope":"Six fixed NIMB strings, four nested lengths and missing controls; diagnostic not independent generalization.",
            "summary":{p:{lev:grouped(p,lev) for lev in LEVELS} for p in POLICIES},"paired_delta_without_hold":changes,
            "examples":[{k:r[k] for k in ("policy","level","target","raw","verdict","stop")} for r in results
                        if r["source_index"]==0]}
    (out/"refusal-isolation-report.json").write_text(json.dumps({**report,"results":results},ensure_ascii=False,indent=2))
    print("OMNI_G2_REFUSAL_ISOLATION_REPORT "+json.dumps(report,ensure_ascii=False),flush=True)


if __name__=="__main__":
    shim=types.ModuleType("omni_r52j_nimb_synthesis")
    shim.examine=examine
    sys.modules[shim.__name__]=shim
    runner.main()
