"""Reciprocal, commit-pinned DEMIURGE -> TERMINAL transport (read only)."""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = "contracts/JANUS_DEMIURGE_TERMINAL_LINK-v1.json"
CORE = "Hawkar-usls/Janus-Demiurge"
PREFIX = f"repos/{CORE}/contents/"
HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
EXPECTED_SOURCES = {
    "model_state": "janus_model/state/JANUS_MODEL_STATE.json",
    "weights": "janus_model/state/JANUS_WEIGHT_TELEMETRY.json",
    "decision": "janus_model/state/JANUS_LATEST_DECISION.json",
    "research": "janus_model/state/JANUS_RESEARCH_SPINE.json",
    "conductor": "demiurge/conductor/state/JANUS_CONDUCTOR_STATE.json",
    "scouts": "scout_swarm/state/SCOUT_SWARM_STATUS-v1.json",
    "key_attribution": "janus_model/state/KEYMASTER_ATTRIBUTION_R2_LATEST.json",
}


class Link:
    def __init__(self, api):
        self.api = api
        self.head = None
        self.cache = {}
        self.verified = False

    def bind(self):
        self.head = None
        self.cache.clear()
        self.verified = False
        contract = json.loads((ROOT / CONTRACT_PATH).read_text(encoding="utf-8"))
        if (contract.get("schema") != "janus.demiurge.terminal.telemetry_link.v1"
                or contract.get("source_repository") != CORE
                or contract.get("consumer_repository") != "Hawkar-usls/-Terminal-for-Janus"
                or contract.get("source_ref") != "main"
                or contract.get("mode") != "COMMIT_PINNED_READ_ONLY"
                or contract.get("sources") != EXPECTED_SOURCES
                or contract.get("authority") != dict.fromkeys(
                    ("remote_write", "workflow_dispatch", "external_ai_call", "weight_mutation",
                     "truth", "automatic_promotion", "private_publication"), False)):
            raise ValueError("local contract rejected")
        head = self.api(f"repos/{CORE}/git/ref/heads/main")["object"]["sha"]
        if not HEX40.fullmatch(head):
            raise ValueError("invalid source commit")
        remote = self.api(PREFIX + CONTRACT_PATH + "?ref=" + head,
                          "-H", "Accept: application/vnd.github.raw+json")
        if remote != contract:
            raise ValueError("reciprocal contract mismatch")
        self.head = head
        self.verified = True
        return head

    def source(self, name):
        if not self.verified:
            raise RuntimeError("DEMIURGE link not verified")
        path = EXPECTED_SOURCES[name]
        if name not in self.cache:
            self.cache[name] = self.api(PREFIX + path + "?ref=" + self.head,
                                        "-H", "Accept: application/vnd.github.raw+json")
        return self.cache[name]

    def routed_api(self, endpoint, *flags):
        # R2 source readers are reused, not replaced. Only contracted core paths
        # are allowed to use the pinned source. Workflow metadata remains live.
        if endpoint.startswith(PREFIX):
            path = endpoint[len(PREFIX):].split("?", 1)[0]
            for name, allowed in EXPECTED_SOURCES.items():
                if path == allowed:
                    return self.source(name)
            raise ValueError("uncontracted DEMIURGE source")
        return self.api(endpoint, *flags)

    def checkpoint(self):
        s = self.source("model_state")
        h = s.get("checkpoint_sha256")
        if not isinstance(h, str) or not HEX64.fullmatch(h):
            raise ValueError("invalid model-state checkpoint")
        return h

    def verified_weights(self):
        w = self.source("weights")
        if w.get("checkpoint_sha256") != self.checkpoint():
            raise ValueError("weight telemetry checkpoint mismatch")
        return w

    def report(self, out):
        if not self.verified:
            out("DEMIURGE LINK UNKNOWN | reciprocal binding unavailable")
            return
        out("DEMIURGE LINK PASS | reciprocal contract | source commit:", self.head, kind="success")
        try:
            state = self.source("model_state")
            w = self.verified_weights()
            same = all(state.get(k) == w.get(k) and type(state.get(k)) is int
                       for k in ("attempt_count", "promotion_count", "rejection_count"))
            out("DEMIURGE CHECKPOINT PASS | state and telemetry agree on checkpoint identity",
                self.checkpoint(), kind="success")
            out("DEMIURGE COUNTERS | model state:", state.get("attempt_count", "UNKNOWN"),
                "| telemetry:", w.get("attempt_count", "UNKNOWN"),
                "|", "MATCH" if same else "HOLD: telemetry lag or counter mismatch")
        except Exception:
            out("DEMIURGE CHECKPOINT HOLD | missing or inconsistent state/telemetry", kind="warning")
        try:
            d = self.source("decision")
            a = d.get("authority", {})
            if (d.get("checkpoint_sha256") != self.checkpoint()
                    or d.get("native_model_decision") is not True
                    or any(a.get(k) is not False for k in
                           ("truth", "evidence", "direct_repository_mutation", "autonomous_merge"))):
                raise ValueError("decision rejected")
            out("DEMIURGE DECISION |", d.get("decision_id", "UNKNOWN"),
                "|", d.get("status", "UNKNOWN"),
                "| candidate:", d.get("selected", {}).get("candidate_id", "UNKNOWN"),
                "| checkpoint-bound; no execution authority")
        except Exception:
            out("DEMIURGE DECISION HOLD | missing or not checkpoint-bound")
        try:
            k = self.source("key_attribution")
            counts = {}
            for row in k.get("attribution", []):
                label = row.get("class", "UNKNOWN")
                counts[label] = counts.get(label, 0) + 1
            out("DEMIURGE KEY ATTRIBUTION |", k.get("status", "UNKNOWN"),
                "|", ", ".join(f"{a}={b}" for a, b in sorted(counts.items())) or "UNKNOWN",
                "| historical attribution; not causal proof")
        except Exception:
            out("DEMIURGE KEY ATTRIBUTION UNKNOWN")
