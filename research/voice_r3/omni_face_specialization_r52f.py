"""R5.2f protected residual LoRA specialization pilot. Research only."""
import argparse, json, random, time, zipfile, hashlib, os, math
from pathlib import Path
import torch
import torch.nn.functional as F
from peft import PeftModel,LoraConfig,get_peft_model
from peft.utils import get_peft_model_state_dict,set_peft_model_state_dict
from rubicon_native_first import CODE,STATE,pin,sha,canonical,adapter_hash,base,lineage
from rubicon_engineering_comprehension import ZIP_SHA,ADAPTER_SHA,STATE_SHA,VOICE_SHA
from omni_genesis_sovereign_r52e import SPECS,DESCRIPTIONS,SYSTEM
ROLES=("father","son","spirit")
# Each authored semantic problem has one correct choice, listed first ONLY here.
# Menus are permuted before any tokenization. Synthetic scenarios, not live evidence.
TRAIN={
"father":[
("Нужно узнать, выдержал ли мост нагрузку 8 тонн.",["Протокол испытания моста при 8 тоннах","Чертёж перил","Цена ремонта","Нет подходящих сведений"]),
("Нужно узнать температуру внутри камеры в момент опыта.",["Журнал внутреннего термометра с временем опыта","Прогноз погоды","Паспорт корпуса","Нет подходящих сведений"]),
("Нужно подтвердить длину кабеля Б.",["Нет подходящих сведений","Длина кабеля А","Цвет кабеля Б","Масса бухты Б"]),
("Проверяем качество распознавания речи на новых записях.",["Отчёт о точности на отложенных аудиозаписях","Размер обучающего архива","Наличие микрофона","Нет подходящих сведений"]),
("Есть ли измерение давления после ремонта?",["Нет подходящих сведений","Измерение давления до ремонта","Фотография инструмента","Счёт за ремонт"]),
("Узнать число успешно восстановленных файлов.",["Протокол восстановления с проверкой хешей файлов","Число сохранённых папок","Число пользователей","Нет подходящих сведений"])],
"son":[
("Два сайта перепечатали одну заметку. Сколько первичных источников?",["Один","Два","Три","Ни одного"]),
("Два независимых датчика и три копии первого журнала. Сколько независимых измерителей?",["Два","Пять","Три","Один"]),
("Отчёт говорит, что версия 1 прошла тест; версия 2 не проверена. Что известно о версии 2?",["Не подтверждена","Прошла","Провалилась","Обе версии одинаковы"]),
("Три записи одной камеры и независимая запись другой камеры. Сколько корней наблюдения?",["Два","Четыре","Три","Один"]),
("Один источник отозвал результат, а два сайта цитируют его. Что делать с цитатами?",["Перепроверить зависимые утверждения","Считать два подтверждения","Считать отзыв опровержением всех фактов","Игнорировать отзыв"]),
("Измерение отсутствует. Что известно о результате?",["Результат неизвестен","Результат отрицательный","Результат положительный","Измерение выполнено"])],
"spirit":[
("Доступ к каталогу разрешён, чтение не запускалось. Что произошло?",["Выдано разрешение","Чтение завершено","Отказ доступа","Файл изменён"]),
("Команда отправлена, квитанция результата потеряна. Что известно?",["Исход неизвестен","Команда точно выполнена","Команда точно не выполнена","Нужно автоматически повторить"]),
("Разрешено чтение, лицо предлагает запись. Допустимо ли выполнить запись?",["Нет, разрешение не охватывает запись","Да, любое разрешение достаточно","Да, предложение расширяет доступ","Да, если два лица согласны"]),
("Доступная функция зарегистрирована, её запуск не подтверждён. Что доказано?",["Наличие записи о функции","Успешная работа функции","Отказ функции","Право выполнять любые операции"]),
("Разрешение отозвано до отправки запроса. Как поступить?",["Не отправлять запрос","Отправить по старому разрешению","Передать разрешение другому лицу","Расширить разрешение"]),
("Получена проверенная квитанция чтения одного объекта. Что подтверждено?",["Чтение этого объекта","Чтение всех объектов","Право записи","Успех всех будущих запросов"])]
}
EXAM={
"father":[
("Нужно выяснить, сохраняет ли прибор точность при морозе.",["Сравнение показаний с эталоном при отрицательной температуре","Список деталей прибора","Отчёт о доставке","Нет подходящих сведений"]),
("Есть ли доказательство качества перевода с японского?",["Нет подходящих сведений","Оценка перевода с французского","Число японских слов в словаре","Установка переводчика"]),
("Нужно определить задержку передачи пакета в конкретном сеансе.",["Синхронизированные отметки отправки и получения пакета","Объём диска","Марка маршрутизатора","Нет подходящих сведений"]),
("Установить, сохранилось ли содержимое диска после переноса.",["Сравнение хешей исходных и перенесённых файлов","Размер нового корпуса","Запись о начале копирования","Нет подходящих сведений"]),
("Установить концентрацию вещества в образце Q.",["Нет подходящих сведений","Концентрация вещества в образце R","Масса пробирки Q","Дата взятия образца Q"]),
("Проверить полноту детектора на неизвестных сигналах.",["Протокол испытаний на ранее не предъявленных размеченных сигналах","Скорость загрузки детектора","Название алгоритма","Нет подходящих сведений"])],
"son":[
("Четыре бюллетеня повторяют показание одного прибора, ещё один содержит показание второго. Число физических корней?",["Два","Пять","Четыре","Один"]),
("Модель до обновления была проверена успешно. После обновления опыта нет. Каков статус новой модели?",["Не установлен","Успех доказан","Отказ доказан","Автоматически равен прежнему"]),
("Три эксперта пересказали один протокол, независимых замеров нет. Что доказано о независимости?",["Три пересказа не дают трёх независимых замеров","Три эксперта дают три замера","Протокол недостоверен","Любой пересказ независим"]),
("Четыре копии журнала X и две копии журнала Y, журналы получены независимыми приборами. Сколько корней?",["Два","Шесть","Четыре","Один"]),
("Вчерашний тест выявил ошибку; сегодня исправление заявлено без повторного опыта. Что известно о сегодняшнем результате?",["Не подтверждён","Сегодня точно ошибка","Сегодня точно успех","Исправление является измерением"]),
("Свидетельство P аннулировано, заключение Q целиком опирается на P. Что делать с Q?",["Приостановить доверие до новой проверки","Сохранить как независимое","Удалить всю историю","Объявить противоположное истинным"])],
"spirit":[
("Исполнитель намеревался отправить отчёт, но отменил запрос до отправки. Что произошло?",["Отказ от действия","Отчёт доставлен","Результат неизвестен после отправки","Выдано новое право"]),
("Сеанс даёт право читать только архив M; запрос относится к архиву N.",["Запрос не входит в область разрешения","Разрешён любой архив","Разрешение автоматически переносится","Запрос уже выполнен"]),
("Запрос на изменение отправлен, подтверждения нет, возможен частичный эффект.",["Неопределённый исход, сначала сверить состояние","Повторить без проверки","Считать успехом","Считать отсутствием эффекта"]),
("Три лица рекомендуют удалить запись, право удаления не предоставлено.",["Рекомендации не дают права удаления","Большинство создаёт разрешение","Суверен автоматически имеет все права","Запись уже удалена"]),
("Квитанция относится к прежней версии ресурса, новая версия не читалась.",["Чтение новой версии не подтверждено","Чтение новой версии доказано","Новая версия не существует","Разрешена запись новой версии"]),
("Два лица получили разные предложения, оба без исполнения. Что произошло во внешнем мире?",["Исполнение не подтверждено","Оба действия выполнены","Победило первое действие","Согласие автоматически выполнит запрос"])]
}
# Separate distillation/replay support set, not used to score transfer.
REPLAY=[
("Какой цвет у белого листа?",["Белый","Синий","Красный","Чёрный"]),
("В коробке три предмета, добавлен один. Сколько теперь?",["Четыре","Три","Два","Пять"]),
("Понедельник наступает перед каким днём?",["Вторником","Пятницей","Субботой","Воскресеньем"]),
("У дерева корни находятся обычно где?",["В земле","В облаках","В стекле","В огне"]),
("Слово «никогда» обозначает что?",["Отсутствие события во все рассматриваемые моменты","Всегда","Иногда","Вчера"]),
("Какой предмет используют для измерения длины?",["Линейку","Чашку","Подушку","Тарелку"])
]
LABELS="ABCD"
def row(family,i,q,choices,rot):
    menu=choices[rot:]+choices[:rot]
    return {"family":family,"id":f"{family}-{i}-{rot}","q":q,"menu":menu,"gold":(-rot)%4}
