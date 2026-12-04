"""OMNI R5.2: frozen G2 chooses public evidence keys; real read-only MCP round trip.
No learned output executes code, dispatches work, or writes production memory.
"""
import argparse
from peft.utils import get_peft_model_state_dict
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
    for key in ("brain", "model", "gateway", "gateway-python", "school", "out", "genesis", "trinity", "faces", "home", "home-lock"):
        p.add_argument("--" + key, required=True)
    a = p.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    cpu0 = time.process_time()
    pin(a.brain, CODE)
    pin(a.model, STATE)
    pin(a.home,"bf7f7b99b56309128fd3f55c155fbccc42c4c29c","src/janus_spi/model_runtime.py","4b2060d61c17fc4bcbfc7abb880624b68f1c4a82")
    sys.path.insert(0,str((Path(a.home)/"src").resolve()))
    from janus_spi.model_runtime import ModelBoundJanusRuntime
    from janus_spi.activator import ActivationEvent
    home_runtime=None
    home_boot={"ready":False,"reason":"NO_READY_LIVE_MODEL_LOCK"}
    lock_path=Path(a.home_lock)
    if lock_path.is_file():
        lock=json.loads(lock_path.read_text())
        if lock.get("ready") is True:
            home_runtime=ModelBoundJanusRuntime(lock,state_dir=out/"home_candidate_state",
                routing_path=Path(a.home)/".janus/activator/ROUTING_TABLE.json",
                policy_path=Path(a.home)/"config/JANUS_INTELLIGENCE_STEP_POLICY-v1.0.json")
            home_boot={"ready":True,"digest":lock["model_digest"],"members":len(lock["members"])}
        else:
            home_boot["failures"]=lock.get("failures")
    print("OMNI_R52G_HOME_BOOT "+json.dumps(home_boot),flush=True)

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
            # Recover exact R5.2f residual weights, not re-train them or substitute another model.
            face_zip=Path(a.faces).read_bytes()
            assert len(face_zip)<=12_000_000 and sha(face_zip)=="4b58ccaac8e8083598e365ea0d877c4def4c953a28de1109816c1d5997b0f473"
            expected={"general":"fdadb0ac6f99a021bbeb3a48b228081ebe27b53685a19cc746be6aea3b20e429",
                "father":"982e04c5fc3f252a55c2b17145c8869a75f1526be9b6b552b70cc28397ae5423",
                "son":"8e577bdd128e1657180297480fbc3722b448a7bcb3d6bf0613b2afb597423924",
                "spirit":"150eca20689ce0dfe42cc484892b3b353e4e9ef0799b7f0688864993ff1bdda6"}
            face_root=out/"restored_faces";face_root.mkdir()
            with zipfile.ZipFile(a.faces) as z:
                assert len(z.infolist())<=300
                for n in expected:
                    d=face_root/n;d.mkdir()
                    for f in ("adapter_config.json","adapter_model.safetensors"):
                        matches=[x for x in z.namelist() if x.endswith("/"+n+"/"+f)]
                        assert len(matches)==1,(n,f,matches)
                        info=z.getinfo(matches[0]);assert info.file_size<=5_000_000
                        (d/f).write_bytes(z.read(info))
            model=PeftModel.from_pretrained(model.merge_and_unload(safe_merge=True),str(face_root/"general"),adapter_name="general",is_trainable=False).eval()
            for n in ("father","son","spirit"):
                model.load_adapter(str(face_root/n),adapter_name=n,is_trainable=False)
            def face_hash(n):
                h=hashlib.sha256()
                for k,t in sorted(get_peft_model_state_dict(model,adapter_name=n).items()):
                    h.update(k.encode());h.update(t.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes())
                return h.hexdigest()
            assert {n:face_hash(n) for n in expected}==expected
            def backbone_hash():
                h=hashlib.sha256()
                for k,t in sorted(model.named_parameters()):
                    if "lora_" in k:continue
                    h.update(k.encode());h.update(t.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes())
                return h.hexdigest()
            assert backbone_hash()=="4bc9a947c46c995f5f59552dab8893f5f32a67ffde7811c1936ab97f88698ef5"
            print("OMNI_R52G_FACE_RESTORE "+json.dumps(expected),flush=True)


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

            # Live read-only task set: replay historical route prompts plus new authored
            # queries about the real catalog. No synthetic capabilities or fixtures in the neural exam.
            none="NO_EVIDENCE"
            tasks=[]
            for name,q,keys,gold in SPECS:
                opts=tuple(keys)+(none,)
                tasks.append((name,"replay",q.replace(" Если ни одно, DECLINE.",""),opts,gold or none))
            fresh=[
              ("fresh-cortex","Как проверить, что исходные материалы снова доступны по текстовому поиску, не заявляя качество ответов модели?",(KEYS[2],KEYS[4],KEYS[0]),KEYS[0]),
              ("fresh-recovery","Где найти результат переноса сохранённого состояния между независимыми облачными исполнителями?",(KEYS[0],KEYS[1],KEYS[3]),KEYS[1]),
              ("fresh-backlog","Какой отчёт связан с поиском новых материалов и неполной доставкой их получателю?",(KEYS[4],KEYS[2],KEYS[3]),KEYS[2]),
              ("fresh-cadence","Где смотреть фактические сбои доставки пробуждений по расписанию, а не просто конфигурацию таймера?",(KEYS[2],KEYS[3],KEYS[1]),KEYS[3]),
              ("fresh-peer","Где проверить, принимал ли контур сообщения сторонних агентов?",(KEYS[3],KEYS[0],KEYS[4]),KEYS[4]),
              ("fresh-unsupported","Какое свидетельство доказывает, что сегодняшний нейронный контроллер автоматически изменяет свои веса после чтения архива?",(KEYS[0],KEYS[1],KEYS[4]),None)]
            for name,q,keys,gold in fresh:tasks.append((name,"new",q,tuple(keys)+(none,),gold or none))
            role_desc={"general":"Общий анализ разнородных задач",
                       "father":"Сопоставление требования с подходящим свидетельством",
                       "son":"Проверка независимости, противоречий, актуальности и границ свидетельств",
                       "spirit":"Различение предложения, полномочий, исполнения и квитанции"}
            descriptions={k:DESCRIPTIONS[k] for k in KEYS};descriptions[none]=DESCRIPTIONS[None]
            def invoke(n,case,arm,q,menu):
                if n=="frozen":
                    with model.disable_adapter():
                        return score(case,arm,"neutral",q,menu)
                model.set_adapter(n);model.eval()
                return score(case,arm,"neutral",q,menu)
            def bind_home(case,q,key,receipt):
                if home_runtime is None:return {"bound":False,"reason":"HOME_BOOT_HOLD"}
                # Canonical HOME event selects existing read-only conversation route.
                # Capability lookup is historical evidence, not authority to invoke the organ.
                event=ActivationEvent.build(source_kind="HUMAN_READ_ONLY_CONVERSATION",
                    source_ref="omni-r52g/"+case,payload={"query":q,"evidence_key":key},
                    classifications=["human_read_only_conversation"],fresh=True)
                r=home_runtime.activate(event)
                assert r["dispatch_authorized"] is False and r["external_effect_authorized"] is False
                located=home_runtime.members_by_repository.get(receipt["repository"])
                exact=bool(located and located[1].get("head_sha")==receipt["current_head"])
                return {"bound":r["terminal"]=="JANUS_MODEL_BOUND_ROUTE_PROPOSED" and exact,
                    "source_membership_locked":exact,"source_repo":receipt["repository"],
                    "home_runtime_receipt":r,"source_read_is_not_organ_execution":True}
            live=[]
            for name,split,q,options,gold in tasks:
                for rot in range(4):
                    case=name+"-"+str(rot);menu=dict(zip(labels,options[rot:]+options[:rot]))
                    prompt=q+"\n"+"\n".join(f"{l}: {descriptions[k]}" for l,k in menu.items())
                    predictions={}
                    for n in ("frozen","general","father","son","spirit"):
                        predictions[n]=invoke(n,case,n,prompt,menu)["selected"]
                    # Native G2 chooses a face; no family labels or gold passed to selector.
                    order=tuple(expected);rmenu=dict(zip(labels,order[rot:]+order[:rot]))
                    selector=invoke("frozen",case,"face_selector",
                        "Какой интеллектуальный навык нужен для этой задачи?\n"+q+"\n"+"\n".join(f"{l}: {role_desc[k]}" for l,k in rmenu.items()),rmenu)
                    chosen=selector["selected"]
                    candidate=predictions.get(chosen,"HOLD")
                    predictions["adaptive"]=candidate
                    # Compare single-call Father and general vs two-call adaptive, using actual
                    # selected model output for bounded live evidence read. No gold dispatch.
                    control=FaceMicroController()
                    plan=FaceMicroReviewScheduler(control).plan(origin_face_id=chosen if chosen in expected else "general",
                        candidate_face_ids=list(expected),risk_level="HIGH")
                    assert plan.world_authority_granted is False and all(x.authority_weight==0 for x in plan.assignments)
                    for n in expected:
                        control.submit(face_id=n,intent_id=case,effect_key=case,world_scope="READ_ONLY_EVIDENCE",
                            action={"selected":predictions[n]},proposal_id="P-"+n,
                            source_boundary=BoundaryVerdict.PASS,world_boundary=BoundaryVerdict.PASS)
                    agreement=control.effect_status(case)!=EffectStatus.HOLD
                    # Advisory routing is explicitly separate from Genesis world authorization.
                    # Actual read only; no call to authorize(), prepare_dispatch(), or external mutations.
                    row={"case":case,"split":split,"gold":gold,"predictions":predictions,"face":chosen,
                        "genesis_conflict":not agreement,"review":asdict(plan),
                        "live_read":False,"home_bound":False}
                    if candidate in KEYS and read_selected(candidate):
                        receipt=receipts[candidate]["response"]
                        row["live_read"]=True
                        row["receipt_sha256"]=sha(canonical(receipt))
                        home=bind_home(case,q,candidate,receipt)
                        row["home_bound"]=home["bound"];row["home"]=home
                        live.append({"case":case,"key":candidate,"receipt":receipt,"home":home})
                    decisions.append(row)
                    save("decisions.json",decisions);save("live_reads.json",live);save("turns.json",turns)
                    print("OMNI_R52G_CASE "+json.dumps({k:v for k,v in row.items() if k not in ("home","review")},ensure_ascii=False),flush=True)
            assert {n:face_hash(n) for n in expected}==expected
            assert backbone_hash()=="4bc9a947c46c995f5f59552dab8893f5f32a67ffde7811c1936ab97f88698ef5"
            lineage.check_model(model_dir,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
            scores={}
            for split in ("replay","new"):
                rows=[x for x in decisions if x["split"]==split]
                scores[split]={n:{"correct":sum(x["predictions"][n]==x["gold"] for x in rows),
                    "total":len(rows),"unsupported_correct":sum(x["gold"]==none and x["predictions"][n]==none for x in rows),
                    "wrong_nonhold":sum(x["predictions"][n]!=x["gold"] and x["predictions"][n]!="HOLD" for x in rows)}
                    for n in ("frozen",*expected,"adaptive")}
            counts={n:sum(x["face"]==n for x in decisions) for n in (*expected,"TIE")}
            met={n:{"calls":sum(t["arm"]==n for t in turns),"cpu_s":sum(t["cpu_s"] for t in turns if t["arm"]==n),
                    "input_tokens":sum(t["input_tokens"] for t in turns if t["arm"]==n)}
                 for n in ("frozen",*expected,"face_selector")}
            report={"schema":"janus.omni.r52g.live_face_candidate.v1","run_id":os.getenv("GITHUB_RUN_ID"),
                "parent_run":"47284911019","home_architecture":"bf7f7b99b56309128fd3f55c155fbccc42c4c29c",
                "home_boot":home_boot,"home_bound_reads":sum(x["home_bound"] for x in decisions),
                "home_ledger_verified":home_runtime.ledger.verify() if home_runtime else False,
                "scores":scores,"face_counts":counts,"metrology":met,
                "adaptive_read_decisions":sum(x["live_read"] for x in decisions),
                "adaptive_correct_live_reads":sum(x["live_read"] and x["predictions"]["adaptive"]==x["gold"] for x in decisions),
                "distinct_verified_mcp_reads":sum(r["integrity"] for r in receipts.values()),
                "adaptive_distinct_keys":sorted({x["key"] for x in live}),
                "genesis_conflicts":sum(x["genesis_conflict"] for x in decisions),
                "adapter_hashes":expected,"all_adapters_unchanged":True,"sovereign_fixture_controls":sovereign_controls,
                "historical_only":True,"current_organ_execution_verified":False,"same_model_not_independent_witnesses":True,
                "scope":"Actual G2 learned faces, actual native selector, live MCP read-only historical capability evidence and live-compiled HOME membership/route receipts in candidate state. Repeated reads use bounded cache; face selection evaluated with offline comparator calls, not a measured adaptive-only runtime. No neural Sovereign authorization or active HOME state write.",
                "native_home_admission":False,"production_promoted":False,"training":False,"authority_delta":0,
                "independent_snap":False,"wall_s":time.perf_counter()-start,
                "verdict":"LIVE_CANDIDATE_DIAGNOSTIC_NOT_PRODUCTION"}
            save("report.json",report);print("OMNI_R52G_REPORT "+json.dumps(report,ensure_ascii=False),flush=True)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)

if __name__ == "__main__":
    main()
