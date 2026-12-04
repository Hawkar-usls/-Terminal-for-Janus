"""R5.2j pre-admission gate; no production dispatch or model changes.

This is a candidate contract, not the native TACHYON/I0/SNAP integration.
The caller must verify artifact provenance outside this module. A JSON
report alone is never authority. Replay evidence is never novel experience.
"""
from dataclasses import dataclass

R52I_RUN = "47307907571"
R52I_SCHEMA = "janus.omni.r52i.native_functional_recovery.v1"


@dataclass(frozen=True)
class RecoveryDecision:
    eligible_for_fresh_exam: bool
    reasons: tuple
    novel_experience: int = 0
    production_admission: bool = False


def recovery_gate(report, *, artifact_provenance_verified=False):
    reasons = []
    if artifact_provenance_verified is not True:
        reasons.append("ARTIFACT_PROVENANCE_HOLD")
    if not isinstance(report, dict):
        return RecoveryDecision(False, tuple(reasons + ["REPORT_MISSING"]))
    if report.get("schema") != R52I_SCHEMA or str(report.get("run_id")) != R52I_RUN:
        reasons.append("UNEXPECTED_RECOVERY_REPORT")
    for key in ("prior_experience_verified", "home_ledger_verified",
                "all_adapters_unchanged", "exam_replays_r52h",
                "native_execution_verified", "native_retrieval_verified"):
        if report.get(key) is not True:
            reasons.append("MISSING_" + key.upper())
    boot = report.get("home_boot")
    if not isinstance(boot, dict) or boot.get("ready") is not True:
        reasons.append("HOME_BINDING_HOLD")
    if any(report.get(k) is not False for k in
           ("native_home_admission", "production_promoted", "neural_training")):
        reasons.append("SCOPE_VIOLATION")
    if type(report.get("authority_delta")) is not int or report["authority_delta"] != 0:
        reasons.append("AUTHORITY_DELTA")
    rows = report.get("native_execution")
    if not isinstance(rows, list) or len(rows) != 1:
        reasons.append("EXPECTED_ONE_BOUNDED_NATIVE_ATTEMPT")
    else:
        r = rows[0]
        if not isinstance(r, dict) or not (
            r.get("integrity") is True
            and type(r.get("returncode")) is int and r["returncode"] == 0
            and r.get("status") == "VERIFIED_SOURCE_POINTERS_ONLY"
            and type(r.get("citations")) is int and r["citations"] > 0
            and r.get("home_authorized_dispatch") is False
            and r.get("code_ref") == "d5bd8cee4ea8352648a536be0a5b095bff942aa2"
            and r.get("state_ref") == "6f2b71d6073d41264155c1911f29ecb770611948"
        ):
            reasons.append("NO_VERIFIED_NATIVE_RETRIEVAL")
    return RecoveryDecision(not reasons, tuple(reasons))


def experience_partition(previous_groups, observations):
    """Deduplicate by independently assigned semantic group, not rotation/run.
    Input rows must carry stable semantic_group_id from a sealed exam manifest.
    IDs are NOT evidence that the questions are actually semantically disjoint.
    Replays and unresolved provenance never increase the novel sample count.
    """
    seen = set(previous_groups)
    novel, replay, hold = [], [], []
    for row in observations:
        if not isinstance(row, dict):
            hold.append(row)
            continue
        group = row.get("semantic_group_id")
        if not isinstance(group, str) or not group.strip() or row.get("provenance_verified") is not True:
            hold.append(row)
        elif row.get("replay") is True or group in seen:
            replay.append(row)
        elif row.get("replay") is not False or row.get("semantic_disjointness_verified") is not True:
            hold.append(row)
        else:
            seen.add(group)
            novel.append(row)
    return {"novel": novel, "replay": replay, "hold": hold}


# A fresh exam must bind the actual existing organs to typed, read-only calls.
# No dispatcher is supplied here: caller integration and independent SNAP are
# prerequisites, and no report can grant production authorization.
