"""Local observatory extensions. Remote data is read-only; journals stay on operator PC."""
import datetime as dt
import json
import os
from pathlib import Path
import re
import statistics
import sys
import uuid

CORE = "Hawkar-usls/Janus-Demiurge"
REGISTRY = "Hawkar-usls/janus-meta-registry"
GS_PATH = "data/JANUS-GEAR-SCORE-R35-COGNITIVE-HOMEOSTASIS-RESULT.json"
GS_RECOVERY = "data/JANUS-KEY-R31-GEAR-SCORE-R36-RECEIPT-RECOVERY.json"
SWARM_PATH = "scout_swarm/state/SCOUT_SWARM_STATUS-v1.json"
CONDUCTOR_PATH = "demiurge/conductor/state/JANUS_CONDUCTOR_STATE.json"
SESSION = uuid.uuid4().hex
JOURNAL = None
COLOR = False
WEIGHTS = None


def configure(no_color=False, no_journal=False, journal_dir=None):
    global JOURNAL, COLOR
    COLOR = not no_color and sys.stdout.isatty() and "NO_COLOR" not in os.environ
    if COLOR and os.name == "nt":
        try:
            import ctypes
            kernel = ctypes.windll.kernel32
            handle = kernel.GetStdHandle(-11)
            mode = ctypes.c_uint()
            COLOR = bool(kernel.GetConsoleMode(handle, ctypes.byref(mode)) and
                         kernel.SetConsoleMode(handle, mode.value | 4))
        except Exception:
            COLOR = False
    if not no_journal:
        root = Path(journal_dir) if journal_dir else Path(os.getenv("LOCALAPPDATA") or Path.home()) / "JANUS" / "observer"
        root.mkdir(parents=True, exist_ok=True)
        JOURNAL = root
    return JOURNAL


def timestamp():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def emit(text, kind=None, persist=True):
    global JOURNAL
    line = str(text)
    if kind is None:
        if re.search(r"\b(?:UNKNOWN|PARTIAL|HOLD|DEGRADED|STALE|queued|pending|waiting)\b", line, re.I):
            kind = "warning"
        elif re.search(r"\b(?:failure|failed|error|cancelled)\b", line, re.I):
            kind = "error"
        elif re.search(r"\b(?:in_progress|ACTIVE|RUNNING|LIVE JOB)\b", line, re.I):
            kind = "active"
        elif re.search(r"\b(?:success|PASS)\b", line, re.I):
            kind = "success"
        elif line.startswith(("EVENT", "WEIGHT DELTA")):
            kind = "event"
        else:
            kind = "info"
    palette = {"warning": "33", "error": "31", "active": "36", "success": "32", "event": "35", "info": "37", "training": "94", "compute": "32", "transfer": "35", "recovery": "31"}
    print(("\x1b[" + palette[kind] + "m" + line + "\x1b[0m") if COLOR else line, flush=True)
    if JOURNAL is None or not persist:
        return
    # Do not retain arbitrary job stdout or errors containing server response bodies.
    record = {"utc": timestamp(), "session": SESSION, "kind": kind, "message": line[:1500]}
    date = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    paths = [JOURNAL / ("observer-" + date + ".jsonl")]
    if kind in ("warning", "error"):
        paths.append(JOURNAL / ("errors-" + date + ".jsonl"))
    if line.startswith(("EVENT", "WEIGHT DELTA", "CONDUCTOR", "AGENT RUN")):
        paths.append(JOURNAL / ("events-" + date + ".jsonl"))
    try:
        data = json.dumps(record, ensure_ascii=False) + "\n"
        for path in paths:
            with path.open("a", encoding="utf-8") as fp:
                fp.write(data)
    except OSError:
        print("JOURNAL UNKNOWN: local write failed; observation continues", flush=True)
        JOURNAL = None


def json_source(api, repo, path):
    return api(f"repos/{repo}/contents/{path}?ref=main", "-H", "Accept: application/vnd.github.raw+json")


def weight_delta(s, out):
    global WEIGHTS
    meta = s.get("checkpoint_meta", {})
    current = {k: s.get(k) for k in ("attempt_count", "promotion_count", "rejection_count", "checkpoint_sha256")}
    current["candidate_eval_loss"] = meta.get("candidate_eval_loss")
    current["candidate_anchor_eval_loss"] = meta.get("candidate_anchor_eval_loss")
    if WEIGHTS is None:
        out("WEIGHT DELTA | baseline established; next scan measures change")
    else:
        deltas = []
        for k in ("attempt_count", "promotion_count", "rejection_count"):
            a, b = current[k], WEIGHTS[k]
            deltas.append(f"{k}={a-b:+d}" if type(a) is int and type(b) is int else f"{k}=UNKNOWN")
        out("WEIGHT DELTA |", " ".join(deltas), "| checkpoint changed:", current["checkpoint_sha256"] != WEIGHTS["checkpoint_sha256"])
        # Adaptive holdout changes across corpus revisions; do not report it as comparable gain.
        a, b = current["candidate_anchor_eval_loss"], WEIGHTS["candidate_anchor_eval_loss"]
        if isinstance(a, (float, int)) and isinstance(b, (float, int)):
            out("WEIGHT DELTA | reported anchor loss change:", f"{a-b:+.8f}", "(comparability requires same anchor contract)")
    WEIGHTS = current


