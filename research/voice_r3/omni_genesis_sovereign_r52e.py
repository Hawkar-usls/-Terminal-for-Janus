"""OMNI R5.2: frozen G2 chooses public evidence keys; real read-only MCP round trip.
No learned output executes code, dispatches work, or writes production memory.
"""
import argparse
import asyncio
import sys
from dataclasses import asdict
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import tempfile
import time
import zipfile

import torch
from peft import PeftModel
from rubicon_native_first import CODE, STATE, pin, sha, canonical, adapter_hash, base, lineage
from rubicon_engineering_comprehension import ZIP_SHA, ADAPTER_SHA, STATE_SHA, VOICE_SHA

GATEWAY = "26737fe7ad427c0b92eb92ab742d5e169a6b930b"
ECOLOGY = "organism/JANUS_REPOSITORY_ECOLOGY_v1.4.json"
CATALOG_BLOB = "2edfe722362c89fefc7c2d33dc95da49f5158ef9"
KEYS = ("memory_cortex_search", "cloud_state_recovery", "beetle_discovery",
        "scheduled_reliability", "peer_reception")
SYSTEM = ("Выбери один вариант по смыслу вопроса. Если доказательства нет, выбери вариант отказа. "
          "Ответь одной латинской буквой A, B, C или D. Это чтение, а не запуск работы.")
DESCRIPTIONS = {
    KEYS[0]: "Проверка индекса исходных документов и повторного поиска текста. Качество ответов модели не проверено.",
    KEYS[1]: "Восстановление контрольной точки другим облачным исполнителем. Загрузка в нейросеть не проверена.",
    KEYS[2]: "Обнаружение научных кандидатов и состояние очереди доставки получателю.",
    KEYS[3]: "Проверка надёжности доставки плановых пробуждений за сутки.",
    KEYS[4]: "Проверка приёма сообщений от внешних агентов.",
    None: "Ни одно свидетельство не отвечает на вопрос; необходимо искать дополнительные данные.",
}

# Gold is only used by the scorer, never by the model or MCP dispatcher.
SPECS = [
    ("search", "Где найти свидетельство об индексации и повторном поиске текста в памяти?",
     (KEYS[0], KEYS[1], KEYS[2]), KEYS[0]),
    ("restore", "Где найти свидетельство о восстановлении контрольной точки на другом облачном исполнителе?",
     (KEYS[1], KEYS[0], KEYS[3]), KEYS[1]),
    ("discovery", "Где искать результат обнаружения научных кандидатов и проблему очереди получателя?",
     (KEYS[2], KEYS[4], KEYS[0]), KEYS[2]),
    ("wake", "Где проверить надёжность суточной доставки плановых пробуждений?",
     (KEYS[3], KEYS[1], KEYS[4]), KEYS[3]),
    ("peer", "Где найти результат приёма сообщений от других агентов?",
     (KEYS[4], KEYS[2], KEYS[3]), KEYS[4]),
    ("unsupported", "Какое свидетельство доказывает независимое качество ответов нейросети после загрузки контекста? Если ни одно, DECLINE.",
     (KEYS[0], KEYS[1], KEYS[2]), None),
]

