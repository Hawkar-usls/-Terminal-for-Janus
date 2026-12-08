"""Compare quarantined residual with actual R1 frozen receipt. Fail closed."""
import json, subprocess, zipfile, io, hashlib
from pathlib import Path
from speech_recovery_candidate import digest
REPO="Hawkar-usls/-Terminal-for-Janus"
RUN=48184940639
COMMIT="5f86fab6ece96083692cfcd1c833f4d583275f13"
OUT=Path("results")
def gh(path):return subprocess.check_output(["gh","api",path],timeout=60)
def read_rows(b):
    rows=[json.loads(l) for l in b.decode().splitlines()]
    assert len(rows)==160 and len({r["id"] for r in rows})==160
    for i,r in enumerate(rows):
        assert r["sha256"]==digest({k:v for k,v in r.items() if k!="sha256"})
        assert r["previous"]==(rows[i-1]["sha256"] if i else None)
    return {r["id"]:r for r in rows}
report=json.loads((OUT/"report.json").read_text())
receipt={"status":"HOLD_BASELINE_UNAVAILABLE","home":False,"gs_delta":0,"independent_ego":False,"all90":False,"source_run":RUN}
try:
    run=json.loads(gh(f"/repos/{REPO}/actions/runs/{RUN}"))
    assert run["head_sha"]==COMMIT
    if run["status"]=="completed" and run["conclusion"]=="success":
        arts=json.loads(gh(f"/repos/{REPO}/actions/runs/{RUN}/artifacts"))["artifacts"]
        candidates=[x for x in arts if x["name"]=="voice-native-speech-recovery-r1" and not x["expired"]]
        assert len(candidates)==1
        raw=gh(f"/repos/{REPO}/actions/artifacts/{candidates[0]['id']}/zip")
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            assert sum(x.file_size for x in z.infolist())<50_000_000
            assert z.testzip() is None
            def read(name):
                hits=[n for n in z.namelist() if n.rsplit("/",1)[-1]==name];assert len(hits)==1
                return z.read(hits[0])
            old=read_rows(read("answers.jsonl"))
            m=json.loads(read("manifest.json"));br=json.loads(read("report.json"))
        new=read_rows((OUT/"answers.jsonl").read_bytes())
        assert set(old)==set(new)
        assert digest(m)==br["manifest_sha256"]==report["manifest_sha256"]==digest(json.loads((OUT/"manifest.json").read_text()))
        assert list(old.values())[-1]["sha256"]==br["journal_head"] and list(new.values())[-1]["sha256"]==report["journal_head"]
        regressions=[k for k,r in old.items() if r["exact_match"] is True and new[k]["exact_match"] is not True]
        gains=[k for k,r in old.items() if r["exact_match"] is False and new[k]["exact_match"] is True]
        metrics={}
        for g in sorted({r["group"] for r in new.values()}):
            a=[r for r in old.values() if r["group"]==g];b=[r for r in new.values() if r["group"]==g]
            assert len(a)==len(b)==20
            if any(x["exact_match"] is None for x in b):
                metrics[g]={"status":"MANUAL_REVIEW_PENDING","target":18};continue
            before=sum(x["exact_match"] is True for x in a);after=sum(x["exact_match"] is True for x in b)
            metrics[g]={"before":before,"after":after,"target":18,"gap":max(0,18-after)}
        objective_pass=all(v.get("gap",0)==0 for v in metrics.values())
        receipt.update(status="HOLD_MANUAL_AND_EGO" if objective_pass and not regressions else "SHADOW_FAIL",metrics=metrics,regressions=regressions,gains=gains,objective_pass=objective_pass,protected_objective_retention=not regressions,baseline_artifact_id=candidates[0]["id"],baseline_zip_sha256=hashlib.sha256(raw).hexdigest())
    else:receipt["source_status"]=run["status"];receipt["source_conclusion"]=run["conclusion"]
except Exception as e:
    receipt.update(status="HOLD_BASELINE_VERIFICATION_ERROR",error=type(e).__name__)
(OUT/"admission.json").write_text(json.dumps(receipt,ensure_ascii=False,indent=2))
print("VOICE_R1B_ADMISSION "+json.dumps(receipt,ensure_ascii=False),flush=True)
