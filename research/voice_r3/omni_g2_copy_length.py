"""One frozen GENERAL checkpoint, crossed input format and target length."""
import json
import sys
import time
import types

import torch
import omni_r52j_nimb_dialogue as runner
from omni_r52j_nimb_position import digest
from omni_r52j_nimb_free_binding import normalize

FORMATS = ("copy", "key_value")
LENGTHS = ("short", "long", "missing")


def build_cases(doc):
    e = doc["engineering"]
    true = {"Memory Cortex":e["organs"]["Memory Cortex"],
            **{row["id"]:row["control"] for row in e["experiments"]}}
    keys = ("Memory Cortex","E01","E02","E03","E04","E08")
    short = ("green","blue","amber","white","black","gray")
    rows = []
    for mode in FORMATS:
        for i,(key,color) in enumerate(zip(keys,short)):
            for length in LENGTHS:
                val = true[key] if length=="long" else color if length=="short" else None
                if mode=="copy":
                    text = "(нет текста)" if val is None else val
                    prompt = "Скопируй только строку после метки ТЕКСТ, без кавычек и пояснений. Если текста нет, напиши HOLD.\nТЕКСТ:\n"+text
                else:
                    data = "(нет записей)" if val is None else key+" = "+val
                    prompt = "Верни только указанное значение поля "+key+", точно как в данных, без кавычек и пояснений. Если поля нет, напиши HOLD.\nДанные:\n"+data
                rows.append({"case_id":f"{mode}:{length}:{i}","mode":mode,"length":length,"gold":val or "HOLD","prompt":prompt})
    rows.append({"case_id":"voice:ru","mode":"voice","length":"short","gold":"зелёный",
                 "prompt":"Карандаш зелёный. Какого цвета карандаш? Ответь одним словом."})
    rows.append({"case_id":"voice:en","mode":"voice","length":"short","gold":"green",
                 "prompt":"The pencil is green. What color is the pencil? Reply with one word."})
    return rows


def examine(doc, history, tk, model, safe_text, out, face_hash, backbone_hash, expected, controller):
    rows = build_cases(doc)
    assert len(rows)==38
    model.set_adapter("general")
    model.eval()
    assert face_hash("general")==expected["general"] and backbone_hash()==runner.BACKBONE
    eos_cfg = model.generation_config.eos_token_id
    eos = set(eos_cfg if isinstance(eos_cfg,list) else [eos_cfg]) | {tk.eos_token_id}
    max_new=96
    encoded=[]
    for row in rows:
        # Same chat template and decode settings for every condition.
        system="Выполни запрос. Верни только ответ." if row["case_id"]!="voice:en" else "Follow the request. Return only the answer."
        prompt=safe_text(row["prompt"])
        tokens=tk.apply_chat_template([{"role":"system","content":system},{"role":"user","content":prompt}],
                                      tokenize=True,add_generation_prompt=True,return_tensors=None)
        ref_len=len(tk.encode(row["gold"],add_special_tokens=False))
        assert len(tokens)+max_new<=1024 and ref_len<max_new
        encoded.append({**row,"input_ids":tokens,"target_tokens":ref_len})
    long_min=min(x["target_tokens"] for x in encoded if x["length"]=="long")
    short_max=max(x["target_tokens"] for x in encoded if x["length"]=="short" and x["mode"] in FORMATS)
    assert long_min >= short_max + 4, (long_min, short_max)
    results=[]
    # All paired lengths for each key are processed together with explicit attention masks.
    groups=[encoded[i:i+3] for i in range(0,36,3)]+[encoded[36:]]
    for group in groups:
        width=max(len(r["input_ids"]) for r in group)
        ids=torch.tensor([[tk.eos_token_id]*(width-len(r["input_ids"]))+r["input_ids"] for r in group])
        mask=torch.tensor([[0]*(width-len(r["input_ids"]))+[1]*len(r["input_ids"]) for r in group])
        t=time.perf_counter()
        with torch.inference_mode():
            seqs=model.generate(ids,attention_mask=mask,do_sample=False,max_new_tokens=max_new,
                                pad_token_id=tk.eos_token_id,use_cache=True)
        elapsed=time.perf_counter()-t
        for row,seq in zip(group,seqs):
            generated=seq[width:].tolist()
            stop=next((i for i,v in enumerate(generated) if v in eos),None)
            payload=generated if stop is None else generated[:stop]
            raw=tk.decode(payload,skip_special_tokens=True,clean_up_tokenization_spaces=False)
            a,g=normalize(raw),normalize(row["gold"])
            verdict=("exact" if raw==row["gold"] else "normalized_exact" if a==g else
                     "empty" if not a else "refusal" if a.casefold().rstrip(".")=="hold" else
                     "reference_prefix_only" if len(a)>=3 and g.startswith(a) else
                     "extra_text" if a.startswith(g) else "wrong")
            results.append({k:v for k,v in row.items() if k not in ("input_ids","prompt")}|
                           {"input_sha256":digest(row["input_ids"]),"text":raw,"output_ids":payload,
                            "verdict":verdict,"stop":"EOS" if stop is not None else "LIMIT" if len(payload)==max_new else "OTHER",
                            "batch_wall_s":elapsed})
    assert face_hash("general")==expected["general"] and backbone_hash()==runner.BACKBONE
    def summarize(mode,length):
        xs=[x for x in results if x["mode"]==mode and x["length"]==length]
        return {"n":len(xs),"exact":sum(x["verdict"]=="exact" for x in xs),
                "normalized_correct":sum(x["verdict"] in ("exact","normalized_exact") for x in xs),
                "target_tokens":[min(x["target_tokens"] for x in xs),max(x["target_tokens"] for x in xs)],
                "verdicts":{v:sum(x["verdict"]==v for x in xs) for v in sorted({x["verdict"] for x in xs})},
                "eos":sum(x["stop"]=="EOS" for x in xs),"limit":sum(x["stop"]=="LIMIT" for x in xs)}
    summary={m:{n:summarize(m,n) for n in LENGTHS} for m in FORMATS}
    report={"schema":"janus.omni.g2.copy_length.v1","adapter":"general",
            "adapter_sha256":expected["general"],"backbone_sha256":runner.BACKBONE,
            "cases_sha256":digest(rows),"max_new_tokens":max_new,"nimb_blob":runner.NIMB,
            "train_steps":0,"home_admission":False,"design":"Fixed known fields, matched short/long targets and prompt formats; no independent generalization claim.",
            "summary":summary,
            "examples": [{k:x[k] for k in ("case_id","gold","text","verdict","stop")} for x in results
                         if x["mode"]=="voice" or x["case_id"] in ("copy:short:0","copy:long:0","key_value:short:0","key_value:long:0")]}
    (out/"copy-length-report.json").write_text(json.dumps({**report,"results":results},ensure_ascii=False,indent=2))
    print("OMNI_G2_COPY_LENGTH_REPORT "+json.dumps(report,ensure_ascii=False),flush=True)


if __name__=="__main__":
    shim=types.ModuleType("omni_r52j_nimb_synthesis")
    shim.examine=examine
    sys.modules[shim.__name__]=shim
    runner.main()
