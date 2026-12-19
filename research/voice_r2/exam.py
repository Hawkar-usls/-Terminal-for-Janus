"""Frozen native decoding experiment. No weight updates, no external model."""
import argparse, codecs, collections, hashlib, itertools, json, math, os, re, subprocess
from pathlib import Path
import torch
from functools import lru_cache
from janus_model.model import ByteTokenizer
from janus_model.train_registry import load_checkpoint

PIN="cbca8c18fd7df6959c3b3ea792fe2d0ba1549dfd"
WEIGHTS="06d7e6228ca9aef2dc58eb55fe1c805aa3b66e4f8fb90b0e946ce6af47b1a662"
SEED=20260901
BOS,EOS=256,257
BASE=dict(temperature=.75,top_p=1.,top_k=40,penalty=1.,ngram=0,minimum=0,safe=False,budget="rolling",template="native",memory=False)
def digest(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(p,x): Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding="utf-8")
def jsonl(p,rows):
    with Path(p).open("w",encoding="utf-8") as f:
        for r in rows: f.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+"\n")
def utfstate(data):
    dec=codecs.getincrementaldecoder("utf-8")("strict")
    dec.decode(data,final=False)
    return dec.getstate()[0]
@lru_cache(maxsize=8192)
def allowed(pending,remaining):
    # Each allowed byte must preserve a legal UTF8 prefix AND leave room to complete it.
    good=[]
    for i in range(256):
        try:
            p=utfstate(pending+bytes([i]))
            if p:
                width=2 if p[0]<224 else 3 if p[0]<240 else 4
                if width-len(p)>remaining-1: continue
            good.append(i)
        except UnicodeDecodeError: pass
    return good
def utferr(data):
    n=0; pos=0
    while pos<len(data):
        try: data[pos:].decode("utf-8");break
        except UnicodeDecodeError as e:
            n+=e.end-e.start;pos+=e.end
    return n
def pack(q,profile):
    facts=["Контекст:128.","Токены:байты."] if profile["memory"] else []
    original="Q:"+q+"\nJANUS:"
    packed=original
    injected=[]
    if profile["template"]=="ru":
        candidate="Янус. Ответ по-русски.\n"+original
        if len(ByteTokenizer.encode(candidate,bos=True))<=80: packed=candidate
    for fact in facts:
        candidate=fact+"\n"+packed
        if len(ByteTokenizer.encode(candidate,bos=True))<=80:
            packed=candidate;injected.append(fact)
    ids=ByteTokenizer.encode(packed,bos=True)
    budget=profile["budget"]
    limit=64 if budget=="rolling" else 48
    if budget=="adaptive": limit=min(limit,128-len(ids))
    if budget=="strict" and len(ids)>80: limit=0
    if len(ids)>128: limit=0
    return packed,ids,limit,injected
def ban_ngrams(ids,n):
    if not n or len(ids)<n-1:return []
    tail=ids[-(n-1):]
    return [ids[i+n-1] for i in range(len(ids)-n+1) if ids[i:i+n-1]==tail]
def step(model,seq,profile,generated,pending,remaining,trace=True):
    with torch.inference_mode():
        logits,_=model(torch.tensor([seq[-128:]],dtype=torch.long))
    raw=logits[0,-1].float()
    scaled=raw/max(.05,profile["temperature"])
    rawprob=raw.softmax(-1)
    if profile["penalty"]!=1:
        for i in set(generated):
            scaled[i]=scaled[i]/profile["penalty"] if scaled[i]>0 else scaled[i]*profile["penalty"]
    if profile["safe"]:
        mask=torch.zeros(258,dtype=torch.bool)
        mask[allowed(pending,min(remaining,4))]=True
        mask[EOS]=not pending and len(generated)>=profile["minimum"]
        scaled=scaled.masked_fill(~mask,float("-inf"))
    elif len(generated)<profile["minimum"]: scaled[EOS]=float("-inf")
    for i in ban_ngrams(generated,profile["ngram"]):scaled[i]=float("-inf")
    if profile["top_k"]:
        v,_=torch.topk(scaled,min(profile["top_k"],258))
        scaled=scaled.masked_fill(scaled<v[-1],float("-inf"))
    if profile["top_p"]<1:
        values,indices=torch.sort(scaled,descending=True)
        probs=values.softmax(-1)
        remove=probs.cumsum(-1)-probs>=profile["top_p"]
        scaled[indices[remove]]=float("-inf")
    if not torch.isfinite(scaled).any():return None,None
    probs=scaled.softmax(-1)
    token=int(torch.multinomial(probs,1).item())
    if not trace:return token,None
    vals,idx=torch.topk(rawprob,5)
    entropy=lambda p:float(-(p*p.clamp_min(1e-30).log()).sum())
    trace=dict(token=token,raw_p=float(rawprob[token]),sampling_p=float(probs[token]),
        raw_eos_p=float(rawprob[EOS]),sampling_eos_p=float(probs[EOS]),raw_entropy=entropy(rawprob),
        sampling_entropy=entropy(probs),raw_top5=[[int(i),float(v)] for i,v in zip(idx,vals)],
        input_evicted=max(0,len(seq)-128),context_tokens=seq[-128:])
    return token,trace
