import copy,unittest
from janus_autodidact_method_memory import *
def item():
    return {"source":{"blob":"a"*40},"run":"1","scope":"test","method":"A","skill":"X","model_family":"tiny","parent":None,"candidate":None,"measurements":{},"cost":costs(gradient_evaluations=4),"decision":"HOLD"}
class TestMemory(unittest.TestCase):
    def test_chain(self):
        r,ok=append([],item());self.assertTrue(ok);self.assertEqual(verify_chain(r),r[0]["event_sha256"])
    def test_replay(self):
        r,_=append([],item());r2,ok=append(r,item());self.assertFalse(ok);self.assertEqual(r,r2)
    def test_conflict(self):
        r,_=append([],item());x=item();x["measurements"]={"fake":1}
        with self.assertRaises(ValueError):append(r,x)
    def test_tamper(self):
        r,_=append([],item());r[0]["measurements"]["fake"]=1
        with self.assertRaises(ValueError):verify_chain(r)
    def test_reorder(self):
        r,_=append([],item());x=item();x["run"]="2";r,_=append(r,x)
        with self.assertRaises(ValueError):verify_chain(r[::-1])
    def test_bad_cost(self):
        x=item();x["cost"]["cpu_seconds"]=-1
        with self.assertRaises(ValueError):append([],x)
    def test_authority(self):
        x=item();x["decision"]="PRODUCTION"
        with self.assertRaises(ValueError):append([],x)
    def test_invalid_score(self):
        with self.assertRaises(ValueError):validate_score({"correct":4,"total":3})
    def test_mismatch(self):
        with self.assertRaises(ValueError):paired_metrics({"a":{"correct":1,"total":2}},{"a":{"correct":1,"total":3}})
    def test_class_mismatch(self):
        with self.assertRaises(ValueError):paired_metrics({"a":{"correct":1,"total":2}},{"b":{"correct":1,"total":2}})
    def test_null(self):
        r,_=append([],item());s=summary(r);self.assertIsNone(s["amortization"]["net_cpu_seconds"]);self.assertFalse(s["production_admission"])
    def test_no_cross_model_pool(self):
        r,_=append([],item());x=item();x["run"]="2";x["model_family"]="other";r,_=append(r,x);self.assertEqual(len(summary(r)["scopes"]),2)
    def test_duplicate_json(self):
        with self.assertRaises(ValueError):strict('{"a":1,"a":2}')
if __name__=="__main__":unittest.main()
