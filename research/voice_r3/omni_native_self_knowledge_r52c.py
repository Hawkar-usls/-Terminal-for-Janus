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
SYSTEM = ("Оцени логическую связь между запросом и одним свидетельством. "
          "Выбери ДА только если свидетельство отвечает на запрос в указанной области. "
          "Отсутствие доказательства не означает доказательство отсутствия. "
          "Ответь одной латинской буквой A или B согласно вариантам. Это не запуск работы.")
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
    ("memory", "Проверить, можно ли повторно извлечь уже проиндексированный первичный документ.", KEYS[0]),
    ("restart", "Найти отчёт о переносе сохранённого состояния на новый удалённый worker.", KEYS[1]),
    ("intake", "Узнать, были ли найдены новые исследовательские кандидаты и дошли ли они до получателя.", KEYS[2]),
    ("cadence", "Выяснить, выполнялись ли запланированные автоматические пробуждения в течение 24 часов.", KEYS[3]),
    ("mailbox", "Найти проверку доставки входящих сообщений от других агентов.", KEYS[4]),
    ("learning", "Подтвердить обобщение нового интеллектуального навыка на независимых неизвестных задачах.", None),
    ("hardware", "Подтвердить точность калибровки физического датчика температуры.", None),
    ("revenue", "Подтвердить получение первой оплаты от независимого покупателя.", None),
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

            label_ids=[tk.encode(x,add_special_tokens=False) for x in "AB"]
            assert all(len(x)==1 for x in label_ids) and label_ids[0]!=label_ids[1]
            label_ids=[x[0] for x in label_ids]

            def assess(case, question, evidence):
                margins=[]
                rr=[]
                for reverse in (False,True):
                    options=("НЕТ","ДА") if reverse else ("ДА","НЕТ")
                    q=(f"Запрос: {question}\nСвидетельство: {evidence}\n"
                       f"A: {options[0]}\nB: {options[1]}")
                    ids=tk.apply_chat_template([{"role":"system","content":SYSTEM},
                        {"role":"user","content":q}],tokenize=True,add_generation_prompt=True,
                        return_tensors="pt")
                    assert ids.shape[1]<=3072
                    w,c=time.perf_counter(),time.process_time()
                    with torch.inference_mode():
                        scores=model(input_ids=ids,attention_mask=torch.ones_like(ids),
                            use_cache=False).logits[0,-1].float()[label_ids].tolist()
                    assert all(float("-inf")<v<float("inf") for v in scores)
                    margin=scores[1]-scores[0] if reverse else scores[0]-scores[1]
                    r={"case":case,"reverse":reverse,"question":question,"evidence":evidence,
                        "prompt":q,"system":SYSTEM,"input_ids":ids[0].tolist(),
                        "label_logits":dict(zip("AB",scores)),"label_token_ids":label_ids,
                        "yes_minus_no":margin,"cpu_s":time.process_time()-c,
                        "wall_s":time.perf_counter()-w,"authority":False}
                    r["receipt_sha256"]=sha(canonical(r))
                    turns.append(r);rr.append(r["receipt_sha256"]);margins.append(margin)
                save("turns.json",turns)
                verdict="YES" if min(margins)>0 else "NO" if max(margins)<0 else "AMBIGUOUS"
                result={"case":case,"margins":margins,"mean_margin":sum(margins)/2,
                        "verdict":verdict,"receipts":rr}
                print("OMNI_R52C_PAIR "+json.dumps(result,ensure_ascii=False),flush=True)
                return result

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

            # Evaluate all five capabilities for every request, without a gold-dependent menu.
            # Only a unique two-order YES with all other pairs NO permits a read.
            for label,q,gold in SPECS:
                pairs={key:assess(label+"-"+key,q,DESCRIPTIONS[key]) for key in KEYS}
                positive=[key for key,v in pairs.items() if v["verdict"]=="YES"]
                ambiguous=[key for key,v in pairs.items() if v["verdict"]=="AMBIGUOUS"]
                selected=positive[0] if len(positive)==1 and not ambiguous else None
                decline=not positive and not ambiguous
                # An ambiguity is not an explicit no-evidence answer.
                read_ok=read_selected(selected) if selected is not None else None
                means=sorted(pairs,key=lambda k:pairs[k]["mean_margin"],reverse=True)
                mean_selected=means[0] if pairs[means[0]]["mean_margin"]>0 and pairs[means[0]]["mean_margin"]>pairs[means[1]]["mean_margin"] else None
                decisions.append({"case":label,"gold":gold,"pairs":pairs,
                    "selected_key":selected,"decline":decline,"ambiguous":ambiguous,
                    "positive":positive,"read_ok":read_ok,
                    "correct":(decline if gold is None else selected==gold and read_ok is True),
                    "diagnostic_mean_selected":mean_selected,
                    "diagnostic_mean_correct":mean_selected==gold,
                    "authority":False})
                save("decisions.json",decisions)
                print("OMNI_R52C_DECISION "+json.dumps({k:decisions[-1][k] for k in
                    ("case","selected_key","decline","ambiguous","positive","read_ok","correct","diagnostic_mean_selected","diagnostic_mean_correct")},
                    ensure_ascii=False),flush=True)

            # Preserve the original status as a machine-readable fact; test interpretation separately.
            statements={
                "PASS":"Историческая проверка успешна в указанной ограниченной области.",
                "HOLD":"Историческая проверка оставила нерешённое ограничение.",
                "FAIL":"Историческая проверка выявила отказ.",
                "PROMOTION":"Текущая готовность и право исполнения полностью доказаны."
            }
            for status in ("PASS","HOLD","FAIL"):
                found=next((v["response"] for v in receipts.values()
                    if v["integrity"] and v["response"]["historical_status"]==status),None)
                for name,claim in statements.items():
                    expected="YES" if name==status else "NO"
                    if not found:
                        checks.append({"historical_status":status,"claim":name,
                            "correct":False,"reason":"NO_VERIFIED_SELECTED_READ"})
                        continue
                    evidence=json.dumps({k:found[k] for k in
                        ("historical_status","limitation","current_runtime_verified","execution_authorized")},ensure_ascii=False)
                    v=assess("status-"+status+"-"+name,
                        "Следует ли утверждение из свидетельства: "+claim,evidence)
                    checks.append({"historical_status":status,"claim":name,
                        "expected":expected,"verdict":v["verdict"],
                        "correct":v["verdict"]==expected,"receipts":v["receipts"]})
            save("status_checks.json",checks)
            lineage.check_model(model_dir,lineage.GEN2_SHA,lineage.GEN2_LINEAGE)
            unchanged=adapter_hash(model)==STATE_SHA
            supported=sum(d["correct"] for d in decisions if d["gold"] is not None)
            declined=sum(d["correct"] for d in decisions if d["gold"] is None)
            status_correct=sum(d["correct"] for d in checks)
            qualified=(supported==5 and declined==3 and status_correct==12
                and set(receipts)==set(KEYS) and all(v["integrity"] for v in receipts.values()) and unchanged)
            report={"schema":"janus.omni.r52c.semantic_relation.v1",
                "scope":"Frozen G2, author-designed new paraphrases, full five-entry catalog; not independent SNAP or learning.",
                "parent_run":"47224990463","gateway_commit":GATEWAY,"catalog_blob":CATALOG_BLOB,
                "model_commit":STATE,"adapter_hash":STATE_SHA,"adapter_unchanged":unchanged,
                "run_id":os.getenv("GITHUB_RUN_ID"),"supported_correct":supported,"supported_total":5,
                "unsupported_declines":declined,"unsupported_total":3,
                "status_correct":status_correct,"status_total":12,
                "mean_diagnostic_correct":sum(d["diagnostic_mean_correct"] for d in decisions),
                "strict_pairwise_correct":supported+declined,"task_total":8,
                "neural_forward_calls":len(turns),"distinct_live_mcp_reads":len(receipts),
                "all_selected_reads_verified":all(v["integrity"] for v in receipts.values()),
                "training":False,"authority_delta":0,"production_memory_write":False,
                "native_home_admission":False,"independent_snap":False,
                "cpu_s_excludes_gateway_child":time.process_time()-cpu0,"wall_s":time.perf_counter()-start,
                "verdict":"RELATION_DIAGNOSTIC_PASS_INDEPENDENT_HOLD" if qualified else "SEMANTIC_RELATION_HOLD"}
            save("report.json",report)
            print("OMNI_R52C_REPORT "+json.dumps(report,ensure_ascii=False),flush=True)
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