def gear(api, out):
    try:
        g = json_source(api, REGISTRY, GS_PATH)
        out("GEAR SCORE | historical R3.5 | date:", g.get("date", "UNKNOWN"),
            "| live total:", g.get("live_total") if g.get("live_total") is not None else "UNKNOWN",
            "| registered coverage:", g.get("registered_coverage_unchanged", "UNKNOWN"))
        out("GEAR SCORE | historical source:", REGISTRY + "/" + GS_PATH)
    except Exception:
        out("GEAR SCORE UNKNOWN | R3.5 receipt unavailable")
    try:
        g = json_source(api, REGISTRY, GS_RECOVERY)
        out("GEAR SCORE | R3.6 historical recovery:", g.get("status", "UNKNOWN"),
            "| date:", g.get("date", "UNKNOWN"), "| live GS:",
            g.get("live_gs") if g.get("live_gs") is not None else "UNKNOWN")
    except Exception:
        out("GEAR SCORE UNKNOWN | R3.6 receipt unavailable")
    out("GEAR SCORE R4 | UNKNOWN: no canonical current R4 source bound; workflow success is not GS")


def agents(api, out, all_runs):
    try:
        s = json_source(api, CORE, SWARM_PATH)
        out("AGENTS | committed SCOUT receipt |", s.get("updated_at_utc", "UNKNOWN"), "| run:", s.get("run_id", "UNKNOWN"))
        out("AGENTS | snapshots:", s.get("agents_snapshot_observed", "UNKNOWN"), "/", s.get("agents_expected", "UNKNOWN"),
            "| model synthesis OK:", s.get("agents_model_synthesis_ok", "UNKNOWN"),
            "| degraded:", len(s["agents_model_synthesis_degraded"]) if isinstance(s.get("agents_model_synthesis_degraded"), list) else "UNKNOWN")
        degraded = set(s.get("agents_model_synthesis_degraded", []))
        for name, turn in sorted(s.get("agent_spiral_turns", {}).items()):
            out("AGENT", name, "| turn:", turn, "|", "DEGRADED" if name in degraded else "snapshot recorded",
                "|", s.get("agent_ascent_status", {}).get(name, "UNKNOWN"))
    except Exception:
        out("AGENTS UNKNOWN | committed SCOUT receipt unavailable")
    candidates = [(repo, r) for repo, r in all_runs if re.search(r"agent.biograph|agent.connectome|mass.entity|spawnch|neural.population|scout.swarm", r.get("name", "")+" "+r.get("path", ""), re.I)]
    for repo, r in sorted(candidates, key=lambda x: x[1].get("updated_at", ""), reverse=True)[:12]:
        out("AGENT RUN", repo, "|", r.get("name", "?"), "|", r.get("status", "UNKNOWN"), "/", r.get("conclusion") or "-", "|", r["id"], "|", r.get("updated_at", "?"))
    out("AGENTS | simultaneous neural execution count: UNKNOWN (snapshot count is not live neural concurrency)")


def parse_time(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def conductor(api, out):
    try:
        s = json_source(api, CORE, CONDUCTOR_PATH)
        out("CONDUCTOR | last committed cycle:", s.get("last_cycle_id", "UNKNOWN"),
            "| phase:", s.get("last_final_phase", "UNKNOWN"), "| reason:", s.get("last_terminal_reason", "UNKNOWN"))
        for child in s.get("last_child_conclusions", []):
            out("CONDUCTOR CHILD", child.get("phase", "?"), "|", child.get("workflow", "?"), "|", child.get("conclusion", "UNKNOWN"))
    except Exception:
        out("CONDUCTOR UNKNOWN | committed cycle receipt unavailable")
    try:
        r = api(f"repos/{CORE}/actions/workflows/janus-demiurge-conductor.yml/runs?per_page=10")["workflow_runs"]
        durations = []
        for item in r:
            start = parse_time(item["run_started_at"])
            if item["status"] == "completed":
                seconds = (parse_time(item["updated_at"]) - start).total_seconds()
                if seconds >= 0:
                    if item.get("conclusion") == "success":
                        durations.append(seconds)
                    out("CONDUCTOR RUN", item["id"], "|", item.get("conclusion"), "| API run duration estimate:", round(seconds, 1), "s")
            elif item["status"] == "in_progress":
                out("CONDUCTOR RUN", item["id"], "| in_progress | elapsed:", round((dt.datetime.now(dt.timezone.utc)-start).total_seconds(), 1), "s")
            else:
                out("CONDUCTOR RUN", item["id"], "|", item["status"], "| duration UNKNOWN")
        if durations:
            out("CONDUCTOR | successful workflow median (sample", len(durations), "):", round(statistics.median(durations), 1), "s | not exact cognitive cycle duration")
    except Exception:
        out("CONDUCTOR UNKNOWN | workflow timing unavailable")
