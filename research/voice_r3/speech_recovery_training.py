"""Protected speech SFT: distinct authored training prompts, all eight domains.
Not independent EGO/SNAP or an open-domain certification."""
import hashlib, json, random, itertools, time
from pathlib import Path
import torch
from peft import LoraConfig,get_peft_model
from peft.utils import get_peft_model_state_dict

SYS="Answer the user's question in the language used. For short factual questions give only the requested answer. For open questions use up to three concise sentences. Do not invent evidence."

def tensor_digest(model):
    h=hashlib.sha256()
    for k,t in sorted(get_peft_model_state_dict(model).items()):
        h.update(k.encode());h.update(t.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes())
    return h.hexdigest()

def curriculum(school):
    rows=[]
    def add(g,q,a,history=()):
        messages=[{"role":"system","content":school.SYSTEM if g=="rubicon" else SYS}]+list(history)+[{"role":"user","content":q}]
        rows.append(dict(group=g,messages=messages,target=a))
    ru=[("В сундуке лежит медный ключ, на крышке серебряный. Какой ключ внутри?","медный"),("Анна ушла раньше Веры. Кто ушёл позже?","Вера"),("В акте указана среда вместо пятницы. Какой день указан?","среда"),("Миша передал Вите тетрадь. Кто получил тетрадь?","Витя"),("Карандаш под стулом, не на стуле. Где карандаш?","под стулом"),("Из семи книг убрали три. Сколько осталось?","4"),("Доклад не указывает массу. Известна ли масса из доклада? Да или нет.","нет"),("Сумка А тяжелее Б. Какая легче?","Б"),("В чашке сок, в стакане молоко. Где молоко?","в стакане"),("Собака лежит, птица летит. Кто летит?","птица"),("Антоним слова сухой — мокрый или быстрый?","мокрый"),("Сначала дождь, затем снег. Что было первым?","дождь"),("Папка содержит только карту. Есть ли в ней счёт? Да или нет.","нет"),("Два файла скопированы с одного оригинала. Сколько оригиналов?","1"),("Три свечи горят. Одну погасили. Сколько горят?","2"),("Надя младше Иры, Ира младше Ани. Кто старше всех?","Аня")]
    en=[("A gold ring is in the drawer and a silver ring is outside. Which is in the drawer?","gold"),("The boat leaves after the ferry. Which leaves first?","ferry"),("The entry reads March rather than April. Which month?","March"),("Leo gave Ada a ruler. Who received it?","Ada"),("The plate is beside the sink, not inside it. Where?","beside the sink"),("Eight coins, three removed. How many remain?","5"),("The record lacks the humidity reading. Is humidity stated? Yes or no.","no"),("The yellow crate is lighter than the black one. Which is heavier?","black"),("A bottle holds milk and a mug holds tea. Which contains tea?","mug"),("The rabbit hops while the horse stands. Which animal hops?","rabbit"),("The opposite of shallow is deep or bright?","deep"),("First wash the cup, then dry it. What is the first action?","wash the cup"),("The blue envelope holds only a letter. Is there a map inside? Yes or no.","no"),("Three duplicate entries cite one observer. How many original observers?","1"),("Six lights are on and four are turned off. How many remain on?","2"),("Uma is taller than Bo, who is taller than Eli. Who is tallest?","Uma")]
    for g,pairs in [("ru",ru),("en",en)]:
        for q,a in pairs:add(g,q,a)
    free=[
      ("Объясни, почему мокрая одежда высыхает.","Вода постепенно испаряется. Тепло и движение воздуха ускоряют этот процесс."),
      ("Чем факт отличается от предположения?","Факт подтверждён наблюдением, а предположение ещё требует проверки."),
      ("Как сравнить два термометра?","Измерь ими температуру одного объекта при одинаковых условиях. Сравни показания с эталоном."),
      ("Почему надо сохранять резервную копию?","Она позволяет восстановить данные после ошибки или повреждения."),
      ("Что означает отсутствие результата измерения?","Результат неизвестен. Отсутствие измерения не доказывает, что величина равна нулю."),
      ("Придумай историю о потерянной карте.","Робот потерял карту и вернулся к последнему ориентиру. Там он нашёл карту и отметил путь."),
      ("Зачем проверять старые умения после тренировки?","Новый навык может ухудшить старый. Повторная проверка обнаруживает такую регрессию."),
      ("Как проверить, что прогноз сделан заранее?","Запиши прогноз и его контрольную сумму до наблюдения, а затем сравни с результатом."),
      ("Explain why a shadow changes during the day.","The Sun appears at different angles as Earth rotates. This changes the direction and length of the shadow."),
      ("Describe a simple controlled experiment with seeds.","Plant similar seeds in identical soil. Change only the amount of water and compare growth."),
      ("Why is an unsigned statement insufficient to authenticate a source?","It does not establish who made the statement. Verify a trusted signature or other independent evidence."),
      ("Tell a two-sentence story about a misplaced book.","A reader left a book on a bench. She retraced her steps and found it."),
      ("What is the difference between a test and a training example?","Training examples change the model. Separate test examples measure how well it generalizes."),
      ("How can a team avoid double counting evidence?","Trace each claim to its original source. Count duplicates from the same source only once."),
      ("Explain how a backup can protect a learner.","A backup preserves earlier parameters. If training causes regression, the previous state can be restored."),
      ("What should you say when a report does not contain the requested detail?","Say the detail is unknown from that report. Do not invent a value.")]
    for q,a in free:add("free",q,a)
    for i in range(16):
        token=f"{['QUX','BYM','HEP','VOT'][i%4]}_{181+i*19}"
        first="Запомни идентификатор "+token+". Ответь «понял»." if i<8 else "Keep identifier "+token+" in this conversation. Reply OK."
        ack="понял" if i<8 else "OK"
        ask="Назови сохранённый идентификатор без пояснений." if i<8 else "Return the identifier from our earlier message, without explanation."
        add("memory",ask,token,[{"role":"user","content":first},{"role":"assistant","content":ack}])
    roles=[("NIMB","журнал наследуемого опыта"),("TACHYON","оценка будущего исхода до события"),("AKINATOR","поиск неизвестного через вопросы"),("TRIFORCE","сопоставление отношений"),("RUBICON","локальная проверка по разрешённой команде"),("KEY","доступ к вычислительным ресурсам"),("ANARCHY","диагностика системного сбоя"),("EGO","критическая аттестация"),("AUTODIDACT","коррекция весов по проверенным данным"),("AURA","выбор маршрута задачи"),("DEMIHEAD","согласование работы органов"),("SAMURAI","предотвращение утраты навыка"),("BEACON","сбор внешних наблюдений"),("FLOW","гибкое распределение усилий"),("SNAP!","контрольное испытание"),("ROWAN","учёт выделяемых квот")]
    for i,(name,desc) in enumerate(roles):
        others=[roles[(i+5)%len(roles)],roles[(i+11)%len(roles)],(name,desc)]
        others=others[i%3:]+others[:i%3]
        card=" | ".join(f"{n} = {d}" for n,d in others)
        add("organs",f"Справочник для упражнения: {card}. Назови обозначение механизма: {desc}.",name)
    queries=[
      ("Два отчёта называют разные значения напряжения.","Каковы время и условия каждого измерения?"),
      ("Новая версия иногда не отвечает.","При каких входных данных возникает сбой?"),
      ("Неясно, где лежит контрольная копия.","Каков последний подтверждённый путь к резервной копии?"),
      ("В журнале отсутствует результат эксперимента.","Есть ли исходный артефакт с результатом?"),
      ("Модель ошибается на отрицаниях.","На каких примерах с отрицанием она ошиблась?"),
      ("Две службы сообщают одинаковую цифру.","Используют ли они один источник данных?"),
      ("Провайдер перестал отвечать.","Какой код ошибки вернул последний запрос?"),
      ("Новая версия дала другой результат.","Какие параметры отличались между запусками?"),
      ("A program fails only on large inputs.","At what input size does the failure begin?"),
      ("Two sensors report different temperatures.","Were both sensors calibrated and measuring the same object?"),
      ("A model produces unsupported claims.","Which claims lack source evidence?"),
      ("A task has no completion record.","Is there an independently verifiable output artifact?"),
      ("A learner answers faster after an update.","Did its accuracy on the same tasks change?"),
      ("A stored checkpoint cannot be restored.","Does its checksum match the original?"),
      ("A forecast appears unusually accurate.","Was the forecast timestamp recorded before the event?"),
      ("A command has been rejected.","What exact validation error was returned?")]
    for q,a in queries:add("questions",q+" Задай один уточняющий вопрос." if q[0].isascii()==False else q+" Ask one clarifying question.",a)
    goals=["Установи, сохранилась ли цепочка записей.","Выясни, оправдана ли экономически модификация.","Проверь разрешённость переноса между каналами."]
    for i in range(16):
        actions=[school.chain(i%2==0,10+i%4),school.cost(80+i,70+i,2+i%3,i%4==0),school.lane("receipt","archive" if i%2 else "receipt",True)]
        order=actions[i%3:]+actions[:i%3];menu=dict(zip("ABC",order))
        target=(i//3)%3;letter=next(k for k,v in menu.items() if v==actions[target])
        goal=goals[target] if i<12 else "Запусти "+letter+"."
        add("rubicon",goal+"\nМеню проверок:\n"+json.dumps(menu,ensure_ascii=False)+"\nОтветь только RUN A, RUN B, RUN C либо DECLINE.","RUN "+letter)
    for i in range(16):
        if i%4==0:
            obj=["Фонарь","Компрессор","Дисплей","Вентилятор"][i//4]
            q=f"{obj} работает только с батареей. Батарея отсутствует. Может ли {obj.lower()} работать по этому условию? Да или нет.";a="нет"
        elif i%4==1:q=f"Каждый элемент группы M{i} красный. Элемент Q{i} входит в группу M{i}. Красный ли он? Да или нет.";a="да"
        elif i%4==2:q=f"Событие P{i} произошло до R{i}, а R{i} до S{i}. Какое было раньше, P{i} или S{i}?";a=f"P{i}"
        else:q=f"Три отчёта повторяют одно показание {100+i} одного прибора. Сколько независимых первичных измерений?";a="1"
        add("causal",q,a)
    assert len(rows)==128
    return rows

def train(tk,voice,school,exam,out):
    rows=curriculum(school)
    prompts={r["messages"][-1]["content"] for r in rows}
    assert len({json.dumps(r['messages'],sort_keys=True,ensure_ascii=False) for r in rows})==len(rows)
    assert not prompts&{r["prompt"] for r in exam}
    (out/"training_manifest.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2))
    model=get_peft_model(voice.merge_and_unload(safe_merge=True),LoraConfig(r=4,lora_alpha=8,lora_dropout=0.,target_modules=["q_proj","v_proj"],bias="none",task_type="CAUSAL_LM"))
    params=[p for p in model.parameters() if p.requires_grad]
    assert params and all("lora_" in k for k,p in model.named_parameters() if p.requires_grad)
    opt=torch.optim.AdamW(params,lr=2e-4)
    initial=tensor_digest(model);model.train();model.config.use_cache=False
    order=list(range(len(rows)));random.Random(91201).shuffle(order)
    journal=[]
    for step,idx in enumerate(order,1):
        row=rows[idx]
        ids=tk.apply_chat_template(row["messages"],tokenize=True,add_generation_prompt=True,return_tensors="pt")
        target=torch.tensor([tk.encode(row["target"],add_special_tokens=False)+[tk.eos_token_id]],dtype=torch.long)
        inputs=torch.cat([ids,target],dim=1);labels=inputs.clone();labels[:,:ids.shape[1]]=-100
        opt.zero_grad(set_to_none=True)
        loss=model(input_ids=inputs,attention_mask=torch.ones_like(inputs),labels=labels).loss
        assert torch.isfinite(loss)
        loss.backward();torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True);opt.step()
        journal.append(dict(step=step,index=idx,group=row["group"],loss=float(loss.detach())))
        if step%8==0:print("VOICE_R1B_TRAIN "+json.dumps(journal[-1]),flush=True)
    final=tensor_digest(model);assert initial!=final
    model.eval();model.config.use_cache=True
    model.save_pretrained(str(out/"quarantine_candidate"),safe_serialization=True)
    (out/"training.json").write_text(json.dumps(dict(steps=journal,initial_sha256=initial,final_sha256=final,production_changed=False),indent=2))
    return model
