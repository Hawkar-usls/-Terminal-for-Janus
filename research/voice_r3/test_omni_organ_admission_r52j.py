"""Unit contract controls, not an independent neural exam."""
import copy
import unittest
from omni_organ_admission_r52j import recovery_gate, experience_partition


def fixture():
    return dict(schema="janus.omni.r52i.native_functional_recovery.v1",
                run_id="47307907571", prior_experience_verified=True,
                home_ledger_verified=True, all_adapters_unchanged=True,
                exam_replays_r52h=True, native_execution_verified=True,
                native_retrieval_verified=True, home_boot={"ready": True},
                native_home_admission=False, production_promoted=False,
                neural_training=False, authority_delta=0,
                native_execution=[dict(integrity=True, returncode=0,
                    status="VERIFIED_SOURCE_POINTERS_ONLY", citations=5,
                    home_authorized_dispatch=False,
                    code_ref="d5bd8cee4ea8352648a536be0a5b095bff942aa2",
                    state_ref="6f2b71d6073d41264155c1911f29ecb770611948")])


class GateTests(unittest.TestCase):
    def test_valid_shape_only(self):
        d = recovery_gate(fixture(), artifact_provenance_verified=True)
        self.assertTrue(d.eligible_for_fresh_exam)
        self.assertFalse(d.production_admission)
        self.assertEqual(d.novel_experience, 0)

    def test_unverified_artifact(self):
        self.assertFalse(recovery_gate(fixture()).eligible_for_fresh_exam)

    def test_missing_report(self):
        self.assertFalse(recovery_gate(None, artifact_provenance_verified=True).eligible_for_fresh_exam)

    def test_mutations(self):
        for key, value in [
            ("run_id", "wrong"), ("schema", "wrong"),
            ("native_retrieval_verified", False), ("home_ledger_verified", False),
            ("home_boot", {"ready": False}), ("authority_delta", True),
            ("authority_delta", 1), ("production_promoted", True),
            ("neural_training", True), ("native_home_admission", True),
            ("native_execution", []), ("native_execution", [None])]:
            with self.subTest(key=key, value=value):
                r = fixture()
                r[key] = value
                self.assertFalse(recovery_gate(r, artifact_provenance_verified=True).eligible_for_fresh_exam)

    def test_native_mutations(self):
        for key, value in [("integrity", False), ("returncode", False),
                           ("returncode", 1), ("citations", 0), ("citations", True),
                           ("status", "NO_MATCH"), ("code_ref", "drift"),
                           ("state_ref", "drift"), ("home_authorized_dispatch", True)]:
            with self.subTest(key=key, value=value):
                r = fixture()
                r["native_execution"][0][key] = value
                self.assertFalse(recovery_gate(r, artifact_provenance_verified=True).eligible_for_fresh_exam)

    def test_experience_partition(self):
        fresh = dict(semantic_group_id="fresh", provenance_verified=True,
                     replay=False, semantic_disjointness_verified=True)
        rows = [fresh, copy.deepcopy(fresh), dict(fresh, semantic_group_id="old"),
                dict(fresh, semantic_group_id="replayed", replay=True),
                dict(fresh, semantic_group_id="unverified", provenance_verified=False),
                dict(fresh, semantic_group_id="overlap", semantic_disjointness_verified=False),
                dict(fresh, semantic_group_id="unspecified", replay=None), None]
        result = experience_partition(["old"], rows)
        self.assertEqual({k: len(v) for k,v in result.items()},
                         {"novel": 1, "replay": 3, "hold": 4})


if __name__ == "__main__":
    unittest.main()
