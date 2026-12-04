"""R5.2j historical pre-activation forecast diagnostic, original TACHYON R2.0.

No current prompt, gold, model activation, synthetic observations, or dispatch.
Recorded response streams only; not a fresh neural exam or semantic predictor.
"""
import argparse
import collections
import hashlib
import importlib.util
import json
import random
import subprocess
import time
from pathlib import Path

PIN = "4ec27dd529b2be16dec245da26d16c0c627f78ef"
BLOB = "07d70520718044199694670605484ca417d93649"
FACES = ("general", "father", "son", "spirit")
ARMS = ("frozen", *FACES)
LABELS = ("NO_EVIDENCE", "HOLD", "memory_cortex_search",
          "scheduled_reliability", "peer_reception", "beetle_discovery",
          "cloud_state_recovery")


def group(row):
    return row["case"].rsplit("-", 1)[0]


def first_groups(rows):
    seen = set()
    out = []
    for row in rows:
        k = group(row)
        if k not in seen:
            seen.add(k)
            out.append(row)
    return out


def tally(pairs):
    return {"total": len(pairs), "covered": sum(p is not None for p, _ in pairs),
            "exact": sum(p is not None and p == y for p, y in pairs)}


def evaluate(t, train, exam, codes):
    # Each arm gets the same chronological observed prefix. No scoring target is
    # passed to predict(): only after forecasts are committed is it observed.
    enc = dict(zip(LABELS, codes))
    dec = {v: k for k, v in enc.items()}
    predictors = {n: t.Predictor("symbiosis") for n in ARMS}
    pending = dict.fromkeys(ARMS)
    counts = {n: collections.Counter() for n in ARMS}
    last = dict.fromkeys(ARMS)
    def observe(row):
        for n in ARMS:
            label = row["answers"][n]
            pending[n] = predictors[n].observe(enc[label])
            counts[n][label] += 1
            last[n] = label
    for row in train:
        observe(row)
    out = []
    for row in exam:
        start = time.process_time_ns()
        forecasts = {
            "tachyon": {n: dec.get(pending[n]) for n in ARMS},
            "persistence": dict(last),
            "mode": {n: counts[n].most_common(1)[0][0] if counts[n] else None
                     for n in ARMS},
        }
        elapsed = time.process_time_ns() - start
        def predicted_conflict(p):
            vals = [p[n] for n in FACES]
            if any(v is None for v in vals):
                return None
            return len(set(vals)) > 1
        # GENESIS flag is a historical observed controller result, not recreated
        # by this script. Disagreement proxy is tested against that flag.
        out.append({"case": row["case"], "forecast": forecasts,
                    "conflict_forecast": {k: predicted_conflict(v) for k,v in forecasts.items()},
                    "observed": row["answers"], "observed_conflict": row["conflict"],
                    "forecast_cpu_ns_combined": elapsed})
        observe(row)
    metrics = {}
    for m in ("tachyon", "persistence", "mode"):
        metrics[m] = {
            "faces": {n: tally([(r["forecast"][m][n], r["observed"][n]) for r in out])
                      for n in ARMS},
            "conflict": tally([(r["conflict_forecast"][m], r["observed_conflict"]) for r in out]),
        }
    return {"encoding": enc, "metrics": metrics, "rows": out}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--tachyon", type=Path, required=True)
    p.add_argument("--experience", type=Path, required=True)
    p.add_argument("--trace", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    path = a.tachyon / "research/tachyon/chronos_native_r20.py"
    head = subprocess.check_output(["git", "-C", str(a.tachyon), "rev-parse", "HEAD"], text=True).strip()
    raw = path.read_bytes()
    assert head == PIN
    assert hashlib.sha1(("blob %d" % len(raw)).encode() + bytes([0]) + raw).hexdigest() == BLOB
    spec = importlib.util.spec_from_file_location("original_tachyon", path)
    t = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(t)
    assert t.prefix_contract() == 24
    old = json.loads(a.experience.read_text())
    trace = json.loads(a.trace.read_text())
    assert old["source_run"] == 47300547906
    assert trace["source_run"] == 47305235566
    train = [{"case":r["case"], "answers":{n:r["predictions"][n] for n in ARMS},
              "conflict":r["genesis_conflict"]} for r in old["rows"]]
    exam = trace["rows"]
    assert len(train)==48 and len(exam)==32
    assert len(first_groups(train))==12 and len(first_groups(exam))==8
    for row in train+exam:
        assert set(row["answers"]) == set(ARMS)
        assert set(row["answers"].values()) <= set(LABELS)
        assert type(row["conflict"]) is bool
    encodings = [list(range(len(LABELS)))]
    for seed in (5201, 5202, 5203, 5204, 5205, 5206, 5207):
        codes = list(range(len(LABELS)))
        random.Random(seed).shuffle(codes)
        encodings.append(codes)
    results = {}
    for name, tr, ex in (("all_rotations", train, exam),
                         ("first_per_semantic_group", first_groups(train), first_groups(exam))):
        results[name] = [evaluate(t, tr, ex, c) for c in encodings]
    report = {"schema":"janus.omni.r52j.historical_tachyon_diagnostic.v1",
              "original_predictor_commit":PIN, "original_predictor_blob":BLOB,
              "prior_run":old["source_run"], "evaluation_run":trace["source_run"],
              "prior_trace_sha256":hashlib.sha256(a.experience.read_bytes()).hexdigest(),
              "evaluation_trace_sha256":hashlib.sha256(a.trace.read_bytes()).hexdigest(),
              "scope":"post-hoc historical response prediction, not independent; categorical encodings arbitrary; group-first is primary, rotations diagnostic",
              "prefix_controls":24, "results":results, "new_neural_calls":0,
              "native_i0":False, "independent_snap":False, "production_admission":False,
              "authority_delta":0, "verdict":"HISTORICAL_DIAGNOSTIC_ONLY"}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print("OMNI_R52J_TACHYON " + json.dumps({
        "prefix_controls":24, "primary":[{"encoding":x["encoding"],"metrics":x["metrics"]}
            for x in results["first_per_semantic_group"]], "verdict":report["verdict"]}))
if __name__ == "__main__":
    main()
