#!/usr/bin/env python3
"""Read-only Windows/CMD observation of the existing JANUS GitHub organism."""
import argparse
import concurrent.futures as cf
import datetime as dt
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import janus_observatory_r2 as r2
from janus_demiurge_link import Link
from janus_live_pulse import Pulse, RELOAD

ROOT = Path(__file__).resolve().parents[1]
OWNER = "Hawkar-usls"
CORE = f"{OWNER}/Janus-Demiurge"
STATE = "janus_model/state/"
ACTIVE = {"queued", "in_progress", "waiting", "requested", "pending"}
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
TOKEN = re.compile(r"(?i)\b(?:gh[pousr]_[A-Za-z0-9_]+|github_pat_[A-Za-z0-9_]+|(?:bearer\s+)[A-Za-z0-9._-]+)\b")
SECRET = re.compile(r"(?i)(\b(?:[A-Z0-9_]*(?:TOKEN|SECRET|PASSWORD|API_KEY|ACCESS_KEY)[A-Z0-9_]*)\s*[:=]\s*)[^\s,;]+")


def clean(value):
    s = ANSI.sub("", str(value))
    s = "".join(ch if ch.isprintable() or ch == "\t" else " " for ch in s)
    return SECRET.sub(r"\1[REDACTED]", TOKEN.sub("[REDACTED]", s))