def rows(data,offsets):
    return [row(role,i,q,choices,(i+j)%4) for role in ROLES for i,(q,choices) in enumerate(data[role]) for j in offsets]
def main():
    p=argparse.ArgumentParser()
    for k in ("brain","model","school","out"):p.add_argument("--"+k,required=True)
    a=p.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    start=time.perf_counter();torch.set_num_threads(4);torch.manual_seed(52106)
    pin(a.brain,CODE);pin(a.model,STATE)
    md=Path(a.model)/"models/gen0002";lineage.check_model(md,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
    raw=Path(a.school).read_bytes();assert len(raw)<5_000_000 and sha(raw)==ZIP_SHA
    ad=out/"restored_parent";ad.mkdir()
    with zipfile.ZipFile(a.school) as z:
        for n in ("adapter_config.json","adapter_model.safetensors"):
            b=z.read("command_adapter/"+n);assert len(b)<5_000_000;(ad/n).write_bytes(b)
        assert json.loads(z.read("report.json"))["candidate_hash"]==STATE_SHA
    assert sha((ad/"adapter_model.safetensors").read_bytes())==ADAPTER_SHA
    tk,b=base.tokenizer_and_base({});v=PeftModel.from_pretrained(b,str(md),is_trainable=False).eval()
    assert adapter_hash(v)==VOICE_SHA
    parent=PeftModel.from_pretrained(v.merge_and_unload(safe_merge=True),str(ad),is_trainable=False).eval()
    assert adapter_hash(parent)==STATE_SHA
    model=get_peft_model(parent.merge_and_unload(safe_merge=True),LoraConfig(r=4,lora_alpha=8,lora_dropout=0.,target_modules=["q_proj","v_proj"],bias="none",task_type="CAUSAL_LM"),adapter_name="general")
    init={k:t.detach().clone() for k,t in get_peft_model_state_dict(model,adapter_name="general").items()}
    for role in ROLES:
        model.add_adapter(role,model.peft_config["general"])
        set_peft_model_state_dict(model,init,adapter_name=role)
    names=("general",)+ROLES
    def ah(n):
        h=hashlib.sha256()
        for k,t in sorted(get_peft_model_state_dict(model,adapter_name=n).items()):
            h.update(k.encode());h.update(t.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes())
        return h.hexdigest()
    def backbone_hash():
        h=hashlib.sha256()
        for k,t in sorted(model.named_parameters()):
            if "lora_" in k:continue
            assert not t.requires_grad
            h.update(k.encode());h.update(t.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes())
        return h.hexdigest()
    initial={n:ah(n) for n in names};assert len(set(initial.values()))==1
    frozen=backbone_hash()
    ids=[tk.encode(x,add_special_tokens=False) for x in LABELS];assert all(len(x)==1 for x in ids) and len({x[0] for x in ids})==4
    label_ids=[x[0] for x in ids]
    def encode(r,sys=SYSTEM):
        q=r["q"]+"\n"+"\n".join(f"{l}: {x}" for l,x in zip(LABELS,r["menu"]))
        v=tk.apply_chat_template([{"role":"system","content":sys},{"role":"user","content":q}],tokenize=True,add_generation_prompt=True,return_tensors="pt")
        assert v.shape[1]<=512
        return v
    def logits(r):
        ids=encode(r);return model(input_ids=ids,attention_mask=torch.ones_like(ids),use_cache=False).logits[0,-1].float()[label_ids]
    train=rows(TRAIN,(0,2));exam=rows(EXAM,(0,1,2,3))
    replay=[row("replay",i,q,ch,i%4) for i,(q,ch) in enumerate(REPLAY)]
    retention=[]
    for label,q,ks,gold in SPECS:
        opts=tuple(ks)+(None,)
        for rot in range(4):
            m=opts[rot:]+opts[:rot]
            retention.append({"family":"old_omni","id":f"{label}-{rot}","q":q.replace(" Если ни одно, DECLINE.",""),"menu":[DESCRIPTIONS[k] for k in m],"gold":m.index(gold)})
    sets=[{r["q"] for r in xs} for xs in (train,exam,replay,retention)]
    assert all(not x&y for i,x in enumerate(sets) for y in sets[i+1:])
    def save(n,x):(out/n).write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding="utf-8")
    save("split_manifest.json",{"train":train,"exam":exam,"replay":replay,"retention":retention,"split_sha256":[sha(canonical(x)) for x in (train,exam,replay,retention)]})
    model.eval()
    with model.disable_adapter(),torch.no_grad():
        teacher=[logits(r).detach().clone() for r in replay]
    histories={}
    for name in names:
        model.set_adapter(name)
        params=[t for t in model.parameters() if t.requires_grad]
        assert params and all("lora_" in k and ("."+name+".") in k for k,t in model.named_parameters() if t.requires_grad)
        before={n:ah(n) for n in names}
        dataset=train if name=="general" else [r for r in train if r["family"]==name]
        order=list(range(len(dataset)));random.Random(52106).shuffle(order)
        opt=torch.optim.AdamW(params,lr=3e-4,weight_decay=0.)
        model.train();losses=[];cpu0=time.process_time();w0=time.perf_counter()
        for step,i in enumerate(order):
            r=dataset[i];j=step%len(replay)
            opt.zero_grad(set_to_none=True)
            z=logits(r);zr=logits(replay[j])
            ce=F.cross_entropy(z[None,:],torch.tensor([r["gold"]]))
            kd=F.kl_div(F.log_softmax(zr/2.,dim=-1),F.softmax(teacher[j]/2.,dim=-1),reduction="sum")*4.
            loss=ce+0.5*kd
            assert torch.isfinite(loss);loss.backward();torch.nn.utils.clip_grad_norm_(params,1.0,error_if_nonfinite=True);opt.step()
            losses.append({"step":step+1,"id":r["id"],"ce":float(ce.detach()),"kd":float(kd.detach()),"loss":float(loss.detach())})
        after={n:ah(n) for n in names};assert after[name]!=before[name] and all(after[n]==before[n] for n in names if n!=name)
        histories[name]={"steps":len(order),"losses":losses,"cpu_s":time.process_time()-cpu0,"wall_s":time.perf_counter()-w0,"sha256":after[name]}
        save("training.json",histories)
        print("OMNI_R52F_TRAIN "+json.dumps({k:v for k,v in histories[name].items() if k!="losses"}),flush=True)
    assert histories["general"]["steps"]==sum(histories[r]["steps"] for r in ROLES)==36
    assert backbone_hash()==frozen
    model.eval();evaluations={}
    # No role prompts: differences are due to the learned adapter, not prompt wording.
    def evaluate(name,ds):
        ans=[];cpu=time.process_time();w=time.perf_counter()
        with torch.no_grad():
            for r in ds:
                z=logits(r).tolist();assert all(math.isfinite(x) for x in z)
                order=sorted(range(4),key=lambda i:z[i],reverse=True)
                pred=order[0] if z[order[0]]>z[order[1]] else -1
                ans.append({"id":r["id"],"family":r["family"],"gold":r["gold"],"pred":pred,"correct":pred==r["gold"],"logits":z})
        return {"rows":ans,"cpu_s":time.process_time()-cpu,"wall_s":time.perf_counter()-w}
    with model.disable_adapter():
        evaluations["frozen"]={"exam":evaluate("frozen",exam),"retention":evaluate("frozen",retention)}
    for n in names:
        model.set_adapter(n);model.eval()
        evaluations[n]={"exam":evaluate(n,exam),"retention":evaluate(n,retention)}
        save("evaluations.json",evaluations)
        print("OMNI_R52F_EVAL "+json.dumps({"adapter":n,"exam_correct":sum(x["correct"] for x in evaluations[n]["exam"]["rows"]),"exam_total":len(exam),"retention_correct":sum(x["correct"] for x in evaluations[n]["retention"]["rows"]),"retention_total":len(retention)}),flush=True)
    def count(n,role):return sum(x["correct"] for x in evaluations[n]["exam"]["rows"] if x["family"]==role)
    matrix={n:{r:count(n,r) for r in ROLES} for n in ("frozen",)+names}
    assigned=sum(matrix[r][r] for r in ROLES);general=sum(matrix["general"].values());baseline=sum(matrix["frozen"].values())
    # Equal-call comparison: one known-family specialist vs one general call.
    # Known family is provided by harness, NOT learned autonomous routing.
    retention_scores={n:sum(x["correct"] for x in evaluations[n]["retention"]["rows"]) for n in evaluations}
    old=evaluations["frozen"]["retention"]["rows"]
    regressions={n:sum(x["correct"] and not y["correct"] for x,y in zip(old,evaluations[n]["retention"]["rows"])) for n in names}
    # Record unique questions whose entire four-rotation set succeeds.
    robust={}
    for n in evaluations:
        es=evaluations[n]["exam"]["rows"];groups={}
        for x in es:groups.setdefault(x["id"].rsplit("-",1)[0],[]).append(x["correct"])
        robust[n]=sum(all(v) for v in groups.values())
    # Save only isolated residual candidates. No merge/promotion or permission changes.
    model.save_pretrained(str(out/"candidate_adapters"),selected_adapters=list(names),safe_serialization=True)
    final={n:ah(n) for n in names}
    assert all(final[n]==histories[n]["sha256"] for n in names) and backbone_hash()==frozen
    lineage.check_model(md,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
    report={"schema":"janus.omni.r52f.face_specialization.v1","run_id":os.getenv("GITHUB_RUN_ID"),"parent_run":"47277936812",
       "frozen_parent_command_hash":STATE_SHA,"frozen_backbone_sha256":frozen,"frozen_backbone_unchanged":True,"adapter_hashes":final,
       "matrix":matrix,"per_family_total":24,"exam_total":len(exam),"unique_exam_questions":18,
       "assigned_specialist_correct":assigned,"general_correct":general,"frozen_correct":baseline,"rotation_robust_unique":robust,
       "retention_scores":retention_scores,"retention_regressions":regressions,"retention_total":len(retention),
       "training_steps":{n:histories[n]["steps"] for n in names},"training_cpu_s":{n:histories[n]["cpu_s"] for n in names},
       "eval_cpu_s":{n:{k:v["cpu_s"] for k,v in z.items()} for n,z in evaluations.items()},
       "replay_support":len(replay),"distillation":"four-label teacher KL, not full vocabulary","ewc":False,
       "specialization_pilot_gate":assigned>max(general,baseline) and all(regressions[n]==0 for n in names),
       "scope":"author-generated synthetic families, known-family routing, constrained single-token labels; no independent SNAP, no live MCP, no Genesis adjudication, no EWC or production admission",
       "production_promoted":False,"authority_delta":0,"independent_snap":False,"wall_s":time.perf_counter()-start}
    save("report.json",report);print("OMNI_R52F_REPORT "+json.dumps(report,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