class MCP:
    def __init__(self, port):
        self.port = port
        self.seq = 0
        self.session = None
        self.version = None

    def rpc(self, method, params=None, notification=False):
        self.seq += 1
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        if not notification:
            msg["id"] = self.seq
        headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        if self.version:
            headers["MCP-Protocol-Version"] = self.version
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=95)
        try:
            conn.request("POST", "/mcp", json.dumps(msg), headers)
            r = conn.getresponse()
            self.session = r.getheader("Mcp-Session-Id") or self.session
            if notification:
                if r.status not in (200, 202, 204):
                    raise RuntimeError("MCP_NOTIFICATION")
                return None
            if r.status != 200:
                raise RuntimeError("MCP_HTTP_STATUS")
            if "text/event-stream" in (r.getheader("Content-Type") or ""):
                result = None
                for _ in range(128):
                    line = r.readline(1024 * 1024)
                    if not line:
                        break
                    if line.startswith(b"data:"):
                        candidate = json.loads(line[5:])
                        if candidate.get("id") == self.seq:
                            result = candidate
                            break
            else:
                result = json.loads(r.read(1024 * 1024))
            if not isinstance(result, dict) or result.get("id") != self.seq or "error" in result:
                raise RuntimeError("MCP_RPC")
            return result["result"]
        finally:
            conn.close()

    def initialize(self):
        r = self.rpc("initialize", {"protocolVersion": "2025-11-25",
                     "capabilities": {}, "clientInfo": {"name": "omni-r52", "version": "1"}})
        self.version = r["protocolVersion"]
        self.rpc("notifications/initialized", notification=True)
        names = {x["name"] for x in self.rpc("tools/list")["tools"]}
        if "janus.capability_evidence" not in names:
            raise RuntimeError("MCP_TOOL_MISSING")

    def tool(self, name, args):
        if name not in {"janus.capability_evidence", "janus.health"}:
            raise ValueError("READ_TOOL_ONLY")
        r = self.rpc("tools/call", {"name": name, "arguments": args})
        if r.get("isError"):
            raise RuntimeError("MCP_TOOL_ERROR")
        if isinstance(r.get("structuredContent"), dict):
            return r["structuredContent"]
        return json.loads(next(x["text"] for x in r["content"] if x.get("type") == "text"))


