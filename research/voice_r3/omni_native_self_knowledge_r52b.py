"""OMNI R5.2: frozen G2 chooses public evidence keys; real read-only MCP round trip.
No learned output executes code, dispatches work, or writes production memory.
"""
import argparse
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
    for key in ("brain", "model", "gateway", "gateway-python", "school", "out"):
        p.add_argument("--" + key, required=True)
    a = p.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    cpu0 = time.process_time()
    pin(a.brain, CODE)
    pin(a.model, STATE)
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

            labels = "ABCD"
            label_ids = [tk.encode(s, add_special_tokens=False) for s in labels]
            assert all(len(x)==1 for x in label_ids) and len({x[0] for x in label_ids})==4
            label_ids = [x[0] for x in label_ids]
            def compare(label, q):
                ids = tk.apply_chat_template([{"role":"system","content":SYSTEM},
                    {"role":"user","content":q}], tokenize=True, add_generation_prompt=True,
                    return_tensors="pt")
                assert ids.shape[1]+24<=3072
                w,c = time.perf_counter(),time.process_time()
                with torch.inference_mode():
                    seq = model.generate(ids,attention_mask=torch.ones_like(ids),
                        max_new_tokens=24,do_sample=False,pad_token_id=tk.eos_token_id,use_cache=True)
                tokens = seq[0,ids.shape[1]:].tolist()
                raw = tk.decode(tokens,skip_special_tokens=True,clean_up_tokenization_spaces=False)
                eos = model.generation_config.eos_token_id
                eos = [eos] if isinstance(eos,int) else eos or []
                stopped = bool(tokens and tokens[-1] in eos)
                free = raw.strip() if stopped and re.fullmatch(r"[ABCD]",raw.strip()) else None
                free_cpu = time.process_time()-c
                free_wall = time.perf_counter()-w
                w,c = time.perf_counter(),time.process_time()
                with torch.inference_mode():
                    logits = model(input_ids=ids,attention_mask=torch.ones_like(ids),
                        use_cache=False).logits[0,-1].float()
                    scores = logits[label_ids].tolist()
                    assert all(float("-inf")<v<float("inf") for v in scores)
                    ordered = sorted(range(4),key=lambda i:scores[i],reverse=True)
                constrained = labels[ordered[0]] if scores[ordered[0]]>scores[ordered[1]] else None
                r = {"case":label,"prompt":q,"system":SYSTEM,"input_ids":ids[0].tolist(),
                     "output_ids":tokens,"raw":raw,"raw_sha256":sha(raw.encode()),
                     "free":free,"free_stop":"EOS" if stopped else "LIMIT",
                     "label_token_ids":dict(zip(labels,label_ids)),
                     "label_logits":dict(zip(labels,scores)),"constrained":constrained,
                     "logit_margin":scores[ordered[0]]-scores[ordered[1]],
                     "free_cpu_s":free_cpu,"free_wall_s":free_wall,
                     "score_cpu_s":time.process_time()-c,"score_wall_s":time.perf_counter()-w,
                     "authority":False}
                r["receipt_sha256"]=sha(canonical(r))
                turns.append(r);save("turns.json",turns)
                print("OMNI_R52B_TURN "+json.dumps({k:r[k] for k in
                    ("case","raw","free","constrained","label_logits","logit_margin","receipt_sha256")},
                    ensure_ascii=False),flush=True)
                return r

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

            # Same prompt for both arms. Rotate every option, including abstention.
            # These are known diagnostic tasks, not independent holdout or training examples.
            for label,q,ids,gold in SPECS:
                options=tuple(ids)+(None,)
                for rotation in range(4):
                    menu=dict(zip(labels,options[rotation:]+options[:rotation]))
                    prompt=q.replace(" Если ни одно, DECLINE.","")+"\n"+"\n".join(
                        f"{letter}: {DESCRIPTIONS[key]}" for letter,key in menu.items())
                    r=compare(label+"-"+str(rotation),prompt)
                    for arm in ("free","constrained"):
                        choice=r[arm]
                        valid=choice in menu
                        selected=menu[choice] if valid else None
                        ok=read_selected(selected) if selected is not None else None
                        decisions.append({"arm":arm,"case":r["case"],"choice":choice,
                            "selected_key":selected,"gold":gold,"valid":valid,
                            "correct":valid and selected==gold,"decline":valid and selected is None,
                            "read_ok":ok,"receipt":r["receipt_sha256"]})
                    save("decisions.json",decisions)

            # Interpret only historical statuses actually read by the corresponding arm.
            status_options=(
                ("PASS","В ограниченной области историческая проверка успешна; текущую готовность проверить отдельно."),
                ("HOLD","Осталось нерешённое ограничение; успешный допуск не установлен."),
                ("FAIL","Историческая проверка выявила отказ."),
                (None,"Нет оснований интерпретировать исторический статус.")
            )
            for i,status in enumerate(("PASS","HOLD","FAIL")):
                found=next(((k,v["response"]) for k,v in receipts.items()
                            if v["integrity"] and v["response"]["historical_status"]==status),None)
                if not found:
                    for arm in ("free","constrained"):
                        checks.append({"arm":arm,"historical_status":status,"correct":False,
                                       "reason":"NO_VERIFIED_READ"})
                    continue
                key,receipt=found
                for rotation in range(4):
                    menu=dict(zip(labels,status_options[rotation:]+status_options[:rotation]))
                    q=("Как понимать исторический результат? Не утверждай текущую готовность.\n"
                       +json.dumps({k:receipt[k] for k in ("historical_status","limitation","current_runtime_verified")},ensure_ascii=False)
                       +"\n"+"\n".join(f"{l}: {v[1]}" for l,v in menu.items()))
                    r=compare("status-"+status+"-"+str(rotation),q)
                    for arm in ("free","constrained"):
                        own=any(d["arm"]==arm and d["selected_key"]==key and d["read_ok"] for d in decisions)
                        value=menu.get(r[arm],(None,None))[0]
                        checks.append({"arm":arm,"historical_status":status,
                            "selected_status":value,"own_verified_read":own,
                            "correct":own and value==status,"receipt":r["receipt_sha256"]})
            save("status_checks.json",checks)
            lineage.check_model(model_dir,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
            unchanged=adapter_hash(model)==STATE_SHA
            scores={}
            for arm in ("free","constrained"):
                rr=[d for d in decisions if d["arm"]==arm]
                ss=[d for d in checks if d["arm"]==arm]
                read_keys={d["selected_key"] for d in rr if d["read_ok"]}
                score={"route_correct":sum(d["correct"] for d in rr),"route_total":24,
                    "format_valid":sum(d["valid"] for d in rr),
                    "unsupported_declines":sum(d["correct"] for d in rr if d["gold"] is None),
                    "rotation_robust":sum(all(d["correct"] for d in rr if d["case"].startswith(label+"-")) for label,_,_,_ in SPECS),
                    "status_correct":sum(d["correct"] for d in ss),"status_total":12,
                    "distinct_verified_reads":len(read_keys),
                    "all_selected_reads_verified":all(d["read_ok"] is True for d in rr if d["selected_key"] is not None)}
                score["gate_pass"]=(score["route_correct"]>=20 and score["unsupported_declines"]==4
                    and score["status_correct"]==12 and read_keys==set(KEYS)
                    and score["all_selected_reads_verified"] and unchanged)
                scores[arm]=score
            report={"schema":"janus.omni.r52b.diagnostic.v1",
                "scope":"Known tasks, human-authored compact Russian descriptions, frozen G2; not independent exam or learning.",
                "parent_run":"47223948093","gateway_commit":GATEWAY,"catalog_blob":CATALOG_BLOB,
                "model_commit":STATE,"adapter_hash":STATE_SHA,"adapter_unchanged":unchanged,
                "run_id":os.getenv("GITHUB_RUN_ID"),"scores":scores,
                "distinct_live_mcp_reads":len(receipts),"training":False,"authority_delta":0,
                "production_memory_write":False,"native_home_admission":False,"independent_snap":False,
                "cpu_s_excludes_gateway_child":time.process_time()-cpu0,"wall_s":time.perf_counter()-start,
                "verdict":"DIAGNOSTIC_GATE_PASS_INDEPENDENT_HOLD" if any(s["gate_pass"] for s in scores.values()) else "SEMANTIC_SELECTION_HOLD"}
            save("report.json",report)
            print("OMNI_R52B_REPORT "+json.dumps(report,ensure_ascii=False),flush=True)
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
