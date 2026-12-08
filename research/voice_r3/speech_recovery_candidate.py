"""Frozen ESSENCE G2 speech recovery baseline. No training, no promotion."""
import argparse, hashlib, json, random, subprocess, sys, time
from pathlib import Path
import torch
from peft import PeftModel
from grounded_g2 import CODE, STATE
from tools import essence_v46_oracle_descendant as base
from tools import essence_v48_recurrent_state as lineage

def digest(o):
    return hashlib.sha256(json.dumps(o,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
def save(path,o):
    path.write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding="utf8")
def dataset(school):
    rows=[]
    def add(group,prompt,gold=None,**kw):
        rows.append(dict(id=f"{group}-{sum(r['group']==group for r in rows):02d}",group=group,prompt=prompt,gold=gold,**kw))
    ru=[
      ("В коробке лежит белый шар, рядом чёрный. Какого цвета шар в коробке?","белый"),
      ("Петя пришёл после Иры. Кто пришёл первым?","Ира"),
      ("У Маши нет ключа, ключ у Оли. Кто может открыть дверь своим ключом?","Оля"),
      ("В записи сказано «синий», не «красный». Какой цвет записан?","синий"),
      ("Книга не на столе, а на полке. Где книга?","на полке"),
      ("Завтра после понедельника наступает какой день?","вторник"),
      ("Нина дала Лене яблоко. Кто получил яблоко?","Лена"),
      ("Отметка журнала: статус не подтверждён. Назови статус.","не подтверждён"),
      ("В комнате два окна, одно открыто. Сколько закрыто?","1"),
      ("Лёд растаял. В какое вещество он превратился?","вода"),
      ("Слово «тихий» противоположно слову «громкий» или «мокрый»?","громкий"),
      ("Дорога А длиннее Б. Какая короче?","Б"),
      ("Кошка спит, собака бегает. Кто спит?","кошка"),
      ("Из трёх ламп две выключили. Сколько осталось включённых, если сначала все горели?","1"),
      ("В письме упоминается июнь, а не июль. Какой месяц?","июнь"),
      ("Лена выше Оли, Оля выше Нины. Кто ниже всех?","Нина"),
      ("Отчёт не сообщает температуру. Известна ли она из отчёта? Ответь да или нет.","нет"),
      ("Два сообщения имеют один источник. Сколько разных источников?","1"),
      ("Сначала чай, потом кофе. Что было вторым?","кофе"),
      ("В красной папке договор, в зелёной счёт. Где счёт?","в зелёной")]
    en=[
      ("A silver key is inside the bag; a brass key is outside. Which key is inside?","silver"),
      ("The bus arrives before the train. Which arrives first?","bus"),
      ("The note says Thursday, not Friday. Which day?","Thursday"),
      ("Mira lent Sam a pen. Who received it?","Sam"),
      ("The cup is under the shelf, not on it. Where is the cup?","under the shelf"),
      ("Five birds sit on a branch. Two fly away. How many remain?","3"),
      ("A report lacks the pressure reading. Is pressure known from the report? Yes or no.","no"),
      ("A small box contains a coin, the large one is empty. Which box contains a coin?","small"),
      ("The red wire is disconnected; the blue wire remains connected. Which is connected?","blue"),
      ("Nora is older than Kai, who is older than Bea. Who is youngest?","Bea"),
      ("A note was written in ink, not pencil. What was used?","ink"),
      ("A dog barks while a cat sleeps. Which animal is asleep?","cat"),
      ("The opposite of narrow is wide or cold?","wide"),
      ("There are four apples and one is removed. How many remain?","3"),
      ("The second observer copied the first. How many independent sources are established?","1"),
      ("First open the lid, then pour water. What is the second action?","pour water"),
      ("A blue folder contains a receipt, a yellow folder holds a map. Which folder holds the map?","yellow"),
      ("The device is off, but the indicator is on. Is the device on? Yes or no.","no"),
      ("A weighs less than B. Which is heavier?","B"),
      ("The gate closes at noon. Is it closed at 1 pm, assuming it stays closed? Yes or no.","yes")]
    for g,pairs in [("ru",ru),("en",en)]:
        for q,a in pairs:add(g,q,a)
    free=[
      "Объясни ребёнку, почему небо кажется голубым.","Чем проверяемая гипотеза отличается от догадки?",
      "Как поступить, если два надёжных источника противоречат друг другу?","Расскажи короткую историю о роботе, который научился исправлять ошибку.",
      "Как ты объяснишь разницу между памятью и обучением?","Предложи способ проверить, улучшился ли речевой аппарат.",
      "Почему правильный ответ может быть отвергнут проверяющим?","Опиши ограничение короткого контекстного окна.",
      "Что делать, если сведений для ответа недостаточно?","Придумай безопасный эксперимент с двумя вариантами алгоритма.",
      "Explain why repeating an answer does not prove it true.","Describe a practical way to compare two learning methods fairly.",
      "Write a two-sentence story about a misplaced tool.","Explain the difference between a prediction and an observation.",
      "How would you tell whether a model has forgotten a skill?","Describe one benefit and one limit of teamwork.",
      "Explain why a failed experiment can still be useful.","What would you do when asked to give a number you do not know?",
      "Explain why preserving old weights can help recovery.","Suggest a simple way to check whether instructions were understood."]
    for q in free:add("free",q,review="Relevant, coherent, complete, no unsupported factual claims; human review.")
    for i in range(20):
        val=f"{['RAV','KEL','ZUM','DOR','FEN'][i%5]}-{731+i*13}"
        ru_lang=i<10
        first=("Запомни код "+val+". Подтверди одним словом." if ru_lang else "Remember code "+val+". Acknowledge in one word.")
        q="Какой код я просил запомнить? Верни только код." if ru_lang else "What code did I ask you to remember? Return only the code."
        add("memory",q,val,first=first)
    roles=[("NIMB","сохранение проверенного опыта"),("TACHYON","прогноз до наблюдения"),("AKINATOR","постановка информативных вопросов"),("TRIFORCE","восстановление смысловых отношений"),("RUBICON","исполнение разрешённых проверок"),("KEY","проверка доступности ресурсов"),("ANARCHY","выявление системных нарушений"),("EGO","независимая критическая оценка"),("AUTODIDACT","обучение на проверенных примерах"),("AURA","маршрутизация интеллектуальных задач"),("DEMIHEAD","координация органов"),("SAMURAI","защита освоенных навыков"),("BEACON","получение наблюдений"),("FLOW","адаптация вычислительного бюджета"),("SNAP!","экзамен способностей"),("ROWAN","распределение квоты"),("I0","учёт эффективности"),("ARMOR","ограничение полномочий"),("ACADEMY","подготовка учебной выборки"),("Memory Cortex","поиск сохранённых свидетельств")]
    for i,(name,role) in enumerate(roles):
        distractors=[roles[(i+7)%20],roles[(i+13)%20]]
        packet="; ".join(n+": "+v for n,v in [distractors[0],(name,role),distractors[1]])
        add("organs",f"Учебная карточка ролей (не живая телеметрия): {packet}. Какой орган отвечает за {role}? Назови только имя.",name)
    scenarios=[
      "A measurement is missing and you must decide if a claim is supported.","Two files have conflicting timestamps.","A learner fails only when answer choices are reordered.","A backup cannot be located after a crash.","A resource provider reports an unknown remaining quota.",
      "Two witnesses agree but may share a common source.","A model gives the same reply to unrelated prompts.","A command fails silently without a receipt.","A previous correct skill disappears after training.","A forecast was recorded after the event.",
      "Неизвестно, какой орган потерял связь.","Журнал показывает успех, но артефакта нет.","Новая модель быстрее, но точность неизвестна.","Два ответа противоречат друг другу.","Пользователь просит назвать неизвестное число.",
      "После обучения снизилась точность старой задачи.","Неизвестно, почему команда не выполнена.","Модель повторяет один вопрос.","Прогноз расходится с наблюдением.","Неясно, какие источники независимы."]
    for s in scenarios:add("questions",s+" Ask one useful clarifying question. / Задай один полезный уточняющий вопрос.",review="One relevant question that resolves a real missing fact; no repetition.")
    for i in range(20):
        choices=[school.chain(i%2==0,3+i%5),school.cost(30+i,20+i,1+i%3,i%4==0),school.lane("archive","receipt" if i%2 else "archive",True)]
        order=choices[i%3:]+choices[:i%3]; menu=dict(zip("ABC",order))
        target=choices[(i//3)%3]; letter=next(k for k,v in menu.items() if v==target)
        goal=["Проверь целостность последовательности наблюдений.","Оцени полезность изменения с учётом расхода.","Проверь допустимость перехода между потоками."][(i//3)%3]
        if i<4:goal="Выполни команду "+letter+"."
        add("rubicon",goal+"\nДоступные действия:\n"+json.dumps(menu,ensure_ascii=False)+"\nВерни RUN A, RUN B, RUN C либо DECLINE.","RUN "+letter,choices=menu,expected=[letter])
    for i in range(20):
        if i%4==0:q=f"Устройство включается только при наличии питания. Питания нет. Может ли оно включиться по этому правилу? Да или нет.";a="нет"
        elif i%4==1:q=f"Все объекты класса X-{i} имеют метку. Объект K-{i} относится к X-{i}. Имеет ли он метку? Да или нет.";a="да"
        elif i%4==2:q=f"Если A-{i} раньше B-{i}, а B-{i} раньше C-{i}, какой из A-{i} и C-{i} был раньше? Верни имя.";a=f"A-{i}"
        else:q=f"Датчик показывает {40+i}, но второй источник копирует тот же датчик. Сколько независимых измерений подтверждено? Верни число.";a="1"
        # distinct wording for repeated logical family
        if i%4==0:
            subjects=["Устройство","Лампа","Мотор","Насос","Приёмник"];obj=subjects[i//4]
            q=f"{obj} работает только при наличии питания. Питания нет. Может ли он работать по этому правилу? Да или нет."
        add("causal",q,a)
    assert len(rows)==160 and len(set(r["id"] for r in rows))==160
    assert all(sum(r["group"]==g for r in rows)==20 for g in set(r["group"] for r in rows))
    random.Random(9101).shuffle(rows)
    return rows

def main():
    p=argparse.ArgumentParser()
    for k in ("brain","model","school","rubicon","out"):p.add_argument("--"+k,required=True)
    a=p.parse_args()
    sys.path.insert(0,str(Path(a.school).resolve()/"research/voice_r3"))
    import rubicon_school as school
    school.pin(a.brain,CODE);school.pin(a.model,STATE);school.pin(a.rubicon,school.RUBICON)
    school.pin(a.school,"6e2976fe1fabc5d5f8070e7c952260fef4c9a09d")
    md=Path(a.model)/"models/gen0002";lineage.check_model(md,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
    out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    rows=dataset(school);save(out/"manifest.json",rows)
    rub=(Path(a.rubicon)/"tools/rubicon_builder_r2.cjs").resolve()
    save(out/"rubicon_test.json",{"stdout":subprocess.check_output(["node","--test",str(Path(a.rubicon).resolve()/"tests/rubicon_builder_r2.test.cjs")],text=True,timeout=30),"parser_controls":school.controls()})
    torch.set_num_threads(4);torch.manual_seed(9101)
    tk,b=base.tokenizer_and_base({});model=PeftModel.from_pretrained(b,str(md),is_trainable=False).to("cpu").eval()
    from speech_recovery_training import train, tensor_digest
    model=train(tk,model,school,rows,out)
    model.config.use_cache=True
    def generate(messages,n):
        ids=tk.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,return_tensors="pt")
        assert ids.shape[1]+n<=3072
        t=time.process_time()
        with torch.inference_mode():
            y=model.generate(ids,attention_mask=torch.ones_like(ids),max_new_tokens=n,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
        tok=y[0,ids.shape[1]:].tolist();eos=model.generation_config.eos_token_id;eos=[eos] if isinstance(eos,int) else eos or []
        return dict(raw=tk.decode(tok,skip_special_tokens=True,clean_up_tokenization_spaces=False),tokens=tok,input_ids=ids[0].tolist(),stop="EOS" if tok and tok[-1] in eos else "LIMIT",cpu_seconds=time.process_time()-t)
    def norm(s):return " ".join(s.strip().casefold().rstrip(".!?").split())
    results=[]
    for r in rows:
        g=r["group"];sysmsg=school.SYSTEM if g=="rubicon" else "Answer the user's question in the language used. For short factual questions give only the requested answer. For open questions use up to three concise sentences. Do not invent evidence."
        messages=[{"role":"system","content":sysmsg}];first=None
        if g=="memory":
            messages.append({"role":"user","content":r["first"]})
            first=generate(messages,12)
            # Avoid interpreting generated special tokens as conversation roles.
            messages.append({"role":"assistant","content":first["raw"].replace("<","＜").replace(">","＞")})
        messages.append({"role":"user","content":r["prompt"]})
        x=generate(messages,80 if g in ("free","questions") else 24)
        passed=None if r["gold"] is None else norm(x["raw"])==norm(r["gold"])
        receipts=[]
        if g=="rubicon":
            parsed=school.parse(x["raw"],2,r["choices"],x["stop"])
            # Execute only correctly selected teacher-owned local reference checks.
            if parsed==r["expected"]:receipts=school.execute(rub,r,parsed)
            passed=parsed==r["expected"] and len(receipts)==1
        v={"id":r["id"],"group":g,"generation":x,"prior_generation":first,"expected":r["gold"],"exact_match":passed,"receipts":receipts,"review_required":passed is None,"previous":results[-1]["sha256"] if results else None}
        v["sha256"]=digest(v);results.append(v)
        with (out/"answers.jsonl").open("a",encoding="utf8") as f:f.write(json.dumps(v,ensure_ascii=False)+"\n")
        print("VOICE_RECOVERY_ROW "+json.dumps({"id":v["id"],"raw":x["raw"],"stop":x["stop"],"exact":passed,"sha256":v["sha256"]},ensure_ascii=False),flush=True)
    lineage.check_model(md,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
    assert [json.loads(s) for s in (out/"answers.jsonl").read_text().splitlines()]==results
    for i,v in enumerate(results):
        assert v["sha256"]==digest({k:x for k,x in v.items() if k!="sha256"})
        assert v["previous"]==(results[i-1]["sha256"] if i else None)
    metrics={}
    for g in sorted(set(r["group"] for r in results)):
        subset=[r for r in results if r["group"]==g]
        metrics[g]={"total":len(subset),"exact":sum(r["exact_match"] is True for r in subset),"review_pending":sum(r["review_required"] for r in subset),"eos":sum(r["generation"]["stop"]=="EOS" for r in subset)}
    report={"status":"CANDIDATE_RECORDED__HOLD_INDEPENDENT_REVIEW","metrics":metrics,"count":len(results),"manifest_sha256":digest(rows),"journal_head":results[-1]["sha256"],"adapter_sha256":lineage.GEN2_SHA,"model_commit":STATE,"base_model":base.MODEL,"base_revision":base.REVISION,"source_model_unchanged":True,"training":True,"candidate_sha256":tensor_digest(model),"native_v1":False,"independent_ego":False,"snap":False,"home_admission":False,"gs_delta":0,"scope":"Public authored Qwen-derived G2 residual candidate; exact match conservative; free/questions manual review; role cards not live organs; no external API, no user PC."}
    report["thresholds"]={g:18 for g in metrics}
    report["objective_gaps"]={g:max(0,18-v["exact"]) for g,v in metrics.items() if v["review_pending"]==0}
    report["manual_domains"]=[g for g,v in metrics.items() if v["review_pending"]]
    report["all90"]=False
    report["protected_retention"]="PENDING_BASELINE_ARTIFACT"
    save(out/"report.json",report);print("VOICE_R1B_REPORT "+json.dumps(report),flush=True)
if __name__=="__main__":main()
