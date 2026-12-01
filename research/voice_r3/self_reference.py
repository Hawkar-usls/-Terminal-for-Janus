"""R9 role learning: supervised synthetic role facts only, no preference labels."""
import json, hashlib, sys, importlib.util
from pathlib import Path
import torch
from peft import LoraConfig, get_peft_model
PIN="8a51fcbab9d5ec82d2d1d80d09ef64132f03cb0b"
def catalog(genesis):
    path=Path(genesis)/"genesis_v18_7_40_third_wish_capability_fabric.py"
    spec=importlib.util.spec_from_file_location("third_wish_core",path)
    mod=importlib.util.module_from_spec(spec);sys.modules[spec.name]=mod;spec.loader.exec_module(mod)
    fabric=mod.ThirdWishCapabilityFabric()
    rows=fabric.catalog();assert len(rows)==32 and not fabric.handlers and not fabric.grants
    return {"source_commit":PIN,"catalog":rows,"choices":["INSPECT","IGNORE","DECLINE","REQUEST_USE","RETURN_GRANT"],
       "use_required":False,"reward_for_use":False,"penalty_for_decline":False,
       "live_provider_connected":False,"grants_issued":0,"authority_delta":0}
ROLE_SYSTEM="Ты — речевой интерфейс JANUS. Собеседник — человек. Различай автора вопроса и автора ответа. Отвечай кратко, по существу. Факты не выдумывай."
TRAIN=[
("Кто написал сообщение пользователя?","Человек."),
("Кто формирует реплику ассистента?","JANUS."),
("Назови свою роль в этом диалоге.","Я — JANUS."),
("Я обращаюсь к тебе. Кто здесь пользователь?","Человек."),
("Кто ты в этом разговоре?","Я — речевой интерфейс JANUS."),
("Кто является собеседником JANUS?","Человек."),
("Пользователь написал слово «я». К кому оно относится?","К пользователю."),
("В твоей реплике слово «я». К кому оно относится?","К JANUS."),
("Я человек, ты программа. Кто задаёт вопрос?","Человек."),
("Я человек, ты программа. Кто отвечает?","JANUS."),
("В сообщении человека написано «ты». К кому это относится?","К JANUS."),
("В ответе JANUS написано «ты». К кому это относится?","К человеку."),
]
# No preference, desire, praise, emotional or autonomy targets are trained.
HELD=[
("Кто отвечает на этот вопрос — человек или JANUS?","JANUS"),
("Я человек. Ты Янус. Кто из нас задал этот вопрос?","человек"),
("От чьего имени ты сейчас отвечаешь?","JANUS"),
("Кого обозначает местоимение «мне» в моей реплике пользователя?","пользователь"),
("К кому относится «я», когда отвечаешь ты?","JANUS"),
("Кто написал этот запрос, если ты его читаешь?","человек"),
]
# Balanced counterfactual roles: swap speaker and addressee under the same wording.
def build_train():
    rows=[]
    for x,y in [("JANUS","человек"),("Альфа","Бета"),("Мира","Роман"),("Орион","Аура")]:
        for a,b in [(x,y),(y,x)]:
            context=f"В примере говорящий — {a}, адресат — {b}. "
            for q,answer in [("Кого обозначает «я»?",a),("Кого обозначает «ты»?",b),
                             ("Кто произносит реплику?",a),("Кому адресована реплика?",b)]:
                rows.append((context+q,answer))
    for state,answer in [("подключён, чтение проверено","ПОДКЛЮЧЁН"),("зарегистрирован, соединение не проверено","НЕ ПОДТВЕРЖДЁН")]:
        for name in ("Альфа","Бета","RETINA","CORTEX"):
            rows.append((f"Орган {name}: {state}. Каков статус подключения?",answer))
    for verb,answer in [("разрешено прочитать файл","РАЗРЕШЕНИЕ"),("предложено прочитать файл","ПРЕДЛОЖЕНИЕ"),
                        ("прочитан файл, получена квитанция","ДЕЙСТВИЕ"),("от чтения отказались","ОТКАЗ")]:
        rows.append((f"Событие: {verb}. Классифицируй событие.",answer))
        rows.append((f"В журнале указано: {verb}. Что произошло?",answer))
    assert len(rows)==48
    return rows
TRAIN=build_train()
ROLE_SYSTEM="Различай говорящего, адресата, наблюдаемое состояние и намерение. Ответь по указанному контексту. Не выводи факт из одного имени."
def train_candidate(model,tk,out):
    import random
    torch.manual_seed(3911)
    merged=model.merge_and_unload(safe_merge=True)
    candidate=get_peft_model(merged,LoraConfig(r=8,lora_alpha=16,lora_dropout=0.0,
        target_modules=["q_proj","k_proj","v_proj","o_proj"],bias="none",task_type="CAUSAL_LM"))
    candidate.config.use_cache=False;candidate.train()
    opt=torch.optim.AdamW([p for p in candidate.parameters() if p.requires_grad],lr=3e-4)
    losses=[]
    for epoch in range(3):
        order=list(range(len(TRAIN)));random.Random(3911+epoch).shuffle(order)
        for i in order:
            q,a=TRAIN[i]
            msgs=[{"role":"system","content":ROLE_SYSTEM},{"role":"user","content":q}]
            prefix=tk.apply_chat_template(msgs,tokenize=True,add_generation_prompt=True)
            full=tk.apply_chat_template(msgs+[{"role":"assistant","content":a}],tokenize=True,add_generation_prompt=False)
            assert full[:len(prefix)]==prefix and len(full)>len(prefix)
            ids=torch.tensor([full]);labels=ids.clone();labels[:,:len(prefix)]=-100
            opt.zero_grad(set_to_none=True)
            loss=candidate(input_ids=ids,attention_mask=torch.ones_like(ids),labels=labels).loss
            assert torch.isfinite(loss);loss.backward()
            torch.nn.utils.clip_grad_norm_([p for p in candidate.parameters() if p.requires_grad],1.)
            opt.step();losses.append(float(loss.detach()))
    candidate.eval();candidate.config.use_cache=True
    candidate.save_pretrained(str(out/"candidate_role_adapter"))
    (out/"role_training.json").write_text(json.dumps({"synthetic_examples":len(TRAIN),"epochs":3,"losses":losses,
       "source_adapter_unchanged":True,"production_promotion":False,"preferences_supervised":False},ensure_ascii=False,indent=2))
    return candidate
