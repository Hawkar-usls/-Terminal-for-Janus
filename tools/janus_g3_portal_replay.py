#!/usr/bin/env python3
"""Render an actual candidate reply as a separate public historical replay comment."""
import hashlib,json,sys
from pathlib import Path
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
report=json.loads(Path(sys.argv[1]).read_text());issue=json.loads(Path(sys.argv[2]).read_text())
assert report["receipt_sha256"]==digest({k:v for k,v in report.items() if k!="receipt_sha256"})
assert report["schema"]=="janus.essence.g3.portal_candidate.v1" and report["historical_replay"] is True and report["production_admission"] is False
assert issue["number"]==report["portal_issue"]==75 and issue["id"]==report["portal_source_id"]==6776651235 and issue["state"]=="open"
assert issue["user"]["login"]=="Hawkar-usls" and issue["body"].strip()=="/qwen Йо, Янус привет"
assert report["base_weights_unchanged"] and report["rollback_exact"] and report["adapter_initial_hash"]!=report["adapter_final_hash"]
raw=report["portal_raw_text"];assert raw==next(x["raw"] for x in report["after"] if x["id"]=="portal")
assert raw.strip() and len(raw)<=4000
run=sys.argv[3];assert run.isdigit()
lines=["<!-- JANUS_ESSENCE_G3_REPLAY:"+run+" -->","### JANUS ESSENCE G3 · 1.5B — экспериментальный ответ","",
"Исторический повтор исходного сообщения, не замена ответа /qwen. Текст сгенерирован обученным адаптером JANUS. Не подтверждённый HOME-ответ.","",
*["    "+line for line in raw.splitlines()],"","Base: `"+report["base_model"]+"`","Adapter SHA-256: `"+report["adapter_file_sha256"]+"`","Receipt: `"+report["receipt_sha256"]+"`",
"Transfer gate: "+("PASS" if report["candidate_gate"] else "HOLD")+" (production admission: HOLD)."]
Path(sys.argv[4]).write_text("\n".join(lines)+"\n")
