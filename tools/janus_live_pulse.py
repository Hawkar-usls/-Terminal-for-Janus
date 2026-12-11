"""Live pulse and explicit opt-in fast-forward update for the existing Terminal."""
import subprocess
import time
from pathlib import Path
import re
import json
import datetime as dt

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "https://github.com/Hawkar-usls/-Terminal-for-Janus.git"
RELOAD = 75
CORE = "Hawkar-usls/Janus-Demiurge"


def git(*args):
    p = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True,
                       encoding="utf-8", errors="replace", timeout=45)
    if p.returncode:
        raise RuntimeError("git command failed: " + args[0])
    return p.stdout.strip()


def check_update(out):
    """Only fast-forward the operator's clean main to the explicitly trusted origin."""
    try:
        if git("remote", "get-url", "origin").lower().removesuffix(".git") != ORIGIN.lower().removesuffix(".git"):
            raise ValueError("unexpected origin")
        if git("branch", "--show-current") != "main" or git("status", "--porcelain", "--untracked-files=no"):
            raise ValueError("main checkout not clean")
        before = git("rev-parse", "HEAD")
        git("fetch", "--no-tags", "origin", "refs/heads/main:refs/remotes/origin/main")
        after = git("rev-parse", "refs/remotes/origin/main")
        if before == after:
            return False
        if not re.fullmatch(r"[0-9a-f]{40}", after):
            raise ValueError("invalid update ref")
        git("merge-base", "--is-ancestor", before, after)
        # Parse the entrypoint, modules and reciprocal contract before activation.
        for path in ("tools/janus_live_observer.py", "tools/janus_observatory_r2.py",
                     "tools/janus_demiurge_link.py", "tools/janus_live_pulse.py",
                     "tools/janus_live_supervisor.py", "tools/janus_training_panel_ru.py", "tools/janus_runner_inventory.py", "tools/janus_distributed_metrology.py", "tools/janus_neural_sync_r33.py", "tools/janus_module_watch_r35.py", "tools/janus_scout_trace_r36.py", "tools/janus_tachyon_forecast_view.py", "tools/janus_attention_view.py"):
            compile(git("show", after + ":" + path), path, "exec")
        c = json.loads(git("show", after + ":contracts/JANUS_DEMIURGE_TERMINAL_LINK-v1.json"))
        if c.get("mode") != "COMMIT_PINNED_READ_ONLY" or c.get("authority") != dict.fromkeys(
                ("remote_write", "workflow_dispatch", "external_ai_call", "weight_mutation",
                 "truth", "automatic_promotion", "private_publication"), False):
            raise ValueError("update contract authority rejected")
        git("merge", "--ff-only", after)
        if git("rev-parse", "HEAD") != after:
            raise ValueError("unexpected update head")
        out("EVENT TERMINAL UPDATE", before[:12], "->", after[:12], "| validated fast-forward; reload observer in same window")
        return True
    except (OSError, subprocess.SubprocessError, RuntimeError, ValueError, SyntaxError) as exc:
        out("TERMINAL UPDATE HOLD | keeping current observer:", str(exc)[:160], kind="warning")
        return False


class Pulse:
    def __init__(self):
        self.previous = {}
        self.head = None
        self.failures = 0

    def poll(self, api, out, link, describe):
        try:
            budget = api("rate_limit")["resources"]["core"]
            if budget["remaining"] < 200:
                raise RuntimeError("shared API reserve")
            head = api(f"repos/{CORE}/git/ref/heads/main")["object"]["sha"]
            runs = api(f"repos/{CORE}/actions/runs?per_page=12")["workflow_runs"]
            current = {(r["id"], r.get("run_attempt", 1)): (r["status"], r.get("conclusion")) for r in runs}
            for r in runs:
                key = (r["id"], r.get("run_attempt", 1))
                if self.previous and self.previous.get(key) != current[key]:
                    out("EVENT LIVE", describe(CORE, r), kind="error" if r.get("conclusion") == "failure" else "event")
            self.previous = current
            if head != self.head:
                link.bind()
                w = link.verified_weights()
                out("EVENT DEMIURGE STATE", link.head[:12], "| attempts:", w.get("attempt_count", "UNKNOWN"),
                    "| promotions:", w.get("promotion_count", "UNKNOWN"), "| rejected:", w.get("rejection_count", "UNKNOWN"))
                self.head = link.head
            out("LIVE PULSE |", dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "| DEMIURGE | latest 12 runs | active:", sum(r["status"] == "in_progress" for r in runs),
                "| queued:", sum(r["status"] == "queued" for r in runs), "| source:", self.head[:12])
            self.failures = 0
        except Exception:
            self.failures += 1
            out("LIVE PULSE UNKNOWN | source unavailable or budget reserved | retry with backoff", kind="warning")

    def wait(self, seconds, api, out, link, describe, autoupdate, pulse_interval):
        deadline = time.monotonic() + max(1, seconds)
        next_pulse = time.monotonic()
        next_update = time.monotonic()
        while time.monotonic() < deadline:
            now = time.monotonic()
            if autoupdate and now >= next_update:
                if check_update(out):
                    return RELOAD
                next_update = time.monotonic() + 60
            if pulse_interval and now >= next_pulse:
                self.poll(api, out, link, describe)
                next_pulse = time.monotonic() + min(300, pulse_interval * (2 ** min(self.failures, 3)))
            time.sleep(max(0.1, min(1, deadline - time.monotonic())))
        return 0
