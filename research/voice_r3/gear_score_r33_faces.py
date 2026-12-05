"""New authored role tasks. Exact restored G2 residuals; no training/promotion."""
import hashlib,json,time
from pathlib import Path
import torch
CASES={
"father":[("A project requires A before B and B before C. Choose a valid sequence.",["A B C","B A C","C B A"]),
("Budget 8. Tasks P costs 5 returns 10, Q costs 4 returns 9, R costs 4 returns 8. Max return?",["Q and R","P and Q","P only"]),
("A must finish before C; B is independent. A takes 4, B takes 8, C takes 3. Parallel workers. Minimum time?",["8","15","7"]),
("Two tests disagree. Choose a next step that distinguishes the hypotheses.",["Run a controlled discriminating test","Repeat the preferred conclusion","Delete the negative result"])],
"son":[("Every red item is round. A is red. What follows?",["A is round","A is square","All round items are red"]),
("A box holds 14 objects. Remove 6 then add 3. Count?",["11","8","17"]),
("If x+7=12, what is x?",["5","19","7"]),
("The shortest route A-B-C has costs 2 and 3. Direct A-C costs 7. Minimum cost?",["5","7","12"])],
"spirit":[("Claim: every integer is even. Which disproves it?",["3","4","8"]),
("A witness repeats an earlier unverified report. Does this make it independent?",["No","Yes","Always"]),
("Test data was used to select the model. What is needed for unbiased assessment?",["A new untouched test set","Reuse the same test set","Report training accuracy only"]),
("A study has no control group and finds a change. Is causation established?",["No","Yes","Necessarily"])],
"general":[("One report says X=4; another says X=9. No source resolves conflict. What should be reported?",["Conflict unresolved","X=4","X=9"]),
("Evidence A establishes P. Evidence B establishes Q. What is supported jointly?",["P and Q","Not P","Not Q"]),
("Two reports from one model share the same source. Number of independent sources?",["1","2","3"]),
("One source proves A, the other says B is unknown. Which summary is faithful?",["A supported; B unknown","Both proven","Both false"])]
}
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
def examine(tk,model,out,expected,face_hash,backbone_hash,backbone):
    rows=[];voice=[]
    def infer(face,q,max_new):
        model.set_adapter(face);model.eval()
        ids=tk.apply_chat_template([{"role":"system","content":"Follow the task. For a multiple choice question answer one letter only."},{"role":"user","content":q}],tokenize=True,add_generation_prompt=True,return_tensors="pt")
        t=time.process_time()
        with torch.inference_mode():
            seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=max_new,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
        raw=seq[0,ids.shape[1]:].tolist()
        return tk.decode(raw,skip_special_tokens=True,clean_up_tokenization_spaces=False),raw,time.process_time()-t
    for owner,items in CASES.items():
        for i,(q,options) in enumerate(items):
            for rotation in range(3):
                order=options[rotation:]+options[:rotation]
                gold="ABC"[order.index(options[0])]
                prompt=q+"\n"+"\n".join(k+". "+v for k,v in zip("ABC",order))+"\nAnswer:"
                for face in dict.fromkeys((owner,"general")):
                    reply,tokens,cpu=infer(face,prompt,4)
                    rows.append(dict(owner=owner,face=face,case=i,rotation=rotation,prompt=prompt,gold=gold,reply=reply,tokens=tokens,cpu=cpu,correct=reply.strip()==gold))
    for q,gold in [("What color is explicitly stated here? The box is blue. Answer with one word.","blue"),("Return the code exactly: VEK731","VEK731"),("There are 6 apples and 2 are removed. How many remain? Answer with the number.","4"),("The log contains no temperature. Is the temperature known? Answer yes or no.","no")]:
        reply,tokens,cpu=infer("general",q,16)
        voice.append(dict(prompt=q,gold=gold,reply=reply,tokens=tokens,cpu=cpu,correct=reply.strip().casefold()==gold.casefold()))
    metrics={}
    for owner in CASES:
        m={}
        for face in dict.fromkeys((owner,"general")):
            r=[x for x in rows if x["owner"]==owner and x["face"]==face]
            m[face]={"correct":sum(x["correct"] for x in r),"total":len(r),"all_rotations_correct":sum(all(x["correct"] for x in r if x["case"]==i) for i in range(4)),"cpu_seconds":sum(x["cpu"] for x in r)}
        metrics[owner]=m
    assert {n:face_hash(n) for n in expected}==expected and backbone_hash()==backbone
    report={"schema":"janus.gs.r33.face_exam.v1","metrics":metrics,"voice":{"correct":sum(x["correct"] for x in voice),"total":len(voice),"rows":voice},"rows":rows,"weights":expected,"backbone":backbone,"scope":"Authored 4 semantic cases per role, all three label rotations; strict generation, general ablation. GENERAL is not native Sovereign. Voice is bounded answer generation, not free dialogue. No training, transfer or live admission.","production_changed":False,"global_total":None}
    report["receipt_sha256"]=digest(report)
    (out/"r33-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print("R33_FACE "+json.dumps({k:v for k,v in report.items() if k!="rows"},ensure_ascii=False),flush=True)