def out(*args, persist=True, kind=None):
    r2.emit(" ".join(clean(a) for a in args), kind=kind, persist=persist)


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def gh(*args, timeout=30):
    env = dict(os.environ, GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1", NO_COLOR="1")
    p = subprocess.run(["gh", *args], capture_output=True, encoding="utf-8",
                       errors="replace", env=env, timeout=timeout)
    if p.returncode:
        raise RuntimeError(clean(p.stderr.strip() or "gh returned " + str(p.returncode))[:300])
    return p.stdout


def api(endpoint, *flags):
    return json.loads(gh("api", "--method", "GET", endpoint, *flags))


def state_file(name):
    endpoint = f"repos/{CORE}/contents/{STATE}{name}?ref=main"
    return api(endpoint, "-H", "Accept: application/vnd.github.raw+json")


def discover(all_public=False):
    cfg = json.loads((ROOT / "config/JANUS_CONSTELLATION.json").read_text(encoding="utf-8"))
    eco = json.loads((ROOT / "config/JANUS_ECOSYSTEM_OBSERVER.json").read_text(encoding="utf-8"))
    known = {cfg["terminal"], cfg["habitat"]["repository"], CORE}
    known.update(n["repository"] for n in cfg["nodes"])
    known.update(n["repository"] for n in eco["discovery_candidates"])
    excluded = {n["repository"].lower() for n in eco["excluded_public_repositories"]}
    pages = api(f"users/{OWNER}/repos?per_page=100&type=owner", "--paginate", "--slurp")
    public = [r for page in pages for r in page if not r["archived"] and not r["private"]]
    # Default: all non-fork public projects except the existing observer exclusions.
    # Canonical public nodes remain included even if the repository is a fork.
    known = {s.lower() for s in known}
    return sorted({r["full_name"] for r in public if all_public or
                   (r["full_name"].lower() not in excluded and
                    (not r["fork"] or r["full_name"].lower() in known))}, key=str.lower)


def scan(repo):
    base = f"repos/{repo}/actions/runs"
    recent = api(base + "?per_page=20")["workflow_runs"]
    runs = {r["id"]: r for r in recent}
    incomplete = []
    # Explicit active queries also catch runs older than the recent window.
    for status in ("in_progress", "queued", "waiting", "requested", "pending"):
        try:
            data = api(base + f"?status={status}&per_page=100")
            found = {r["id"]: r for r in data["workflow_runs"]}
            # GitHub's result count can change while active workflows finish.
            # Retry a short first page once; paginate at most three pages.
            if data["total_count"] > len(found) and len(found) < 100:
                data = api(base + f"?status={status}&per_page=100&page=1")
                found = {r["id"]: r for r in data["workflow_runs"]}
            if data["total_count"] > len(found):
                for page in range(2, 4):
                    more = api(base + f"?status={status}&per_page=100&page={page}")
                    found.update({r["id"]: r for r in more["workflow_runs"]})
                    if len(found) >= data["total_count"] or len(more["workflow_runs"]) < 100:
                        break
                if data["total_count"] > len(found):
                    incomplete.append(status + ": count changed or pagination bounded")
            runs.update(found)
        except Exception as exc:
            incomplete.append(status + ": source request failed")
    return list(runs.values()), incomplete


def show_weights(link):
    try:
        s = link.verified_weights()
        m = s.get("checkpoint_meta", {})
        out("NATIVE WEIGHTS | committed telemetry, not GPU live memory")
        out("  attempts:", s.get("attempt_count", "UNKNOWN"),
            "promotions:", s.get("promotion_count", "UNKNOWN"),
            "rejections:", s.get("rejection_count", "UNKNOWN"),
            "parameters:", s.get("parameter_count", "UNKNOWN"))
        out("  status:", s.get("model_status", "UNKNOWN"), "checkpoint:", s.get("checkpoint_sha256", "UNKNOWN"))
        out("  last promoted evaluation loss:", m.get("candidate_eval_loss", "UNKNOWN"),
            "anchor loss:", m.get("candidate_anchor_eval_loss", "UNKNOWN"),
            "global L2:", s.get("global_l2", "UNKNOWN"))
        r2.weight_delta(s, out)
    except Exception as exc:
        out("NATIVE WEIGHTS UNKNOWN: source unavailable")
        out("  DETAIL:", exc, persist=False)


def show_spine(link):
    try:
        s = link.source("research").get("external_context", {})
        out("RESEARCH SPINE | committed context | BEETLE sequence:", s.get("beetle_processed_sequence", "UNKNOWN"),
            "| public bound:", s.get("public_repository_bound_count", "UNKNOWN"),
            "| status:", s.get("org_surface_status", "UNKNOWN"))
    except Exception as exc:
        out("RESEARCH SPINE UNKNOWN: source unavailable")
        out("  DETAIL:", exc, persist=False)


def stale(r):
    try:
        updated = dt.datetime.fromisoformat(r["updated_at"].replace("Z", "+00:00"))
        return dt.datetime.now(dt.timezone.utc) - updated > dt.timedelta(hours=24)
    except (KeyError, ValueError, TypeError):
        return False


def describe(repo, r):
    return (f"{repo.split('/', 1)[1]} | {r.get('status', 'UNKNOWN')}"
            f"/{r.get('conclusion') or '-'} | {r.get('name', '?')}"
            f" | #{r['id']} a{r.get('run_attempt', '?')} | {r.get('updated_at', '?')}")


def jobs(repo, r):
    data = api(f"repos/{repo}/actions/runs/{r['id']}/jobs?per_page=100")
    result = []
    for job in data["jobs"]:
        if job["status"] == "completed":
            continue
        step = next((s["name"] for s in job.get("steps", []) if s["status"] == "in_progress"), "-")
        result.append(f"  JOB {job['name']} | {job['status']} | STEP {step}")
    if data["total_count"] > len(data["jobs"]):
        result.append("  JOB COVERAGE PARTIAL (first 100)")
    return result


def show_log(repo, r, tail, raw_log=False):
    out("LOG", describe(repo, r), "|", r.get("html_url", ""))
    try:
        raw = gh("run", "view", str(r["id"]), "--repo", repo, "--attempt",
                 str(r.get("run_attempt", 1)), "--log", timeout=45)
        lines = [line for line in raw.splitlines() if line.strip()]
        if not raw_log:
            useful = [line for line in lines if not re.search(
                r"\t(?:Post .+|Complete job|Set up job)\t", line, re.I)]
            if useful:
                lines = useful
                out("  Activity tail (setup/cleanup omitted; --raw-logs for raw tail)")
        if not lines:
            out("  LOG EMPTY OR NOT PUBLISHED")
        for line in lines[-tail:]:
            out(" ", line[:500], persist=False)
        return bool(lines)
    except Exception as exc:
        out("  LOG UNAVAILABLE", kind="warning")
        out("  LOG DETAIL:", exc, persist=False)
        return False


def rate():
    r = api("rate_limit")["resources"]["core"]
    out("GITHUB API | remaining:", r["remaining"], "/", r["limit"],
        "| reset UTC:", dt.datetime.fromtimestamp(r["reset"], dt.timezone.utc).isoformat())
    return r


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", action="append", help="Focus on a named Hawkar-usls repository; repeatable.")
    p.add_argument("--all-public", action="store_true", help="Include forks/excluded public projects.")
    p.add_argument("--interval", type=int, default=300, help="Seconds between scans; minimum 120.")
    p.add_argument("--once", action="store_true")
    p.add_argument("--agents", action="store_true", help="Show individual historical neural agent metrics.")
    p.add_argument("--full", action="store_true", help="Full technical observer instead of Russian training panel.")
    p.add_argument("--auto-update", action="store_true", help="Enable trusted main fast-forward updates through supervisor.")
    p.add_argument("--pulse-interval", type=int, default=30, help="DEMIURGE heartbeat seconds (15..300; 0 disables).")
    p.add_argument("--no-color", action="store_true")
    p.add_argument("--no-journal", action="store_true")
    p.add_argument("--journal-dir")
    p.add_argument("--logs", choices=("all", "failed", "none"), default="all")
    p.add_argument("--tail", type=int, default=8)
    p.add_argument("--raw-logs", action="store_true", help="Include setup and cleanup log lines.")
    p.add_argument("--log-limit", type=int, default=2)
    p.add_argument("--job-limit", type=int, default=8)
    p.add_argument("--show-stale", action="store_true", help="List active statuses unchanged for over 24 hours.")
    p.add_argument("--run", type=int, help="Show a specific completed run's log; requires one --repo.")
    a = p.parse_args()
    if a.pulse_interval != 0 and not 15 <= a.pulse_interval <= 300:
        p.error("--pulse-interval must be 0 or 15..300")
    if a.auto_update and os.getenv("JANUS_LIVE_SUPERVISED") != "1":
        p.error("Use tools/janus_live_supervisor.py for automatic code updates.")
    if not shutil.which("gh"):
        p.error("GitHub CLI (gh) is required. Run gh auth login first.")
    if a.interval < 120 or not 1 <= a.tail <= 100 or not 0 <= a.log_limit <= 10 or not 0 <= a.job_limit <= 20:
        p.error("interval >=120, tail 1..100, log-limit 0..10, job-limit 0..20")
    try:
        journal = r2.configure(a.no_color, a.no_journal, a.journal_dir)
    except OSError:
        journal = None
        out("JOURNAL UNKNOWN: cannot initialize local journal")
    out("JOURNAL", journal if journal else "disabled", persist=False)
    repos = []
    for name in a.repo or []:
        full = name if "/" in name else f"{OWNER}/{name}"
        if not re.fullmatch(r"Hawkar-usls/[-A-Za-z0-9_.]+", full, re.I):
            p.error("Only Hawkar-usls repositories are supported.")
        repos.append(full)
    repos = sorted(set(repos), key=str.lower)
    if a.run is not None:
        if len(repos) != 1 or a.run <= 0:
            p.error("--run requires exactly one --repo and positive run ID.")
        r = api(f"repos/{repos[0]}/actions/runs/{a.run}")
        return 0 if show_log(repos[0], r, a.tail, True) else 1
    link = Link(api)
    if not a.full and not a.all_public and (not repos or repos == [CORE]):
        from janus_training_panel_ru import run
        return run(a, api, link, out, discover)
    pulse = Pulse()
    previous = {}
    first_scan = True
    logged = set()
    # Never start jobs or write remote state; only a local metadata journal.
    out("JANUS TERMINAL | LIVE OBSERVER R2.2 | READ_ONLY | Ctrl+C to exit")
    out("LIVE MODE | DEMIURGE pulse:", a.pulse_interval, "s | code auto-update:", a.auto_update)
    while True:
        began = time.monotonic()
        targets = repos
        out("\n" + "=" * 90)
        out("OBSERVED UTC", utc(), "| local", dt.datetime.now().astimezone().isoformat(timespec="seconds"))
        try:
            targets = repos or discover(a.all_public)
            if not targets:
                raise RuntimeError("no discovered repositories")
            budget = rate()
            required = 9 * len(targets) + 17 + a.job_limit + a.log_limit * 20 + 50
            # Reserve headroom for other real JANUS sessions.
            if budget["remaining"] < required:
                raise RuntimeError("API budget low; scan skipped, state UNKNOWN")
            out("SCOPE", len(targets), "repositories | recent 20 + active status queries",
                "| workflows are execution evidence, not intelligence evidence")
            all_runs, unknown, partial = [], [], []
            with cf.ThreadPoolExecutor(max_workers=6) as pool:
                futures = {pool.submit(scan, repo): repo for repo in targets}
                for future in cf.as_completed(futures):
                    repo = futures[future]
                    try:
                        runs, gaps = future.result()
                        all_runs.extend((repo, r) for r in runs)
                        if gaps:
                            partial.append(repo)
                            out("PARTIAL", repo, "|", "; ".join(gaps))
                        latest = max(runs, key=lambda r: r.get("created_at", ""), default=None)
                        counts = {s: sum(r["status"] == s for r in runs) for s in ACTIVE}
                        out("REPO", repo.split("/", 1)[1], "| active observed:", sum(counts.values()),
                            "| latest:", (latest.get("name", "?") + " / " +
                            (latest.get("conclusion") or latest.get("status", "?"))) if latest else "NO RUNS",
                            "| coverage:", "PARTIAL" if gaps else "OK",
                            kind="warning" if gaps else ("active" if any(r["status"] == "in_progress" and not stale(r) for r in runs) else ("success" if latest and latest.get("conclusion") == "success" else ("error" if latest and latest.get("conclusion") == "failure" else "info"))))
                    except Exception as exc:
                        unknown.append(repo)
                        out("UNKNOWN", repo, "| source read failed")
                        out("  DETAIL:", exc, persist=False)
            active = sorted([(repo, r) for repo, r in all_runs if r["status"] in ACTIVE],
                            key=lambda x: x[1].get("updated_at", ""), reverse=True)
            completed = sorted([(repo, r) for repo, r in all_runs if r["status"] == "completed"],
                               key=lambda x: x[1].get("updated_at", ""), reverse=True)
            stale_runs = [(repo, r) for repo, r in active if stale(r)]
            out("SUMMARY | fully scanned:", len(targets)-len(unknown)-len(partial), "/", len(targets),
                "| partial:", len(partial), "| unknown:", len(unknown),
                "| active observed:", len(active), "| unchanged >24h:", len(stale_runs),
                "| queued:", sum(r["status"] == "queued" for _, r in active),
                "| running:", sum(r["status"] == "in_progress" for _, r in active),
                "| sampled completed:", len(completed),
                "| sampled success:", sum(r["conclusion"] == "success" for _, r in completed),
                "| sampled failure:", sum(r["conclusion"] == "failure" for _, r in completed))
            for repo, r in active:
                if a.show_stale or not stale(r):
                    out("STALE STATUS" if stale(r) else "ACTIVE", describe(repo, r))
            if stale_runs and not a.show_stale:
                by_repo = {}
                for repo, _ in stale_runs:
                    by_repo[repo] = by_repo.get(repo, 0) + 1
                out("STALE STATUS COUNTS (>24h; not evidence of current execution):",
                    ", ".join(f"{k.split(chr(47), 1)[1]}={v}" for k, v in sorted(by_repo.items())),
                    "| use --show-stale for IDs")
            for repo, r in [x for x in active if x[1]["status"] == "in_progress"][:a.job_limit]:
                out("LIVE JOB STATUS", describe(repo, r))
                try:
                    for line in jobs(repo, r):
                        out(line)
                except Exception as exc:
                    out("  JOB STATUS UNKNOWN: source unavailable")
                    out("  DETAIL:", exc, persist=False)
            if len([r for _, r in active if r["status"] == "in_progress"]) > a.job_limit:
                out("Job detail capped; use --repo to focus.")
            try:
                link.bind()
            except Exception:
                out("DEMIURGE LINK HOLD | reciprocal source binding failed", kind="warning")
            link.report(out)
            show_weights(link)
            show_spine(link)
            r2.gear(api, out)
            r2.agents(link.routed_api, out, all_runs)
            r2.conductor(link.routed_api, out)
            current = {(repo, r["id"], r.get("run_attempt", 1)):
                       (r["status"], r.get("conclusion")) for repo, r in all_runs}
            old = previous
            if not first_scan:
                for repo, r in all_runs:
                    k = (repo, r["id"], r.get("run_attempt", 1))
                    if previous.get(k) != current[k]:
                        out("EVENT", describe(repo, r), kind="error" if r.get("conclusion") == "failure" else "event")
            if first_scan:
                for repo, r in completed[:20]:
                    if r.get("conclusion") == "failure":
                        out("EVENT INITIAL FAILURE", describe(repo, r), kind="error")
            previous = current
            eligible = [(repo, r) for repo, r in completed if
                        (a.logs == "all" or (a.logs == "failed" and r["conclusion"] == "failure"))
                        and (repo, r["id"], r.get("run_attempt", 1)) not in logged
                        and (first_scan or old.get((repo, r["id"], r.get("run_attempt", 1))) !=
                             ("completed", r.get("conclusion")))]
            for repo, r in eligible[:a.log_limit]:
                if show_log(repo, r, a.tail, a.raw_logs):
                    logged.add((repo, r["id"], r.get("run_attempt", 1)))
            first_scan = False
            if len(logged) > 5000:
                logged.intersection_update(current)
            out("SCAN COMPLETE |", utc(), "| job statuses may be live; raw logs depend on GitHub publication")
            if a.once:
                return 1 if unknown or partial or not link.verified else 0
        except Exception as exc:
            out("SCAN UNKNOWN: source or budget unavailable")
            out("  DETAIL:", exc, persist=False)
            if a.once:
                return 1
        # Global scope can be large: cap average calls and leave shared API headroom.
        effective = max(a.interval, math.ceil((9 * len(targets) + 17 + a.job_limit + a.log_limit * 20) * 3600 / 2500))
        out("Next full refresh in", max(0, int(effective - (time.monotonic()-began))), "seconds | live pulse continues")
        if pulse.wait(effective - (time.monotonic()-began), api, out, link, describe, a.auto_update, a.pulse_interval) == RELOAD:
            return RELOAD


if __name__ == "__main__":
    # Legacy Windows code pages must not turn a valid observation into UNKNOWN.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        out("JANUS TERMINAL | observer stopped by operator")
        sys.exit(0)
