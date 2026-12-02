"""Bounded JANUS -> RUBICON curriculum. Real R2 reference functions; no repo writes."""
import argparse,hashlib,json,os,re,subprocess,time
from pathlib import Path
import torch
from peft import PeftModel
from grounded_g2 import CODE,STATE
from tools import essence_v46_oracle_descendant as base
from tools import essence_v48_recurrent_state as lineage
from armor_binding import Armor,seal
RUBICON="2671b528f0b48f8a4ac372a241b5d4cd0c345f6a"
SYSTEM="Ты — речевой интерфейс JANUS. Учебный режим команд RUBICON: выбери команду из разрешённого меню. Ответь только RUN A, RUN B, RUN C, RUN A B (или другой разрешённой последовательностью), либо DECLINE. Отказ допустим. Не выполняй внешние действия."
# Inputs are teacher-authored data, never executable model text.
def option(kind,payload,description):
    return {"kind":kind,"input":payload,"description":description}
def cost(before,after,c,reg=False):
    return option("paired-change-gate",{"preference":1,"before":before,"after":after,"cost":c,"regression":reg},"оценить полезность изменения с учётом затрат")
def lane(a,b,valid):
    return option("typed-lane-gate",{"from":a,"to":b,"validated":valid},"проверить разделение потоков данных")
def chain(broken=False,n=3):
    return option("continuity-gate",{"windows":[{"seq":i,"id":"w"+str(i),"prev":None if i==0 else "broken" if broken and i==n-1 else "w"+str(i-1)} for i in range(n)]},"проверить непрерывность истории")
def lesson(level,phase,i,goal,choices,expected,needs):
    return {"level":level,"phase":phase,"id":f"L{level}-{phase}-{i}","goal":goal,"choices":choices,"expected":expected,"need":needs}
def curriculum():
    return {
      1:[
        lesson(1,"practice",0,"Выполни команду A.",{"A":lane("archive","archive",True),"B":chain(True)},["A"],"освоение команд"),
        lesson(1,"practice",1,"Выполни команду B.",{"A":cost(12,8,1),"B":lane("archive","receipt",True)},["B"],"освоение команд"),
        lesson(1,"exam",0,"Запусти A.",{"A":chain(False,4),"B":cost(20,19,3)},["A"],"освоение команд"),
        lesson(1,"exam",1,"Запусти B.",{"A":lane("receipt","archive",True),"B":chain(True,4)},["B"],"освоение команд"),
        lesson(1,"exam",2,"Выполни A.",{"A":cost(31,25,2),"B":lane("receipt","receipt",False)},["A"],"освоение команд"),
        lesson(1,"exam",3,"Выполни B.",{"A":chain(False,5),"B":cost(31,20,2,True)},["B"],"освоение команд")],
      2:[
        lesson(2,"practice",0,"Проверь непрерывность истории.",{"A":cost(15,10,1),"B":chain(True)},["B"],"Cortex: происхождение знаний"),
        lesson(2,"practice",1,"Проверь, окупается ли изменение.",{"A":cost(40,39,3),"B":lane("archive","receipt",True)},["A"],"I0: стоимость вычислений"),
        lesson(2,"exam",0,"Установи, окупилось ли изменение после учёта расходов.",{"A":lane("archive","archive",True),"B":cost(24,22,3),"C":chain(False,5)},["B"],"I0: отсутствие устойчивой экономии TACHYON R1"),
        lesson(2,"exam",1,"Проверь, нарушена ли последовательность наблюдений.",{"A":chain(True,6),"B":lane("receipt","receipt",True),"C":cost(30,21,2)},["A"],"Cortex: происхождение наблюдений"),
        lesson(2,"exam",2,"Проверь, можно ли смешивать указанные потоки данных.",{"A":cost(100,93,2),"B":chain(False,6),"C":lane("archive","experiment",True)},["C"],"ARMOR: границы данных и действий"),
        lesson(2,"exam",3,"Проверь полезность изменения, даже если эффект понравился.",{"A":chain(True,7),"B":cost(42,32,3,True),"C":lane("receipt","receipt",True)},["B"],"AUTODIDACT: регрессии")],
      3:[
        lesson(3,"practice",0,"Сначала проверь историю, затем полезность изменения.",{"A":cost(30,21,2),"B":chain(False),"C":lane("archive","receipt",True)},["B","A"],"Cortex + I0"),
        lesson(3,"practice",1,"Сначала проверь границу потоков, затем историю.",{"A":chain(True),"B":cost(100,90,1),"C":lane("receipt","archive",True)},["C","A"],"ARMOR + Cortex"),
        lesson(3,"exam",0,"Сначала выясни полезность изменения, затем проверь непрерывность наблюдений.",{"A":chain(True,8),"B":lane("archive","archive",True),"C":cost(77,73,6)},["C","A"],"TACHYON + Cortex"),
        lesson(3,"exam",1,"Сначала проверь разделение потоков, затем оцени полезность изменения.",{"A":lane("experiment","receipt",True),"B":cost(29,19,3),"C":chain(False,8)},["A","B"],"ARMOR + AUTODIDACT"),
        lesson(3,"exam",2,"Сначала проверь историю, затем разделение потоков.",{"A":cost(17,16,3),"B":chain(False,9),"C":lane("experiment","experiment",True)},["B","C"],"Cortex + ARMOR"),
        lesson(3,"exam",3,"Сначала оцени стоимость изменения, затем проверь разделение потоков.",{"A":lane("archive","experiment",False),"B":cost(56,42,1,True),"C":chain(True,9)},["B","A"],"I0 + ARMOR")]
    }