def run(model,row,p,trace=True):
    packed,ids,limit,facts=pack(row["question"],p)
    torch.manual_seed(SEED);g=[];t=[];pending=b""
    stop="HOLD_CONTEXT_BUDGET" if limit<=0 else "MAX_NEW_TOKENS"
    for j in range(max(0,limit)):
        tok,record=step(model,ids+g,p,g,pending,limit-j,trace)
        if tok is None:stop="HOLD_NO_LEGAL_TOKEN";break
        g.append(tok)
        if trace:t.append(record)
        if tok==EOS:stop="EOS";break
        if p["safe"]:pending=utfstate(pending+bytes([tok]))
    data=bytes(i for i in g if i<256)
    invalid=utferr(data)
    text=data.decode("utf-8",errors="replace") # diagnostic only
    final=data.decode("utf-8") if stop=="EOS" and not invalid and data and text.strip() and "\ufffd" not in text else None
    return dict(id=row["id"],question=row["question"],packed=packed,input_tokens=ids,generated_tokens=g,raw_hex=data.hex(),
      diagnostic_text=text,final_text=final,stop=stop,truncated=stop=="MAX_NEW_TOKENS",invalid_bytes=invalid,bytes=len(data),
      first_overflow=len(ids)>128,any_overflow=len(ids)+len(g)>128,evicted=max(0,len(ids)+len(g)-128),
      reserve=limit,injected=facts,profile=p,trace=t,seed=SEED,weights=WEIGHTS,source=PIN)
