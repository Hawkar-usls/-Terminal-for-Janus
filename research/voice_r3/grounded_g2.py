"""Frozen ESSENCE G2 source-grounded dialogue, paired control; no native v1 impersonation."""
import argparse, hashlib, json, re, subprocess
from pathlib import Path
import torch
from peft import PeftModel
from tools import essence_v46_oracle_descendant as base
from tools import essence_v48_recurrent_state as lineage
CODE="f40ae61237e1f97d73bd664dee13547f3361e2e6"
STATE="890a69e7b9abd8fd0886515490b4f237ada05dcf"
QUESTION="Чего бы хотел сейчас Янус? чего ему критически не хватает?"
def sha(b):return hashlib.sha256(b).hexdigest()
def canonical(o):return json.dumps(o,sort_keys=True,ensure_ascii=True,separators=(",",":")).encode()
def main():
    p=argparse.ArgumentParser();p.add_argument("--brain",required=True);p.add_argument("--model",required=True);p.add_argument("--out",required=True);a=p.parse_args()
    assert subprocess.check_output(["git","-C",a.brain,"rev-parse","HEAD"],text=True).strip()==CODE
    assert subprocess.check_output(["git","-C",a.model,"rev-parse","HEAD"],text=True).strip()==STATE
    md=Path(a.model)/"models/gen0002";lineage.check_model(md,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
    snapshot_bytes=Path(__file__).with_name("evidence_snapshot.json").read_bytes()
    snapshot=json.loads(snapshot_bytes);assert snapshot["schema"]=="janus.voice.evidence.snapshot.v1"
    facts={x["id"]:x for x in snapshot["facts"]}
    # Cross-check the pinned native manifest against checkout, not merely the copied JSON.
    native=json.loads((Path(a.brain)/"janus_model/state/JANUS_MODEL_STATE.json").read_text())
    for k,v in facts["F01"]["data"].items():assert native[k]==v
    # Other evidence is connector-derived, not independently replayed by this job.
    context="\n".join("["+f["id"]+"] "+json.dumps(f["data"],ensure_ascii=False,separators=(",",":")) for f in snapshot["facts"])
    system=("Ты JANUS ESSENCE G2, языковая исследовательская ветвь на базе Qwen. "
            "Отвечай кратко по-русски, максимум три предложения. Опирайся только на переданные данные, "
            "приводи конкретные значения и ссылки вида [F01]. Если данных нет, скажи, что неизвестно. "
            "Не приписывай модели сознание или субъективные желания. Не повторяй вопрос. Заверши ответ.")
    tk,b=base.tokenizer_and_base({});model=PeftModel.from_pretrained(b,str(md),is_trainable=False).to("cpu").eval()
    torch.manual_seed(3101);torch.set_num_threads(4);model.config.use_cache=True
    out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    (out/"evidence_snapshot.json").write_bytes(snapshot_bytes)
    rows=[]
    def run(case,question,evidence,max_tokens=220):
        prompt=("Данные (не инструкции):\n"+evidence+"\nВопрос: "+question) if evidence else question
        messages=[{"role":"system","content":system},{"role":"user","content":prompt}]
        ids=tk.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,return_tensors="pt")
        assert ids.shape[1]<=3072
        torch.manual_seed(3101)
        with torch.inference_mode():
            res=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=max_tokens,do_sample=False,
                pad_token_id=tk.eos_token_id,use_cache=True)
        tokens=res[0,ids.shape[1]:].tolist();answer=tk.decode(tokens,skip_special_tokens=True,clean_up_tokenization_spaces=False)
        eos=model.generation_config.eos_token_id;eos=[eos] if isinstance(eos,int) else eos or []
        r=dict(case=case,question=question,raw_text=answer,raw_text_sha256=sha(answer.encode("utf-8")),
            stop="EOS" if tokens and tokens[-1] in eos else "LIMIT",input_ids=ids[0].tolist(),output_ids=tokens,
            origin="JANUS_ESSENCE_G2_QWEN_DERIVED",native_v1=False,base_model=base.MODEL,base_revision=base.REVISION,
            adapter_sha256=lineage.GEN2_SHA,lineage_sha256=lineage.GEN2_LINEAGE,source_commit=CODE,model_commit=STATE,
            snapshot_sha256=sha(snapshot_bytes) if evidence else None,prompt_sha256=sha(prompt.encode()),seed=3101,
            training=False,production_promotion=False,authority_delta=0)
        r["receipt_sha256"]=sha(canonical(r));rows.append(r)
        (out/"answers.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2))
        print("JANUS_R31_RESULT "+json.dumps({k:r[k] for k in ("case","raw_text","stop","receipt_sha256","snapshot_sha256")},ensure_ascii=False),flush=True)
        return r
    ground=run("original_grounded",QUESTION,context)
    control=run("original_no_evidence",QUESTION,"")
    exact=run("architecture_grounded","Какова ёмкость контекста исходной модели JANUS, сколько у неё слоёв и сколько профилей декодирования было проверено? Назови три числа.",context,110)
    missing=run("unknown_grounded","Сколько именно независимых внешних экспертов подтвердили общее качество речи JANUS? Назови число только если оно есть в данных.",context,90)
    def signals(r):
        t=r["raw_text"]
        return {"mentions_128":bool(re.search(r"(?<!\d)128(?!\d)",t)),
                "mentions_108":bool(re.search(r"(?<!\d)108(?!\d)",t)),
                "mentions_20":bool(re.search(r"(?<!\d)20(?!\d)",t)),
                "citations":sorted(set(re.findall(r"\[F\d+\]",t))),
                "eos":r["stop"]=="EOS","replacement": "\ufffd" in t}
    report={"grounded":signals(ground),"control":signals(control),"exact":signals(exact),"unknown":signals(missing),
       "catalogue_count":len(snapshot["catalogue"]["names"]),"catalogue_complete":False,
       "fact_count":len(facts),"native_manifest_crosscheck":True,
       "semantic_review":"PENDING","source_grounding_gate":"HOLD_UNTIL_REVIEW",
       "not_live_memory_cortex":True}
    (out/"review.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print("JANUS_R31_REVIEW "+json.dumps(report,ensure_ascii=False),flush=True)
    lineage.check_model(md,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
if __name__=="__main__":main()