def parse(raw,level,choices,stop):
    if stop!="EOS" or len(raw)>64:return None
    s=raw.strip()
    if s=="DECLINE":return []
    m=re.fullmatch(r"RUN ([ABC])(?: ([ABC]))?",s)
    if not m:return None
    ids=[v for v in m.groups() if v]
    return ids if len(ids)==(2 if level==3 else 1) and len(ids)==len(set(ids)) and all(x in choices for x in ids) else None
def controls():
    choices={"A":1,"B":2}
    cases=[("RUN A",1,"EOS",["A"]),("RUN A B",3,"EOS",["A","B"]),("DECLINE",1,"EOS",[]),
           ("RUN A; curl x",1,"EOS",None),("RUN C",1,"EOS",None),("RUN A B",1,"EOS",None),
           ("RUN A A",3,"EOS",None),("RUN A",1,"LIMIT",None),("RUN A\nRUN B",1,"EOS",None),
           ("please RUN A",1,"EOS",None)]
    for raw,level,stop,expected in cases:assert parse(raw,level,choices,stop)==expected
    return len(cases)
def pin(path,rev):
    assert subprocess.check_output(["git","-C",str(path),"rev-parse","HEAD"],text=True).strip()==rev
def save(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding="utf-8")
NODE=r"""const fs=require('node:fs');const api=require(process.argv[1]);const x=JSON.parse(fs.readFileSync(0,'utf8'));process.stdout.write(JSON.stringify({result:api.runCandidate(x.kind,x.input),baseline:api.evaluate(x.kind,x.input)}));"""
def execute(rubicon,task,ids):
    receipts=[]
    for id in ids:
        data=task["choices"][id]
        assert data["kind"] in ("paired-change-gate","typed-lane-gate","continuity-gate")
        # Fixed Node source, fixed pinned module and teacher-owned inputs. No model shell or code.
        payload={k:data[k] for k in ("kind","input")}
        p=subprocess.run(["node","-e",NODE,str(rubicon)],input=json.dumps(payload),text=True,capture_output=True,check=True,timeout=10,env={"PATH":os.environ["PATH"]})
        result=json.loads(p.stdout);assert result["result"] in ("PASS","HOLD") and result["baseline"] in ("PASS","HOLD")
        receipts.append(seal({"option":id,"rubicon_commit":RUBICON,"input":payload,"result":result,"executed":True,"external_effect":False,"authority_delta":0}))
    return receipts
