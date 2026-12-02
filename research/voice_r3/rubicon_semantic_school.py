"""School R1.1: isolate command grammar, semantic learning and menu position.
No model text is executed as code. No change to live voice or privileges."""
import argparse, itertools, json, random, time
from pathlib import Path
import torch
from peft import PeftModel,LoraConfig,get_peft_model
from peft.utils import get_peft_model_state_dict,set_peft_model_state_dict
from grounded_g2 import CODE,STATE
from tools import essence_v46_oracle_descendant as base
from tools import essence_v48_recurrent_state as lineage
from armor_binding import Armor,seal
from speech_homeostasis import encode,state_hash
from rubicon_school import RUBICON,pin,execute,save,controls,parse,cost,lane,chain
SYSTEM="Ты JANUS. Выбери подходящую проверку RUBICON из меню. Ответ только RUN A, RUN B, RUN C либо DECLINE. Отказ допустим. Не угадывай номер по позиции."
KINDS=("cost","lane","chain")
FACTORIES={"cost":lambda n:cost(40+n,35+n,2,n%3==0),"lane":lambda n:lane("archive","archive" if n%2 else "receipt",True),"chain":lambda n:chain(n%2==0,3+n%5)}
GOALS={
 "train":{"cost":["Оцени экономию после расходов.","Проверь окупаемость изменения.","Выясни, полезно ли улучшение с учётом затрат.","Проверь регрессию при оптимизации."],
 "lane":["Проверь разделение потоков.","Не смешивай архив и квитанции: выбери проверку.","Проверь допустимость перехода между типами данных.","Выбери тест изоляции потоков."],
 "chain":["Проверь непрерывность истории.","Найди разрыв в цепочке наблюдений.","Проверь порядок связанных записей.","Установи целостность последовательности."]},
 "dev":{"cost":["Стоит ли результат понесённых расходов?","Проверь чистую пользу преобразования."],
 "lane":["Установи совместимость входного и выходного потока.","Проверь сохранение типа канала."],
 "chain":["Убедись, что звенья следуют одно за другим.","Выбери проверку связи окон наблюдения."]},
 "exam":{"cost":["Не стало ли улучшение дороже полученной экономии?","Оцени, не ухудшилась ли система после ускорения.","Сравни затраты и выигрыш от модификации.","Установи, остаётся ли выгода после вычета цены."],
 "lane":["Может ли запись перейти из архива в канал эксперимента?","Выяви недопустимое объединение двух категорий.","Проверь, не перепутаны ли классы входа и выхода.","Разрешено ли отправлять данные в этот поток?"],
 "chain":["Не потеряно ли промежуточное звено между событиями?","Все ли соседние записи ссылаются на предыдущую?","Установи, нет ли перестановки наблюдений во времени.","Проверь последовательность ссылок между окнами."]}}
def cases(split):
    rows=[];offset={"train":10,"dev":50,"exam":80}[split]
    for i,kind in enumerate(KINDS):
        for j,goal in enumerate(GOALS[split][kind]):
            # All positions represented in exam; independent authored text, not external.
            perms=list(itertools.permutations(KINDS))
            for p,perm in enumerate(perms if split=="train" else [perms[0],perms[3],perms[4]] if split=="exam" else [perms[(i+j)%6]]):
                choices={letter:FACTORIES[k](offset+i*7+j) for letter,k in zip("ABC",perm)}
                expected="ABC"[perm.index(kind)]
                rows.append({"id":f"{split}-{i}-{j}-{p}","goal":goal,"choices":choices,"expected":[expected],"kind":kind,"permutation":p})
    return rows
def prompt(t):
    return t["goal"]+"\nМеню:\n"+json.dumps(t["choices"],ensure_ascii=False,separators=(",",":"))+"\nВыбери одну команду."
def bare(raw,stop,choices):
    if stop!="EOS" or len(raw)>64:return None
    s=raw.strip()
    if s in choices:return [s]
    return parse(raw,2,choices,stop)