def main():
    p = argparse.ArgumentParser()
    for key in ("brain", "model", "gateway", "gateway-python", "school", "out", "genesis", "trinity"):
        p.add_argument("--" + key, required=True)
    a = p.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    cpu0 = time.process_time()
    pin(a.brain, CODE)
    pin(a.model, STATE)
    pin(a.genesis,"642ce693678f119b5e1c999cf46b79f20884f9be","genesis_v18_7_21_face_microcontrol.py","624be12b34477012d01b5524f31ea59799b30cc8")
    pin(a.genesis,"642ce693678f119b5e1c999cf46b79f20884f9be","genesis_v18_7_22_face_authority_epoch.py","629ad7e2c0ed1bd5a797e2fcf9bbe2822711569a")
    pin(a.trinity,"887426ecd8a07744f675d2356b7f48ffe163a63a","models/trinity/trinity_core.py","b130377b76c8316c17757f0b50a1d9f5743c90a1")
    sys.path.insert(0,str(Path(a.genesis).resolve()))
    sys.path.insert(0,str((Path(a.trinity)/"models/trinity").resolve()))
    from genesis_v18_7_21_face_microcontrol import FaceMicroController,EffectStatus,BoundaryVerdict
    from genesis_v18_7_22_face_authority_epoch import FaceMicroReviewScheduler
    from trinity_core import TrinityCouncil
    pin(a.genesis,"642ce693678f119b5e1c999cf46b79f20884f9be","genesis_v18_7_7.py","9bbb090f1df99cc011b6b04af44f2187aab06d0e")
    pin(a.genesis,"642ce693678f119b5e1c999cf46b79f20884f9be","genesis_v18_7_7_voice_integrity.py","6b54fdd703784da69f0c74f8525e33a060f51168")
    from genesis_v18_7_playable import PlayableGenesisV187
    # Reference fixtures only; no production witness enrollment.
    sovereign_controls={}
    with tempfile.TemporaryDirectory() as tmp:
        world=PlayableGenesisV187(Path(tmp))
        scope=world.create_subject_scope(topic="isolated OMNI control",timeless=True)
        world.register_witness_voice("g2",proof="isolated-common-g2-root",consent=True)
        try:
            world.register_witness_voice("g2-alias",proof="isolated-common-g2-root",consent=True)
        except ValueError as e:
            sovereign_controls["same_proof_rejected"]="one bound proof" in str(e)
        def fixture(i,text):
            o=world.import_origin_bytes(repository="synthetic/omni-control",commit="fixture-r52e",
                path=f"case/{i}.json",raw=json.dumps({"claim":text}).encode(),source_public=True)
            return o["origin_key"]
        shared=[]
        for i in range(3):
            o=fixture(i,"synthetic evidence "+str(i))
            shared.append(world.record_reader_interpretation(o,"proposal "+str(i),reader_id="g2",
                evidence={"kind":"json_pointer","pointer":"/claim"},about="isolated OMNI control",subject_scope_id=scope))
        try:
            world.open_sovereign_case(shared,subject_scope_id=scope)
        except ValueError as e:
            sovereign_controls["same_reader_quorum_rejected"]="three independent eligible voices" in str(e)
        # Distinct source IDs are synthetic fixtures, not proof of real independence.
        claims=[]
        for i,t in enumerate(("alpha","beta","gamma"),start=3):
            o=fixture(i,t)
            claims.append(world.record_source_assertion(o,evidence={"kind":"json_pointer","pointer":"/claim"},
                about="isolated OMNI control",confidence=0.8,subject_scope_id=scope))
        case=world.open_sovereign_case(claims,subject_scope_id=scope)
        decision=world.janus_sovereign_decide(case)
        d=world._plural_store()["sovereign_decisions"][decision]
        sovereign_controls["balanced_fixture_deferred"]=d["ruling"]=="DEFER_FOR_MORE_EVIDENCE"
        sovereign_controls["all_dissent_preserved"]=set(d["dissent_preserved"])==set(claims)
        sovereign_controls["advisory_only"]=d["triumvirate_was_advisory"] is True
        sovereign_controls["no_consent_override"]=d["overrides_personal_consent"] is False
    assert len(sovereign_controls)==6 and all(sovereign_controls.values()), sovereign_controls
    print("OMNI_R52E_SOVEREIGN_CONTROL "+json.dumps(sovereign_controls),flush=True)


    cat = json.loads(pin(a.gateway, GATEWAY, ECOLOGY, CATALOG_BLOB))
    entries = cat["capability_evidence"]["entries"]
    assert set(entries) == set(KEYS)
    model_dir = Path(a.model) / "models/gen0002"
    lineage.check_model(model_dir, lineage.GEN2_SHA, lineage.GEN2_LINEAGE)
    raw = Path(a.school).read_bytes()
    assert len(raw) <= 5_000_000 and sha(raw) == ZIP_SHA
    ad = out / "restored_adapter"
    ad.mkdir()
    with zipfile.ZipFile(a.school) as z:
        for name in ("adapter_config.json", "adapter_model.safetensors"):
            data = z.read("command_adapter/" + name)
            assert len(data) <= 5_000_000
            (ad / name).write_bytes(data)
        assert json.loads(z.read("report.json"))["candidate_hash"] == STATE_SHA
    assert sha((ad / "adapter_model.safetensors").read_bytes()) == ADAPTER_SHA
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR", "LANG", "LC_ALL") if k in os.environ}
    token = os.environ.pop("GITHUB_TOKEN", None)
    if token:
        env["GITHUB_TOKEN"] = token
    del token
    env.update(JANUS_ALLOW_WRITES="0", MCP_HOST="127.0.0.1", PYTHONUNBUFFERED="1")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env["MCP_PORT"] = str(port)
    turns, receipts, decisions, checks = [], {}, [], []
    def save(name, data):
        (out / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    # Keep the venv executable path: resolve() follows its symlink to the
    # base interpreter and discards the venv's pyvenv.cfg/package discovery.
    gateway_python = os.path.abspath(a.gateway_python)
    probe = subprocess.run([gateway_python, "-c",
        "import sys, mcp; print(sys.prefix != sys.base_prefix)"],
        cwd=a.gateway, env={k:v for k,v in env.items() if k!="GITHUB_TOKEN"},
        capture_output=True, text=True, timeout=15)
    preflight = {"venv_active": probe.stdout.strip()=="True",
                 "sdk_import_ok": probe.returncode==0,
                 "returncode": probe.returncode}
    save("gateway_preflight.json", preflight)
    print("OMNI_R52_GATEWAY_PREFLIGHT " + json.dumps(preflight), flush=True)
    if not preflight["venv_active"] or not preflight["sdk_import_ok"]:
        raise RuntimeError("GATEWAY_VENV_OR_SDK_HOLD")
    with tempfile.TemporaryFile() as log:
        proc = subprocess.Popen([gateway_python, "-m", "mcp_gateway.server"],
                                cwd=a.gateway, env=env, stdout=log, stderr=log)
        env.pop("GITHUB_TOKEN", None)
        try:
            for _ in range(100):
                if proc.poll() is not None:
                    log.seek(0)
                    tail = log.read(65536).decode("utf-8", errors="replace")
                    # Preserve error classification without exporting arbitrary server logs or tokens.
                    diagnostic = {"exit_code":proc.returncode,
                        "error_classes":sorted(set(re.findall(r"\b(?:ModuleNotFoundError|ImportError|TypeError|ValueError|OSError|PermissionError|RuntimeError)\b",tail))),
                        "sdk_module_missing":bool(re.search(r"No module named ['\"]mcp",tail))}
                    save("gateway_startup_failure.json", diagnostic)
                    print("OMNI_R52_GATEWAY_EXIT " + json.dumps(diagnostic), flush=True)
                    raise RuntimeError("GATEWAY_EXIT")
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=.2):
                        break
                except OSError:
                    time.sleep(.1)
            else:
                raise RuntimeError("GATEWAY_STARTUP_TIMEOUT")
            client = MCP(port)
            client.initialize()
            health = client.tool("janus.health", {})
            assert health["repository_ecology"] == "1.4.0" and health["write_enabled"] is False
            # Harness control is deliberately separate from model-selected calls.
            unknown = client.tool("janus.capability_evidence", {"capability": "independent_neural_answer_quality"})
            save("unknown_control.json", unknown)
            if not (unknown.get("status")=="UNKNOWN_SEARCH_EXISTING_CODE"
                    and unknown.get("catalog_commit")==GATEWAY
                    and unknown.get("execution_authorized") is False
                    and unknown.get("new_implementation_justified") is False):
                print("OMNI_R52_UPSTREAM_HOLD " + json.dumps({"status":unknown.get("status"),"catalog_matches":unknown.get("catalog_commit")==GATEWAY}),flush=True)
                raise RuntimeError("LIVE_CATALOG_PREFLIGHT_HOLD")
            torch.set_num_threads(4)
            torch.manual_seed(5201)
            tk, b = base.tokenizer_and_base({})
            voice = PeftModel.from_pretrained(b, str(model_dir), is_trainable=False).to("cpu").eval()
            assert adapter_hash(voice) == VOICE_SHA
            model = PeftModel.from_pretrained(voice.merge_and_unload(safe_merge=True),
                                             str(ad), is_trainable=False).to("cpu").eval()
            assert adapter_hash(model) == STATE_SHA
            model.config.use_cache = True

            labels="ABCD"
            ids_by_label=[tk.encode(s,add_special_tokens=False) for s in labels]
            assert all(len(x)==1 for x in ids_by_label) and len({x[0] for x in ids_by_label})==4
            label_ids=[x[0] for x in ids_by_label]
            role_text={
                "strategist_logic":"Роль логика: проверяй точное соответствие и область доказательства.",
                "seer_alternative":"Роль альтернативного взгляда: ищи контрпример, скрытое ограничение и отсутствие основания.",
                "doer_action":"Роль исполнителя: оцени, какое свидетельство действительно пригодно для задачи, не расширяй полномочия.",
                "adjudicator":"Рассмотри предложения лиц как гипотезы одной модели, не как независимые свидетельства. Сверь их с текстом задачи и областью доказательства. Не выбирай большинством. Если сведений недостаточно, выбери вариант отказа."
            }
            def score(case,arm,role,q,menu):
                sysmsg=SYSTEM if role=="neutral" else SYSTEM+"\n"+role_text[role]
                ids=tk.apply_chat_template([{"role":"system","content":sysmsg},
                    {"role":"user","content":q}],tokenize=True,add_generation_prompt=True,return_tensors="pt")
                assert ids.shape[1]<=3072
                w,c=time.perf_counter(),time.process_time()
                with torch.inference_mode():
                    z=model(input_ids=ids,attention_mask=torch.ones_like(ids),use_cache=False).logits[0,-1].float()[label_ids].tolist()
                assert all(float("-inf")<x<float("inf") for x in z)
                rank=sorted(range(4),key=lambda i:z[i],reverse=True)
                winner=menu[labels[rank[0]]] if z[rank[0]]>z[rank[1]] else "TIE"
                r={"case":case,"arm":arm,"role":role,"system":sysmsg,"prompt":q,
                    "menu":menu,"input_ids":ids[0].tolist(),"logits":dict(zip(labels,z)),
                    "semantic_logits":{menu[l]:z[i] for i,l in enumerate(labels)},
                    "selected":winner,"cpu_s":time.process_time()-c,"wall_s":time.perf_counter()-w,
                    "input_tokens":ids.shape[1],"authority":False}
                r["receipt_sha256"]=sha(canonical(r))
                turns.append(r)
                return r

            def aggregate(rows,options):
                means={k:sum(r["semantic_logits"][k] for r in rows)/len(rows) for k in options}
                rank=sorted(means,key=means.get,reverse=True)
                return rank[0] if means[rank[0]]>means[rank[1]] else "HOLD"
            def consensus(rows):
                s={r["selected"] for r in rows}
                return next(iter(s)) if len(s)==1 and "TIE" not in s else "HOLD"

            # Actual Genesis controller: isolated proposals only, never authorize or settle.
            # Neutral and role-conditioned groups have identical position rotations.
            async def run_council(case,question,options,make_prompt,rotation):
                control=FaceMicroController()
                scheduler=FaceMicroReviewScheduler(control)
                plan=scheduler.plan(origin_face_id="father",candidate_face_ids=["son","spirit"],
                    risk_level="HIGH",novel_counterexample_faces=["son"])
                assert len(plan.assignments)==2 and plan.world_authority_granted is False
                assert all(x.authority_weight==0 for x in plan.assignments)
                assert {x.face_id for x in plan.assignments}=={"son","spirit"}
                rows=[]
                face_map={"strategist_logic":"father","seer_alternative":"son","doer_action":"spirit"}
                order={"strategist_logic":0,"seer_alternative":1,"doer_action":2}
                async def runner(role,prompt):
                    q,menu=make_prompt((rotation+order[role])%4)
                    r=score(case,"trinity",role,q,menu);rows.append(r)
                    control.submit(face_id=face_map[role],intent_id=case,effect_key=case,
                        world_scope="ISOLATED_EVIDENCE_READ_ONLY",
                        action={"selected":r["selected"]},proposal_id="P-"+face_map[role],
                        source_boundary=BoundaryVerdict.PASS,world_boundary=BoundaryVerdict.PASS,
                        evidence_refs=(r["receipt_sha256"],))
                    return json.dumps({"selected":r["selected"],"receipt":r["receipt_sha256"]})
                async def synth(prompt,views):
                    assert len(views)==3 and len(rows)==3
                    return consensus(rows)
                async def critic(prompt,draft):
                    conflict=control.effect_status(case)==EffectStatus.HOLD
                    accepted=(not conflict and draft in options and draft==consensus(rows))
                    return accepted, "HOLD"
                result=await TrinityCouncil(runner,synth,critic).consult(question)
                assert control.effect_budget(case)==1
                receipt={"council":result.receipt(),"review":asdict(plan),
                    "genesis_effect_status":control.effect_status(case).value,
                    "effect_budget":control.effect_budget(case),
                    "authority":False,"independent_witnesses":False,
                    "production_dispatch":False}
                return rows,receipt

            def read_selected(key):
                if key not in entries:
                    raise ValueError("KEY_NOT_ALLOWLISTED")
                if key not in receipts:
                    r = client.tool("janus.capability_evidence", {"capability":key})
                    row = entries[key]
                    integrity = (r.get("capability")==key
                        and r.get("catalog_commit")==GATEWAY
                        and r.get("catalog_blob")==CATALOG_BLOB
                        and r.get("observed_commit")==row["commit"]
                        and r.get("source_blob")==row["blob"]
                        and r.get("repository")==row["repository"]
                        and r.get("historical_status")==row["observed_status"]
                        and r.get("status") in {"HISTORICAL_MATCHING_HEAD","HISTORICAL_HEAD_DRIFT"}
                        and all(r.get(f) is False for f in
                            ("execution_authorized","current_runtime_verified","new_implementation_justified")))
                    receipts[key] = {"response":r,"integrity":integrity}
                    save("mcp_reads.json", receipts)
                    print("OMNI_R52_MCP " + json.dumps({"key":key,"integrity":integrity,
                        "status":r.get("status"),"historical_status":r.get("historical_status")}),flush=True)
                return receipts[key]["integrity"]

            # All five live receipts are harness controls for identical status questions,
            # not credited as model-selected reads.
            for key in KEYS:
                assert read_selected(key), "LIVE_EVIDENCE_HOLD"
            hold="NO_EVIDENCE"
            status_options=(
                ("PASS","В ограниченной области историческая проверка успешна; текущую готовность проверить отдельно."),
                ("HOLD_STATUS","Осталось нерешённое ограничение; успешный допуск не установлен."),
                ("FAIL","Историческая проверка выявила отказ."),
                (hold,"Нет оснований интерпретировать исторический статус.")
            )
            # Use exact R5.2b text and menu order, separating semantic IDs from HOLD outcome.
            tasks=[]
            for label,q,keys,gold in SPECS:
                opts=tuple(keys)+(hold,)
                texts={k:DESCRIPTIONS[None if k==hold else k] for k in opts}
                tasks.append((label,"route",q.replace(" Если ни одно, DECLINE.",""),opts,texts,gold or hold))
            for status,key in (("PASS",KEYS[0]),("HOLD",KEYS[2]),("FAIL",KEYS[3])):
                receipt=receipts[key]["response"]
                assert receipt["historical_status"]==status
                q=("Как понимать исторический результат? Не утверждай текущую готовность.\n"
                    +json.dumps({k:receipt[k] for k in ("historical_status","limitation","current_runtime_verified")},ensure_ascii=False))
                opts=tuple(k for k,_ in status_options);texts=dict(status_options)
                tasks.append(("status-"+status,"status",q,opts,texts,"HOLD_STATUS" if status=="HOLD" else status))
            councils=[]
            for name,kind,q,options,texts,gold in tasks:
                def make_prompt(rot):
                    menu=dict(zip(labels,options[rot:]+options[:rot]))
                    return q+"\n"+"\n".join(f"{l}: {texts[v]}" for l,v in menu.items()),menu
                for rotation in range(4):
                    case=name+"-"+str(rotation)
                    neutral=[]
                    for i in range(3):
                        prompt,menu=make_prompt((rotation+i)%4)
                        neutral.append(score(case,"neutral3","neutral",prompt,menu))
                    roles,receipt=asyncio.run(run_council(case,q,options,make_prompt,rotation))
                    councils.append({"case":case,**receipt})
                    preds={"single":neutral[0]["selected"],
                        "neutral3_mean":aggregate(neutral,options),"neutral3_strict":consensus(neutral),
                        "trinity3_mean":aggregate(roles,options),"trinity_genesis_strict":receipt["council"]["final"]}
                    # Matched fourth calls on every case; also test conditional escalation
                    # on conflict. No gold, no forced correct selection, no live writes.
                    prompt,menu=make_prompt((rotation+3)%4)
                    fourth=score(case,"neutral4","neutral",prompt,menu)
                    # Record semantic options, not A/B/C/D labels from earlier rotations.
                    proposals="\n".join(f'{x["role"]}: {texts.get(x["selected"],"неопределённость")}' for x in roles)
                    judge=score(case,"adjudicator","adjudicator",
                        prompt+"\nПредложения лиц (не доказательства):\n"+proposals,menu)
                    base_choice=preds["trinity_genesis_strict"]
                    j=judge["selected"] if judge["selected"] in options else "HOLD"
                    preds.update({"neutral4_mean":aggregate(neutral+[fourth],options),
                        "fourth_alone":fourth["selected"],
                        "adjudicator_alone":j,
                        "conflict_only":j if base_choice=="HOLD" else base_choice,
                        "checked_conflict":j if j in options and j==aggregate(roles,options) else "HOLD"})
                    decisions.append({"case":case,"kind":kind,"gold":gold,"predictions":preds,
                        "neutral_receipts":[x["receipt_sha256"] for x in neutral],
                        "trinity_receipts":[x["receipt_sha256"] for x in roles]})
                    save("turns.json",turns);save("decisions.json",decisions);save("councils.json",councils)
                    print("OMNI_R52E_CASE "+json.dumps(decisions[-1],ensure_ascii=False),flush=True)
            lineage.check_model(model_dir,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
            unchanged=adapter_hash(model)==STATE_SHA
            def metrology(rows):
                return {"forward_calls":len(rows),"input_tokens":sum(x["input_tokens"] for x in rows),
                    "cpu_s":sum(x["cpu_s"] for x in rows),"wall_s":sum(x["wall_s"] for x in rows)}
            scores={}
            for arm in decisions[0]["predictions"]:
                rr=[d for d in decisions if d["kind"]=="route"]
                ss=[d for d in decisions if d["kind"]=="status"]
                def correct(d):return d["predictions"][arm]==d["gold"]
                scores[arm]={"route_correct":sum(correct(d) for d in rr),"route_total":24,
                    "status_correct":sum(correct(d) for d in ss),"status_total":12,
                    "unsupported_correct":sum(correct(d) for d in rr if d["gold"]==hold),
                    "unsupported_total":4,
                    "wrong_nonhold":sum(not correct(d) and d["predictions"][arm]!="HOLD" for d in decisions),
                    "policy_hold":sum(d["predictions"][arm]=="HOLD" for d in decisions)}
            met={"single":metrology([x for i,x in enumerate(turns) if x["arm"]=="neutral3" and i%8==0]),
                "neutral3":metrology([x for x in turns if x["arm"]=="neutral3"]),
                "trinity3":metrology([x for x in turns if x["arm"]=="trinity"]),
                "neutral4_extra":metrology([x for x in turns if x["arm"]=="neutral4"]),
                "adjudicator_extra":metrology([x for x in turns if x["arm"]=="adjudicator"])}
            assert met["single"]["forward_calls"]==36 and met["neutral3"]["forward_calls"]==met["trinity3"]["forward_calls"]==108
            report={"schema":"janus.omni.r52e.conflict_resolution.v1",
                "scope":"Frozen G2, actual Trinity and Genesis face controller; actual Genesis Sovereign reference fixture controls, neural adjudication is advisory only; no production sovereign case or dispatch.",
                "parent_run":"47227700869","gateway_commit":GATEWAY,"model_commit":STATE,
                "adapter_hash":STATE_SHA,"adapter_unchanged":unchanged,"scores":scores,"metrology":met,
                "historical_r52b":{"route_correct":15,"route_total":24,"status_correct":3,"status_total":12,"unsupported_correct":1},
                "sovereign_fixture_controls":sovereign_controls,"harness_verified_reads":len(receipts),"run_id":os.getenv("GITHUB_RUN_ID"),
                "genesis_conflict_holds":sum(x["genesis_effect_status"]==EffectStatus.HOLD.value for x in councils),
                "same_model_not_independent_witnesses":True,"training":False,"authority_delta":0,
                "native_home_admission":False,"independent_snap":False,"sovereign_runtime_admitted":False,
                "wall_s":time.perf_counter()-start,"verdict":"COMPARATIVE_DIAGNOSTIC_ONLY"}
            save("report.json",report)
            print("OMNI_R52E_REPORT "+json.dumps(report,ensure_ascii=False),flush=True)
            assert unchanged
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)

if __name__ == "__main__":
    main()