def grams(s,n):return list(zip(*(s[i:] for i in range(n))))
def words(s):return set(re.findall(r"[а-яёa-z0-9]{3,}",s.lower()))
def metrics(rows):
    count=len(rows); ds=[]; rep=[]; qa=[]; tails=[]
    for r in rows:
        g=[i for i in r["generated_tokens"] if i<256]
        b=grams(g,2);f=grams(g,4)
        ds.append(len(set(b))/len(b) if b else 0)
        rep.append(1-len(set(f))/len(f) if f else 1)
        q=words(r["question"]);a=words(r["diagnostic_text"])
        qa.append(len(q&a)/math.sqrt(len(q)*len(a)) if q and a else 0)
        if len(g)>=27:tails.append(tuple(g[-27:]))
    freq=collections.Counter(tails); entropy=-sum(v/len(tails)*math.log2(v/len(tails)) for v in freq.values()) if tails else 0
    m=dict(UTF8_ERR=sum(r["invalid_bytes"] for r in rows)/max(1,sum(r["bytes"] for r in rows)),
      EOS_RATE=sum(r["stop"]=="EOS" for r in rows)/count,TRUNCATED_RATE=sum(r["truncated"] for r in rows)/count,
      CONTEXT_OVERFLOW_RATE=sum(r["first_overflow"] for r in rows)/count,
      ANY_CONTEXT_OVERFLOW_RATE=sum(r["any_overflow"] for r in rows)/count,
      DISTINCT_2=sum(ds)/count,REP_4=sum(rep)/count,LAST27_ENTROPY=entropy,TAIL27_COVERAGE=len(tails)/count,
      TAIL27_COLLISION_PAIRS=sum(v*(v-1)//2 for v in freq.values()),
      QA_OVERLAP=sum(qa)/count,QA_METHOD="binary keyword cosine, Unicode regex length>=3",
      HOLD_RATE=sum(r["stop"].startswith("HOLD") for r in rows)/count,
      FINAL_RATE=sum(r["final_text"] is not None for r in rows)/count,
      REPLACEMENT_CHAR_RATE=sum("\ufffd" in r["diagnostic_text"] for r in rows)/count)
    m["SCORE"]=.3*(1-m["UTF8_ERR"])+.2*m["EOS_RATE"]+.2*(1-m["REP_4"])+.15*m["DISTINCT_2"]+.15*m["QA_OVERLAP"]
    return m
def pairs(rows):
    out=[]
    for a,b in itertools.combinations(rows,2):
        x,y=a["generated_tokens"],b["generated_tokens"];n=min(len(x),len(y));k=0
        while k<n and x[k]==y[k]:k+=1
        suffix=0
        while suffix<n and x[-1-suffix]==y[-1-suffix]:suffix+=1
        out.append(dict(pair=[a["id"],b["id"]],first_divergence=k,late_divergence=bool(n and k/n>.5),shared_suffix=suffix))
    return out
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--brain",required=True);ap.add_argument("--corpus",required=True);ap.add_argument("--out",required=True);ap.add_argument("--baseline-only",action="store_true")
    a=ap.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True);corpus=json.loads(Path(a.corpus).read_text())
    brain=Path(a.brain);cp=brain/"janus_model/checkpoints/promoted.pt"
    assert subprocess.check_output(["git","-C",str(brain),"rev-parse","HEAD"],text=True).strip()==PIN
    assert digest(cp)==WEIGHTS
    model,_=load_checkpoint(cp,expected_sha256=WEIGHTS);model.eval();torch.set_num_threads(2)
    assert model.config.context_length==128
    dump(out/"config.json",dict(seed=SEED,brain=PIN,weights=WEIGHTS,torch=torch.__version__,code_sha256=digest(__file__),corpus_sha256=digest(a.corpus),config=model.config.to_dict(),external_llm=False,training=False))
    history=[]
    def evaluate(name,p,previous=None,extra_gate=True):
        rows=[run(model,r,p) for r in corpus]
        m=metrics(rows);jsonl(out/(name+".jsonl"),rows)
        improved=previous is not None and m["SCORE"]>previous["SCORE"] and m["HOLD_RATE"]==0
        history.append(dict(phase=name,metrics=m,profile=p,score_improved_vs_experimental_predecessor=improved,admission="NOT_ADMITTED_EXPERIMENTAL_ONLY"))
        dump(out/"phase_metrics.json",history)
        print(name,json.dumps(m),flush=True)
        return rows,m
    baseline,bm=evaluate("baseline",BASE)
    reg=[]
    for old,new in zip(corpus[:2],baseline[:2]):
        hist=old["historical"]["results"][0]
        reg.append(dict(id=old["id"],input_exact=hist["prompt_tokens"]==new["input_tokens"],output_exact=hist["generated_token_ids"]==new["generated_tokens"],historical=hist))
    dump(out/"historical_replay.json",reg)
    if a.baseline_only:
        assert digest(cp)==WEIGHTS
        return
    p1=dict(BASE,safe=True)
    r1,m1=evaluate("phase1_utf8_eos",p1,bm)
    # Explicit strict budget vs lossless adaptive reservation; no hidden truncation.
    strict=dict(p1,budget="strict");evaluate("phase2_strict_80_48",strict,m1)
    p2=dict(p1,budget="adaptive")
    r2,m2=evaluate("phase2_adaptive",p2,m1)
    # Full 108 profiles. Keep all per-question raw outputs and full traces for selected profile.
    grid=[];best=None
    for temp,top,pen,ng,mn in itertools.product([.5,.7,.9],[.85,.9,.95],[1.,1.1,1.15],[0,3],[0,8]):
        p=dict(p2,temperature=temp,top_p=top,penalty=pen,ngram=ng,minimum=mn)
        rr=[run(model,r,p,trace=False) for r in corpus];mm=metrics(rr)
        entry=dict(profile=p,metrics=mm,rows=rr)
        grid.append(entry)
        if best is None or mm["SCORE"]>best["metrics"]["SCORE"]:best=entry
        jsonl(out/"sweep.jsonl",grid)
    r3,m3=evaluate("phase3_selected",best["profile"],m2)
    p4=dict(best["profile"],template="ru")
    ra,ma=evaluate("phase4_template",p4,m3)
    rb,mb=evaluate("phase4_memory_fixture",dict(p4,memory=True),ma)
    # Static checkpoint facts are fixtures, NOT Memory Cortex retrieval.
    best4=p4 if ma["SCORE"]>=mb["SCORE"] else dict(p4,memory=True)
    m4=ma if ma["SCORE"]>=mb["SCORE"] else mb
    r5,m5=evaluate("phase5_anti_collapse",dict(best4,penalty=1.15,ngram=3),m4)
    for name,rs in [("baseline",baseline),("phase1",r1),("phase2",r2),("phase3",r3),("phase4a",ra),("phase4b",rb),("phase5",r5)]:
        dump(out/(name+"_pairs.json"),pairs(rs))
    dump(out/"manual_review.json",[{k:r[k] for k in ("id","question","final_text","diagnostic_text","stop")}|{"coherence_1_to_5":None} for r in r5])
    assert digest(cp)==WEIGHTS
    # Independent acceptance ledger: a failed phase never replaces the accepted reference.
    reference=bm;ledger=[]
    candidates=[("phase1_utf8_eos",m1,m1["UTF8_ERR"]==0 and m1["REPLACEMENT_CHAR_RATE"]==0 and m1["EOS_RATE"]>=.95 and m1["TRUNCATED_RATE"]<=.05),
      ("phase2_adaptive",m2,False), # strict 80/48 is mandatory and impossible for unchanged R2
      ("phase3_selected",m3,m3["DISTINCT_2"]>=bm["DISTINCT_2"] and m3["EOS_RATE"]>=bm["EOS_RATE"] and bm["REP_4"]>0 and m3["REP_4"]<=.7*bm["REP_4"]),
      ("phase4_template",ma,False),("phase4_memory_fixture",mb,False), # no live Cortex proof
      ("phase5_anti_collapse",m5,m5["TAIL27_COVERAGE"]==1 and m5["TAIL27_COLLISION_PAIRS"]==0 and m5["LAST27_ENTROPY"]>0)]
    prerequisites=True
    for name,m,gate in candidates:
        accepted=prerequisites and gate and m["SCORE"]>reference["SCORE"] and m["HOLD_RATE"]==0
        ledger.append(dict(phase=name,accepted=accepted,gate=gate,reference_score=reference["SCORE"],candidate_score=m["SCORE"],decision="ACCEPT_EXPERIMENTAL" if accepted else "ROLLBACK_OR_HOLD"))
        if accepted:reference=m
        prerequisites=prerequisites and accepted
    dump(out/"admission_ledger.json",ledger)
    dump(out/"verdict.json",dict(status="NO_GO_PENDING_MANUAL_AND_MEMORY_CORTEX_EXAM",historical_exact=all(x["input_exact"] and x["output_exact"] for x in reg),
        reason=["strict 80/48 cannot retain R2","adaptive R2 tail limited","memory fixture not live Cortex","manual coherence not evaluated","sweep uses same development corpus; fresh blind exam needed"],
        phase1_gate=m1["UTF8_ERR"]==0 and m1["EOS_RATE"]>=.95 and m1["TRUNCATED_RATE"]<=.05,
        phase3_gate=m3["DISTINCT_2"]>=bm["DISTINCT_2"] and m3["EOS_RATE"]>=bm["EOS_RATE"] and bm["REP_4"]>0 and m3["REP_4"]<=.7*bm["REP_4"],
        final_numeric_gate=m5["UTF8_ERR"]==0 and m5["EOS_RATE"]>=.95 and m5["ANY_CONTEXT_OVERFLOW_RATE"]==0 and bm["REP_4"]>0 and m5["REP_4"]<=.7*bm["REP_4"] and m5["TAIL27_COVERAGE"]==1 and m5["TAIL27_COLLISION_PAIRS"]==0 and m5["LAST27_ENTROPY"]>0 and m5["QA_OVERLAP"]>bm["QA_OVERLAP"]))
if __name__=="__main__":main()
