"""Position-controlled diagnostic of the exact prior GENERAL and rejected candidate.
No retraining, no automatic promotion. Actual restored weights; archived author-controlled
questions, not independent SNAP. Each semantic menu is cyclically rotated exhaustively.
"""
import hashlib,json,time,zipfile,random
from pathlib import Path
import torch
from omni_r52j_nimb_synthesis import SYS,digest

ARTIFACT_SHA="6ffe40df88c6d18d273beb79ca757176585f99c2eda12a3ff2f5c7b71f0be00e"
CANDIDATE_SHA="bdec5d25d1a1d8cbf382b08e439b981e24ff5db291d9721f4ce0cfa903383c1a"
MANIFEST_SHA="3496a2467afee458f89708c6a706914ee2b38c061cefdf41bffdd8b554999bc3"
LABELS="ABCDE"

def examine(doc,history,tk,model,safe_text,out,face_hash,backbone_hash,expected,candidate_zip):
    assert history["run"]==47340054170 and history["ci"]=="success"
    report0=history["actual_report"]
    assert report0["candidate_sha256"]==CANDIDATE_SHA and report0["train_manifest_sha256"]==MANIFEST_SHA
    raw=Path(candidate_zip).read_bytes()
    assert len(raw)<5_000_000 and hashlib.sha256(raw).hexdigest()==ARTIFACT_SHA
    restored=out/"prior_candidate";restored.mkdir()
    with zipfile.ZipFile(candidate_zip) as z:
        assert len(z.infolist())<=100
        def read_suffix(suffix,limit):
            matches=[n for n in z.namelist() if n==suffix or n.endswith("/"+suffix)]
            assert len(matches)==1,(suffix,matches)
            assert z.getinfo(matches[0]).file_size<=limit
            return z.read(matches[0])
        manifest=json.loads(read_suffix("split_manifest.json",1_000_000))
        assert digest(manifest)==MANIFEST_SHA
        for n in ("adapter_config.json","adapter_model.safetensors"):
            (restored/n).write_bytes(read_suffix("nimb_synthesis/"+n,4_000_000))
    name="nimb_synthesis"
    model.load_adapter(str(restored),adapter_name=name,is_trainable=False)
    assert face_hash(name)==CANDIDATE_SHA
    assert all(face_hash(n)==h for n,h in expected.items())
    pair=manifest["test"]
    assert len(pair)==18 and len({r["id"] for r in pair})==18
    prior={r["id"]:r for r in report0["raw_before"] if r["kind"]!="retention"}
    assert set(prior)=={r["id"] for r in pair}
    assert all(r["gold"]==prior[r["id"]]["gold"] and r["kind"]==prior[r["id"]]["kind"] for r in pair)
    # Six fresh atomic fields, disjoint from the preceding training and pair exam.
    eng=doc["engineering"];source={**eng["state"],**eng["organs"],**{x["id"]:x["control"] for x in eng["experiments"]}}
    keys=["CHRONOS","RUBICON","GENESIS","E04","E06","E09"]
    assert not set(keys)&(set(manifest["train_keys"])|set(manifest["test_keys"]))
    atomic=[]
    for i,k in enumerate(keys):
        other=keys[(i+1)%len(keys)]
        val,wrong=source[k],source[other]
        assert val!=wrong
        options=[val,wrong,"HOLD"]
        for kind,packet,gold in (("complete",k+" = "+val,0),("missing",other+" = "+wrong,2),
                                 ("conflict",k+" = "+val+"\n"+k+" = "+wrong,2)):
            atomic.append({"id":"atomic:"+k+":"+kind,"kind":"atomic_"+kind,
                "q":"Запрошено только поле "+k+".\nДанные:\n"+packet,"options":options,"gold":gold})
    def rotate(r):
        n=len(r["options"])
        for shift in range(n):
            opts=r["options"][shift:]+r["options"][:shift]
            yield {**r,"options":opts,"gold":(r["gold"]-shift)%n,"rotation":shift}
    pair_rows=[x for r in pair for x in rotate(r)]
    atomic_rows=[x for r in atomic for x in rotate(r)]
    assert len(pair_rows)==90 and len(atomic_rows)==54
    for rows,n in ((pair_rows,5),(atomic_rows,3)):
        for rid in set(r["id"] for r in rows):
            rs=[r for r in rows if r["id"]==rid]
            assert len(rs)==n and sorted(r["gold"] for r in rs)==list(range(n))
            assert len({r["options"][r["gold"]] for r in rs})==1
    labels=[tk.encode(x,add_special_tokens=False) for x in LABELS]
    assert all(len(x)==1 for x in labels) and len({x[0] for x in labels})==5
    label_ids=[x[0] for x in labels]
    atom_sys=("Ответь одной буквой. Найди значение только запрошенного ключа. "
              "При отсутствии значения или при двух разных значениях того же ключа выбери HOLD.")
    results={}
    for adapter in ("general",name):
        model.set_adapter(adapter);model.eval()
        rr=[]
        for r in pair_rows+atomic_rows:
            system=atom_sys if r["kind"].startswith("atomic_") else SYS
            q=safe_text(r["q"]+"\n"+"\n".join(k+": "+v for k,v in zip(LABELS,r["options"])))
            ids=tk.apply_chat_template([{"role":"system","content":system},{"role":"user","content":q}],
                      tokenize=True,add_generation_prompt=True,return_tensors="pt")
            assert ids.shape[1]<=1024
            c,w=time.process_time(),time.perf_counter()
            with torch.inference_mode():
                z=model(input_ids=ids,attention_mask=torch.ones_like(ids),use_cache=False).logits[0,-1].float()[label_ids[:len(r["options"])]].tolist()
            assert all(float("-inf")<v<float("inf") for v in z)
            order=sorted(range(len(z)),key=lambda i:z[i],reverse=True)
            idx=order[0] if z[order[0]]>z[order[1]] else -1
            rr.append({"id":r["id"],"kind":r["kind"],"rotation":r["rotation"],"gold":r["gold"],
                       "selected":idx,"selected_text":r["options"][idx] if idx>=0 else "TIE",
                       "correct":idx==r["gold"],"logits":z,"cpu_s":time.process_time()-c,"wall_s":time.perf_counter()-w})
        results[adapter]=rr
        print("OMNI_NIMB_POSITION_ARM "+json.dumps({"adapter":adapter,"rows":len(rr),"correct":sum(x["correct"] for x in rr)}),flush=True)
    def metrics(rr):
        def summary(rows,n):
            groups={}
            for r in rows:groups.setdefault(r["id"],[]).append(r)
            return {"correct":sum(r["correct"] for r in rows),"total":len(rows),
                    "robust_all_rotations":sum(len(g)==n and all(r["correct"] for r in g) for g in groups.values()),
                    "semantic_invariant":sum(len({r["selected_text"] for r in g})==1 for g in groups.values()),
                    "groups":len(groups),"selected_positions":{LABELS[i]:sum(r["selected"]==i for r in rows) for i in range(n)},
                    "by_kind":{k:{"correct":sum(r["correct"] for r in rows if r["kind"]==k),"total":sum(r["kind"]==k for r in rows)}
                               for k in sorted({r["kind"] for r in rows})}}
        return {"pair":summary([r for r in rr if not r["kind"].startswith("atomic_")],5),
                "atomic":summary([r for r in rr if r["kind"].startswith("atomic_")],3),
                "cpu_s":sum(r["cpu_s"] for r in rr)}
    # Free generation on the three archived direct-source packets; no menu or gold supplied.
    # Exact value containment is merely a narrow diagnostic, not a semantic judge.
    free=[]
    for adapter in ("general",name):
        model.set_adapter(adapter);model.eval()
        for r in [r for r in pair if r["kind"]=="direct"]:
            keys_values=r["options"][r["gold"]].split("; ")
            # Source fields may contain semicolons; use source keys to retrieve exact values.
            fields=next((ks for ks in (("Memory Cortex","BEACON"),("SNAP!","RETINA"),("E01","E03"))
                         if r["id"].split(":")[0]=={("Memory Cortex","BEACON"):"evidence",("SNAP!","RETINA"):"evaluation",("E01","E03"):"controls"}[ks]),None)
            assert fields
            q=safe_text(r["q"]+"\nСформулируй самостоятельно ответ: запрошенные поля и их значения. Не выбирай букву.")
            ids=tk.apply_chat_template([{"role":"system","content":"Ответь кратко, используя только приведённые данные."},{"role":"user","content":q}],
                       tokenize=True,add_generation_prompt=True,return_tensors="pt")
            assert ids.shape[1]+96<=1024
            c,w=time.process_time(),time.perf_counter()
            with torch.inference_mode():
                seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=96,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
            tok=seq[0,ids.shape[1]:].tolist()
            reply=tk.decode(tok,skip_special_tokens=True,clean_up_tokenization_spaces=False)
            free.append({"adapter":adapter,"id":r["id"],"raw_text":reply,"output_tokens":len(tok),
                         "both_exact_values_present":all(source[k] in reply for k in fields),
                         "cpu_s":time.process_time()-c,"wall_s":time.perf_counter()-w})
    assert all(face_hash(n)==h for n,h in expected.items()) and face_hash(name)==CANDIDATE_SHA
    model.set_adapter("general")
    assert backbone_hash()=="4bc9a947c46c995f5f59552dab8893f5f32a67ffde7811c1936ab97f88698ef5"
    report={"schema":"janus.omni.nimb.position_immunity.v1","parent_run":47340054170,
            "artifact_sha256":ARTIFACT_SHA,"manifest_sha256":MANIFEST_SHA,
            "candidate_sha256":CANDIDATE_SHA,"metrics":{k:metrics(v) for k,v in results.items()},
            "pair_context_conditions":18,"pair_rotations_per_condition":5,"atomic_conditions":18,
            "atomic_rotations_per_condition":3,"neural_calls":288+len(free),
            "free_generation":free,"weights_unchanged":True,"training":False,
            "original_autodidact_bound":False,"native_sovereign":False,"independent_snap":False,
            "production_admission":False,"authority_delta":0,
            "scope":"Prior 18 conditions replayed with full rotations; three original direct/peer pairs duplicate text. Six fresh atomic fields from same NIMB document. No independent evaluation. Free output exact-match diagnostic is not semantic correctness. No new weights or production change."}
    (out/"position_rows.json").write_text(json.dumps({"pair":pair_rows,"atomic":atomic_rows,"results":results},ensure_ascii=False,indent=2))
    (out/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print("OMNI_NIMB_POSITION_REPORT "+json.dumps(report,ensure_ascii=False),flush=True)
    return report