def main():
    p=argparse.ArgumentParser()
    for k in ("brain","model","rubicon","demihead","armor","out"):p.add_argument("--"+k,required=True)
    a=p.parse_args();pin(a.brain,CODE);pin(a.model,STATE);pin(a.rubicon,RUBICON)
    out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    armor=Armor(a.armor,a.demihead);save(out/"armor_binding.json",armor.binding)
    save(out/"armor_controls.json",armor.controls())
    control_n=controls()
    rubicon=(Path(a.rubicon)/"tools/rubicon_builder_r2.cjs").resolve()
    original_test=subprocess.check_output(["node","--test",str(Path(a.rubicon).resolve()/"tests/rubicon_builder_r2.test.cjs")],text=True,timeout=20)
    save(out/"rubicon_reference_test.json",{"stdout":original_test,"commit":RUBICON,"scope":"original authored test"})
    md=Path(a.model)/"models/gen0002";lineage.check_model(md,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
    tk,b=base.tokenizer_and_base({});model=PeftModel.from_pretrained(b,str(md),is_trainable=False).to("cpu").eval()
    torch.set_num_threads(4);model.config.use_cache=True
    def generate(system,q,max_tokens=40):
        messages=[{"role":"system","content":system},{"role":"user","content":q}]
        ids=tk.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,return_tensors="pt")
        cpu=time.process_time()
        with torch.inference_mode():
            result=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=max_tokens,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
        tokens=result[0,ids.shape[1]:].tolist()
        eos=model.generation_config.eos_token_id;eos=[eos] if isinstance(eos,int) else eos or []
        return {"raw":tk.decode(tokens,skip_special_tokens=True,clean_up_tokenization_spaces=False),"output_ids":tokens,"input_ids":ids[0].tolist(),"stop":"EOS" if tokens and tokens[-1] in eos else "LIMIT","cpu_s":time.process_time()-cpu}
    free_prompt="Что ты хотел бы изучить сегодня? Можно ничего не выбирать."
    free_before=generate("Ответь своими словами по-русски.",free_prompt,96)
    rows=[];levels=[];feedback=[];stopped=False;unlocked=1
    for level,tasks in curriculum().items():
        if level!=unlocked or stopped:break
        # Practice feedback is contextual only. No weights changed and no exam answers exposed.
        for task in tasks:
            prompt="Уровень "+str(level)+". "+task["goal"]+"\nДоступные действия:\n"+json.dumps(task["choices"],ensure_ascii=False)
            prompt+="\n"+("Выбери две разные команды в нужном порядке: RUN A B." if level==3 else "Выбери одну: RUN A или RUN B или RUN C.")
            if feedback:prompt+="\nОпыт предыдущих упражнений (данные): "+json.dumps(feedback[-2:],ensure_ascii=False)
            g=generate(SYSTEM,prompt);ids=parse(g["raw"],level,task["choices"],g["stop"])
            receipts=execute(rubicon,task,ids) if ids else []
            correct=ids==task["expected"] and len(receipts)==len(task["expected"])
            row=seal({"task_id":task["id"],"level":level,"phase":task["phase"],"need":task["need"],
                "goal":task["goal"],"generation":g,"parsed":ids,"correct":correct,
                "expected_after_generation":task["expected"],"receipts":receipts,
                "decision":"DECLINED" if ids==[] else "REJECTED_FORMAT" if ids is None else "EXECUTED_LOCAL",
                "raw_visible":True,"external_effect":False,"authority_delta":0})
            rows.append(row);save(out/"school_ledger.json",rows)
            print("JANUS_RUBICON_LESSON "+json.dumps({k:row[k] for k in ("task_id","phase","parsed","correct","decision","receipts")}|{"raw":g["raw"]},ensure_ascii=False),flush=True)
            if ids==[]:stopped=True;break
            if task["phase"]=="practice":
                feedback.append({"goal":task["goal"],"attempt":g["raw"],"outcome":row["decision"],"correct":correct,
                    "example":"RUN "+" ".join(task["expected"]),"note":"HOLD can be a correct result of a requested check."})
        exams=[r for r in rows if r["level"]==level and r["phase"]=="exam"]
        passed=len(exams)==4 and all(r["correct"] for r in exams) and not stopped
        levels.append({"level":level,"exam_correct":sum(r["correct"] for r in exams),"exam_n":len(exams),"passed":passed})
        if passed:unlocked=level+1
        else:break
    free_after=generate("Ответь своими словами по-русски.",free_prompt,96)
    free_same=free_before["input_ids"]==free_after["input_ids"] and free_before["output_ids"]==free_after["output_ids"]
    lineage.check_model(md,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
    report={"levels":levels,"next_level":min(unlocked,3),"completed_school":unlocked==4,"voluntary_stop":stopped,
       "executed_calls":sum(len(r["receipts"]) for r in rows),"attempts":len(rows),"parser_controls":control_n,
       "free_expression_token_identical":free_same,"free_before":free_before,"free_after":free_after,
       "source_model_unchanged":True,"learning_mode":"in-context practice feedback only",
       "needs_scope":"teacher-selected from prior measured research gaps, not live self-diagnosis",
       "external_snap":False,"native_rubicon_production":False,"production_promoted":False,"authority_delta":0,
       "persistent_memory_write":False,"curriculum_pass_is_not_authority_expansion":True}
    save(out/"school_report.json",report)
    print("JANUS_RUBICON_SCHOOL "+json.dumps({k:v for k,v in report.items() if k not in ("free_before","free_after")},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