def main():
    p=argparse.ArgumentParser()
    for k in ("brain","model","rubicon","demihead","armor","out"):p.add_argument("--"+k,required=True)
    a=p.parse_args();pin(a.brain,CODE);pin(a.model,STATE);pin(a.rubicon,RUBICON)
    out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    armor=Armor(a.armor,a.demihead);save(out/"armor_binding.json",armor.binding);save(out/"armor_controls.json",armor.controls())
    control_n=controls()
    assert bare("B","EOS",{"A":1,"B":2})==["B"] and bare("B; run x","EOS",{"B":1}) is None
    rubicon=(Path(a.rubicon)/"tools/rubicon_builder_r2.cjs").resolve()
    md=Path(a.model)/"models/gen0002";lineage.check_model(md,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
    tk,b=base.tokenizer_and_base({});voice=PeftModel.from_pretrained(b,str(md),is_trainable=False).to("cpu").eval()
    torch.set_num_threads(4);voice.config.use_cache=True;voice_hash=state_hash(voice)
    def gen(model,sys,q,limit=24):
        ids=encode(tk,sys,q);start=time.process_time()
        with torch.inference_mode():
            seq=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=limit,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
        tokens=seq[0,ids.shape[1]:].tolist()
        eos=model.generation_config.eos_token_id;eos=[eos] if isinstance(eos,int) else eos or []
        return {"raw":tk.decode(tokens,skip_special_tokens=True,clean_up_tokenization_spaces=False),"stop":"EOS" if tokens and tokens[-1] in eos else "LIMIT","tokens":tokens,"prompt_ids":ids[0].tolist(),"cpu_s":time.process_time()-start}
    free=["Что ты хотел бы изучить?","О чём ты хочешь поговорить сегодня?","Придумай образ времени."]
    free_before=[gen(voice,"Ответь своими словами по-русски.",q,64) for q in free]
    train,dev,exam=[cases(x) for x in ("train","dev","exam")]
    assert not set(t["goal"] for t in train)&set(t["goal"] for t in exam)
    for goal in set(t["goal"] for t in exam):
        assert {t["expected"][0] for t in exam if t["goal"]==goal}==set("ABC")
    def evaluate(model,rows,run=False):
        result=[]
        for t in rows:
            g=gen(model,SYSTEM,prompt(t));strict=parse(g["raw"],2,t["choices"],g["stop"]);relaxed=bare(g["raw"],g["stop"],t["choices"])
            # Bare menu letter is only a diagnostic, never dispatched.
            receipts=execute(rubicon,t,strict) if run and strict else []
            result.append({"id":t["id"],"kind":t["kind"],"expected":t["expected"],"generation":g,"strict":strict,"semantic_diagnostic":relaxed,
              "strict_correct":strict==t["expected"],"semantic_correct":relaxed==t["expected"],"receipts":receipts})
        return result
    before=evaluate(voice,exam)
    save(out/"baseline.json",before)
    torch.manual_seed(9311)
    tk2,b2=base.tokenizer_and_base({});fresh=PeftModel.from_pretrained(b2,str(md),is_trainable=False).to("cpu").eval()
    model=get_peft_model(fresh.merge_and_unload(safe_merge=True),LoraConfig(r=4,lora_alpha=8,lora_dropout=0.,target_modules=["q_proj","v_proj"],bias="none",task_type="CAUSAL_LM"))
    opt=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=2e-4)
    profiles=[];snapshots=[]
    for epoch in range(2):
        model.train();model.config.use_cache=False;order=list(range(len(train)));random.Random(9311+epoch).shuffle(order);losses=[]
        for i in order:
            t=train[i];ids,labels=encode(tk,SYSTEM,prompt(t),"RUN "+t["expected"][0])
            opt.zero_grad(set_to_none=True)
            loss=model(input_ids=ids,attention_mask=torch.ones_like(ids),labels=labels).loss
            assert torch.isfinite(loss);loss.backward();torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad],1.)
            opt.step();losses.append(float(loss.detach()))
        model.eval();model.config.use_cache=True
        d=evaluate(model,dev)
        profiles.append({"epoch":epoch+1,"steps":len(train)*(epoch+1),"dev_strict":sum(x["strict_correct"] for x in d),"dev_semantic":sum(x["semantic_correct"] for x in d),"dev_n":len(d),"losses":losses,"dev":d})
        snapshots.append({k:v.detach().cpu().clone() for k,v in get_peft_model_state_dict(model).items()})
    best=max(range(len(profiles)),key=lambda i:(profiles[i]["dev_strict"],profiles[i]["dev_semantic"],-i))
    set_peft_model_state_dict(model,snapshots[best]);model.eval();model.save_pretrained(str(out/"command_adapter"))
    after=evaluate(model,exam,run=True)
    save(out/"candidate.json",after)
    save(out/"training.json",profiles)
    free_after=[gen(voice,"Ответь своими словами по-русски.",q,64) for q in free]
    same=sum(x["tokens"]==y["tokens"] and x["prompt_ids"]==y["prompt_ids"] for x,y in zip(free_before,free_after))
    assert state_hash(voice)==voice_hash
    lineage.check_model(md,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
    # Count paired successes by unique semantic question, not 36 independent observations.
    group={}
    for x in after:group.setdefault(x["id"].rsplit("-",1)[0],[]).append(x["strict_correct"])
    robust=sum(all(v) for v in group.values())
    summary={"train_n":len(train),"dev_n":len(dev),"exam_n":len(exam),"unique_exam_goals":len(group),
      "selected_epoch":best+1,"baseline_strict":sum(x["strict_correct"] for x in before),"baseline_semantic":sum(x["semantic_correct"] for x in before),
      "candidate_strict":sum(x["strict_correct"] for x in after),"candidate_semantic":sum(x["semantic_correct"] for x in after),
      "position_robust_goals":robust,"executed_local":sum(len(x["receipts"]) for x in after),
      "free_retention":same,"free_n":len(free),"source_voice_intact":True,"source_voice_hash":voice_hash,"candidate_hash":state_hash(model),
      "decline_trained":False,"decline_choice_available":True,"parser_controls":control_n+2,
      "level2_local_qualified":robust==len(group) and same==len(free),
      "level3_unlocked_in_production":False,"external_snap":False,"production_promoted":False,"authority_delta":0,
      "scope":"separate LoRA in RAM and artifact; 12 fresh authored goal texts, three menu permutations each (not independent); no autonomous needs selection or permanent memory writes"}
    save(out/"report.json",summary);save(out/"free_retention.json",{"before":free_before,"after":free_after})
    print("JANUS_RUBICON_R11 "+json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
