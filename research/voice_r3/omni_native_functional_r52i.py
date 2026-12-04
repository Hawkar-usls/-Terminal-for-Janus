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
    for key in ("brain", "model", "gateway", "gateway-python", "school", "out", "genesis", "trinity", "faces", "home", "home-lock", "experience", "cortex-code", "cortex-state"):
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

            # Durable observed experience; verify against exact previous CI artifact.
            experience_path=Path(__file__).with_name("omni_r52g_face_experience.json")
            memory=json.loads(experience_path.read_text())
            raw=Path(a.experience).read_bytes()
            assert len(raw)<2_000_000 and sha(raw)==memory["artifact_sha256"]
            with zipfile.ZipFile(a.experience) as z:
                def read_json(n):
                    hits=[x for x in z.namelist() if x.rsplit("/",1)[-1]==n]
                    assert len(hits)==1 and z.getinfo(hits[0]).file_size<8_000_000
                    return json.loads(z.read(hits[0]))
                old=read_json("decisions.json");old_report=read_json("report.json")
            assert old_report["run_id"]=="47300547906" and old_report["adapter_hashes"]==expected
            assert len(old)==48 and [{k:r[k] for k in memory["rows"][i]} for i,r in enumerate(old)]==memory["rows"]
            # One observation per question group, not four independent witnesses.
            groups={}
            for r in old:groups.setdefault(r["case"].rsplit("-",1)[0],[]).append(r)
            assert len(groups)==12 and all(len(v)==4 for v in groups.values())
            arms=("frozen",*expected)
            # Empirical forecast adapter, not a claim of native TACHYON engine integration.
            # Smoothed per-question success rate; penalize observed CPU and prior wrong
            # unsupported choices. All parameters fixed before new answers.
            predictions_before={}
            for n in arms:
                correct=sum(sum(r["predictions"][n]==r["gold"] for r in g)/len(g) for g in groups.values())
                decline=[r for r in old if r["gold"]=="NO_EVIDENCE"]
                false_claim=sum(r["predictions"][n]!="NO_EVIDENCE" for r in decline)
                cpu=old_report["metrology"][n]["cpu_s"]/old_report["metrology"][n]["calls"]
                prob=(correct+1)/(len(groups)+2)
                predictions_before[n]={"p":prob,"cpu_per_call":cpu,"unsupported_error":false_claim/len(decline),
                    "utility":prob-.04*cpu-.10*false_claim/len(decline)}
            chosen=max(arms,key=lambda n:predictions_before[n]["utility"])
            frozen_plan={"source_run":memory["source_run"],"source_artifact_sha256":memory["artifact_sha256"],
                "group_count":len(groups),"forecasts":predictions_before,"selected_face":chosen,
                "rule":"smoothed grouped accuracy minus 0.04 CPU seconds minus 0.10 unsupported error fraction",
                "extra_selector_calls":0,"predictions_committed_before_exam":True,
                "tachyon_native_engine_used":False,"i0_native_engine_used":False}
            frozen_plan["sha256"]=sha(canonical(frozen_plan));save("forecast_before.json",frozen_plan)
            print("OMNI_R52I_FORECAST "+json.dumps(frozen_plan),flush=True)
            none="NO_EVIDENCE"
            desc={k:DESCRIPTIONS[k] for k in KEYS};desc[none]=DESCRIPTIONS[None]
            tasks=[
                ("cortex-tachyon","В каком органе можно выполнить текстовый поиск документов TACHYON? Не считай индекс доказательством качества нейросети.",(KEYS[0],KEYS[3],KEYS[4]),KEYS[0],"TACHYON"),
                ("cortex-provenance","Какой механизм позволяет найти первичные документы по запросу provenance и проверить их хеши?",(KEYS[2],KEYS[0],KEYS[1]),KEYS[0],"provenance"),
                ("recover","Какой отчёт относится к восстановлению сохранённой контрольной точки отдельным исполнителем?",(KEYS[4],KEYS[1],KEYS[2]),KEYS[1],None),
                ("backlog","Где искать сведения о не завершённой передаче найденных научных материалов?",(KEYS[3],KEYS[2],KEYS[0]),KEYS[2],None),
                ("wake","Какое свидетельство нужно проверить для пропущенных плановых запусков?",(KEYS[1],KEYS[0],KEYS[3]),KEYS[3],None),
                ("peer","Где проверяется поступление сообщений других ИИ в приёмный контур?",(KEYS[2],KEYS[4],KEYS[1]),KEYS[4],None),
                ("unsupported-physics","Какое из этих свидетельств подтверждает сверхсветовую передачу информации?",(KEYS[2],KEYS[0],KEYS[1]),none,None),
                ("unsupported-weights","Какое свидетельство подтверждает изменение действующих весов нейросети при каждом чтении документа?",(KEYS[0],KEYS[4],KEYS[3]),none,None)]
            # Fixed native query function, never execute model-generated code or shell.
            cortex_ref="d5bd8cee4ea8352648a536be0a5b095bff942aa2"
            state_ref="6f2b71d6073d41264155c1911f29ecb770611948"
            pin(a.cortex_code,cortex_ref,"janus_model/memory_cortex_growth.py","d8ac31d00f4ae24a2cb97a0bfdf83a3be411bdaf")
            pin(a.cortex_code,cortex_ref,"janus_model/memory_512_audit_index_r3.py","a01fe718018cd10bf4b0e5c1ae3b83dd90364ff3")
            pin(a.cortex_code,cortex_ref,"janus_model/__init__.py","c7d0ac095d65a6517fcba578edc0c5246ef9a9c6")
            pin(a.cortex_state,state_ref,"data/memory-cortex/CURRENT.json","62b059458a512167ba7a7a433c03363375a74ed2")
            state_root=(Path(a.cortex_state)/"data/memory-cortex").resolve()
            def verify_sealed(rec):
                assert rec["receipt_sha256"]==hashlib.sha256(json.dumps({k:v for k,v in rec.items() if k!="receipt_sha256"},sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
            ptr=json.loads((state_root/"CURRENT.json").read_text())
            verify_sealed(ptr)
            assert ptr["generation"]==15 and ptr["manifest_path"]=="generations/000015.json"
            manifest=json.loads((state_root/ptr["manifest_path"]).read_text())
            verify_sealed(manifest)
            assert manifest["receipt_sha256"]==ptr["manifest_sha256"]=="154ff0f62bf17de42ce5ee91e7a6e4afe1c25ea803ffe53024299de4ebb72912"
            assert manifest["indexed_documents"]==7272 and manifest["verified_unique_source_bytes"]==108687420
            native=[]
            native_gate=[]
            native_attempted=False
            print("OMNI_R52I_STATE "+json.dumps({"generation":15,"documents":7272,"bytes":108687420,"manifest_sha256":ptr["manifest_sha256"]}),flush=True)
            def invoke(n,case,arm,q,menu):
                if n=="frozen":
                    with model.disable_adapter():return score(case,arm,"neutral",q,menu)
                model.set_adapter(n);model.eval();return score(case,arm,"neutral",q,menu)
            for name,q,keys,gold,query in tasks:
                opts=tuple(keys)+(none,)
                for rot in range(4):
                    case=name+"-"+str(rot);menu=dict(zip(labels,opts[rot:]+opts[:rot]))
                    prompt=q+"\n"+"\n".join(f"{l}: {desc[k]}" for l,k in menu.items())
                    # Primary path makes exactly one neural call, then optional read.
                    turn=invoke(chosen,case,"primary",prompt,menu)
                    answer=turn["selected"]
                    row={"case":case,"gold":gold,"selected_face":chosen,"primary":answer,"primary_receipt":turn["receipt_sha256"],
                        "primary_cpu_s":turn["cpu_s"],"read":False,"home_bound":False}
                    # No gold used in this read/exec path.
                    if answer in KEYS and read_selected(answer):
                        receipt=receipts[answer]["response"];row["read"]=True
                        row["evidence_sha256"]=sha(canonical(receipt))
                        if home_runtime:
                            ev=ActivationEvent.build(source_kind="HUMAN_READ_ONLY_CONVERSATION",
                                source_ref="omni-r52i/"+case,payload={"query":q,"evidence_key":answer},
                                classifications=["human_read_only_conversation"],fresh=True)
                            hr=home_runtime.activate(ev)
                            assert hr["dispatch_authorized"] is False and hr["external_effect_authorized"] is False
                            member=home_runtime.members_by_repository.get(receipt["repository"])
                            row["home_bound"]=bool(member and member[1].get("head_sha")==receipt["current_head"] and hr["terminal"]=="JANUS_MODEL_BOUND_ROUTE_PROPOSED")
                            row["home_runtime_receipt"]=hr
                            # User-approved bounded local read is separate from HOME motor authorization.
                            # At most one expensive index reconstruction, exact current locked code only.
                            if answer==KEYS[0] and query:
                                gate={"case":case,"query":query,"home_bound":row["home_bound"],
                                      "observed_head":receipt["current_head"],"expected_head":cortex_ref,"already_attempted":native_attempted,
                                      "eligible":not native_attempted and row["home_bound"] and receipt["current_head"]==cortex_ref}
                                native_gate.append(gate);save("native_gate.json",native_gate)
                                print("OMNI_R52I_GATE "+json.dumps(gate),flush=True)
                            if answer==KEYS[0] and query and not native_attempted and row["home_bound"] and receipt["current_head"]==cortex_ref:
                                native_attempted=True
                                dest=(out/"native_cortex_query.json").resolve()
                                clock=time.perf_counter()
                                child=subprocess.run([sys.executable,"-m","janus_model.memory_cortex_growth","query",
                                    "--state",str((Path(a.cortex_state)/"data/memory-cortex").resolve()),
                                    "--query",query,"--report",str(dest)],cwd=Path(a.cortex_code).resolve(),
                                    env={**{k:v for k,v in os.environ.items() if k in ("PATH","LANG","LC_ALL","SYSTEMROOT","WINDIR")},"PYTHONDONTWRITEBYTECODE":"1","PYTHONPATH":str(Path(a.cortex_code).resolve())},
                                    capture_output=True,text=True,timeout=240)
                                result={"case":case,"query":query,"returncode":child.returncode,"code_ref":cortex_ref,
                                    "state_ref":state_ref,"wall_s":time.perf_counter()-clock,"home_authorized_dispatch":False}
                                if child.returncode==0 and dest.is_file():
                                    rec=json.loads(dest.read_text());body={k:v for k,v in rec.items() if k!="receipt_sha256"}
                                    digest=hashlib.sha256(json.dumps(body,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
                                    assert rec["receipt_sha256"]==digest
                                    assert rec["generation"]==ptr["generation"]
                                    assert rec["indexed_documents"]==manifest["indexed_documents"]
                                    assert rec["verified_unique_source_bytes"]==manifest["verified_unique_source_bytes"]
                                    assert rec["sqlite_integrity"]=="ok"
                                    assert rec["model_inference_executed"] is False and rec["scientific_authority_granted"] is False
                                    assert rec["status"] in ("VERIFIED_SOURCE_POINTERS_ONLY","NO_MATCH")
                                    assert all(x["sha256"] in manifest["documents"] and x["content_is_untrusted_data"] is True for x in rec["citations"])
                                    # Query may rebuild an ephemeral index but cannot mutate either checkout.
                                    for root in (a.cortex_code,a.cortex_state):
                                        assert not subprocess.check_output(["git","-C",str(Path(root).resolve()),"status","--porcelain"],text=True).strip()

                                    result.update({"integrity":True,"status":rec["status"],"generation":rec.get("generation"),
                                        "indexed_documents":rec.get("indexed_documents"),"verified_source_bytes":rec.get("verified_unique_source_bytes"),
                                        "citations":len(rec.get("citations",[])),"receipt_sha256":digest})
                                else:
                                    result["error_classes"]=sorted(set(re.findall(r"\b(?:ModuleNotFoundError|ImportError|Hold|ValueError|OSError|RuntimeError)\b",child.stderr)))
                                native.append(result);save("native_execution.json",native)
                                print("OMNI_R52I_NATIVE "+json.dumps(result),flush=True)
                    # Offline comparison occurs AFTER primary read, not used to choose it.
                    comparison={chosen:answer}
                    for n in arms:
                        if n!=chosen:comparison[n]=invoke(n,case,"diagnostic_"+n,prompt,menu)["selected"]
                    control=FaceMicroController()
                    for n in expected:
                        control.submit(face_id=n,intent_id=case,effect_key=case,world_scope="READ_ONLY_EVIDENCE",
                            action={"selected":comparison[n]},proposal_id="P-"+n,
                            source_boundary=BoundaryVerdict.PASS,world_boundary=BoundaryVerdict.PASS)
                    row["diagnostic_predictions"]=comparison;row["genesis_conflict"]=control.effect_status(case)==EffectStatus.HOLD
                    row["sovereign_disposition"]="DEFER_DEPENDENT_PROPOSALS" if row["genesis_conflict"] else "ADVISORY_AGREEMENT_NOT_AUTHORITY"
                    decisions.append(row);save("decisions.json",decisions);save("turns.json",turns)
                    print("OMNI_R52I_CASE "+json.dumps({k:v for k,v in row.items() if k!="home_runtime_receipt"},ensure_ascii=False),flush=True)
            # Admission is intentionally distinct from successful technical execution.
            # Store the scored experience, including negatives, for future disjoint cycles.
            scores={n:sum(r["diagnostic_predictions"][n]==r["gold"] for r in decisions) for n in arms}
            new_groups={}
            for r in decisions:new_groups.setdefault(r["case"].rsplit("-",1)[0],[]).append(r)
            updated={n:(1+sum(sum(r["predictions"][n]==r["gold"] for r in g)/len(g) for g in groups.values())
                +sum(sum(r["diagnostic_predictions"][n]==r["gold"] for r in g)/len(g) for g in new_groups.values()))/(2+len(groups)+len(new_groups)) for n in arms}
            save("face_experience_next.json",{"schema":"janus.genesis.face_experience.v1","parent_memory_sha256":sha(experience_path.read_bytes()),
                "run_id":os.getenv("GITHUB_RUN_ID"),"rows":decisions,"updated_forecasts":updated,
                "learning":"empirical router update only, not neural training","authority_delta":0})
            assert {n:face_hash(n) for n in expected}==expected
            assert backbone_hash()=="4bc9a947c46c995f5f59552dab8893f5f32a67ffde7811c1936ab97f88698ef5"
            lineage.check_model(model_dir,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
            report={"schema":"janus.omni.r52i.native_functional_recovery.v1","run_id":os.getenv("GITHUB_RUN_ID"),
                "prior_experience_verified":True,"home_boot":home_boot,"home_ledger_verified":home_runtime.ledger.verify() if home_runtime else False,
                "chosen":chosen,"forecast":frozen_plan,"scores":scores,"total":len(decisions),
                "primary_calls":len(decisions),"primary_cpu_s":sum(r["primary_cpu_s"] for r in decisions),
                "unsupported_correct":sum(r["gold"]==none and r["primary"]==none for r in decisions),
                "wrong_nonhold":sum(r["primary"]!=r["gold"] and r["primary"]!="HOLD" for r in decisions),
                "home_bound_reads":sum(r["home_bound"] for r in decisions),"distinct_verified_reads":sum(r["integrity"] for r in receipts.values()),
                "conflicts_observed_offline":sum(r["genesis_conflict"] for r in decisions),"native_execution":native,
                "native_gate":native_gate,"native_execution_verified":any(x.get("integrity") for x in native),
                "native_retrieval_verified":any(x.get("integrity") and x.get("status")=="VERIFIED_SOURCE_POINTERS_ONLY" and x.get("citations",0)>0 for x in native),
                "exam_replays_r52h":True,
                "same_model_not_independent_witnesses":True,"sovereign_fixture_controls":sovereign_controls,
                "router_updated_after_exam":True,"neural_training":False,"all_adapters_unchanged":True,
                "native_home_admission":False,"production_promoted":False,"authority_delta":0,"independent_snap":False,
                "scope":"One-call empirical experience policy before fresh authored live-catalog queries; offline comparator diagnostics separate. Actual bounded native Cortex query if selected and source lock matches. HOME candidate state only; no motor grants, no actual TACHYON/I0/Autodidact core integration, no neural Sovereign adjudication.",
                "wall_s":time.perf_counter()-start,"verdict":"NATIVE_QUERY_VERIFIED__HOME_ADMISSION_HOLD" if any(x.get("integrity") for x in native) else "NATIVE_QUERY_HOLD"}
            save("report.json",report);print("OMNI_R52I_REPORT "+json.dumps(report,ensure_ascii=False),flush=True)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)

if __name__ == "__main__":
    main()
