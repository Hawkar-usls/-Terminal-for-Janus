"""Cloud resource admission pilot. No Windows DPAPI, model calls, purchases or writes.
Public catalog GETs only; optional authenticated discovery is separately consented.
Raw account responses and credentials are never included in public receipts.
"""
import argparse, hashlib, json, os, sys, time, unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"mcp_native"))
import ai_lounge_core as core

CATALOGS = (
 "https://ai.lounge.ai/perks/category/infra",
 "https://ai.lounge.ai/perks/category/models-and-apis",
 "https://ai.lounge.ai/free/credits",
)
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def admission(record, now=None):
    """Admit only metadata for review; never authorize provider spending."""
    now=now or datetime.now(timezone.utc)
    if not isinstance(record,dict): return "HOLD_INVALID"
    if record.get("paid_fallback") is not False or record.get("zero_spend_enforced") is not True:
        return "HOLD_BILLING"
    if record.get("eligible") is not True: return "HOLD_ELIGIBILITY"
    for k in ("free_remaining","requested_units"):
        if type(record.get(k)) is not int: return "HOLD_BALANCE"
    if not 0 < record["requested_units"] <= record["free_remaining"]: return "HOLD_BALANCE"
    try:
        observed=datetime.fromisoformat(record["observed_utc"])
        if observed.tzinfo is None or not timedelta(0)<=now-observed<=timedelta(minutes=15): return "HOLD_STALE"
    except (KeyError,TypeError,ValueError): return "HOLD_STALE"
    return "REVIEW_ONLY"

def observe(url):
    if url not in CATALOGS: raise ValueError("URL_DENIED")
    try:
        with build_opener(NoRedirect()).open(Request(url,headers={"User-Agent":"JANUS public catalog verification"}),timeout=15) as r:
            raw=r.read(2_000_001)
            if r.status!=200 or len(raw)>2_000_000: return {"source":url,"status":"HOLD_RESPONSE"}
            return {"source":url,"status":"OBSERVED_HTTP","http":r.status,"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw)}
    except HTTPError as e:
        return {"source":url,"status":"HOLD_HTTP","http":e.code}
    except URLError as e:
        return {"source":url,"status":"HOLD_TRANSPORT","error_type":type(e.reason).__name__}
    except (TimeoutError,OSError) as e:
        return {"source":url,"status":"HOLD_TRANSPORT","error_type":type(e).__name__}

def report(auth=False):
    observations=[observe(url) for url in CATALOGS]
    result={"schema":"janus.resource.cloud.r2.v1","observed_utc":datetime.now(timezone.utc).isoformat(),
        "runner":os.getenv("RUNNER_OS","unknown"),"observations":observations,
        "mcp":{"status":"HOLD_NO_AUTHORIZATION"},"account_entitlements":None,
        "compute_authorized":False,"provider_compute_calls":0,"paid_calls":0,
        "training_admitted":False,"gs_delta":None,"independent_snap":False,
        "routes":{"ROWAN":"REVIEW_CANDIDATES","NIMB":"PRESERVE_OBSERVATION_HASHES","AUTODIDACT":"HOLD_VERIFICATION","RUBICON":"REVIEW_ONLY"}}
    if auth:
        token=os.getenv("AI_LOUNGE_ACCESS_TOKEN")
        if token:
            try:
                d=core.MCP(token).discover()
                result["mcp"]={"status":"DISCOVERY_OBSERVED","tool_count":d["tool_count"],"catalog_sha256":d["catalog_sha256"],"data_calls":0}
            except (core.Hold,ValueError,TypeError,KeyError,OSError):
                result["mcp"]={"status":"HOLD_AUTH_OR_PROTOCOL"}
        else: result["mcp"]={"status":"HOLD_SECRET_MISSING"}
    result["receipt_sha256"]=core.digest(result)
    return result

class Controls(unittest.TestCase):
    def test_missing(self): self.assertEqual(admission({}),"HOLD_BILLING")
    def test_reject_paid(self): self.assertEqual(admission({"paid_fallback":True,"zero_spend_enforced":True}),"HOLD_BILLING")
    def test_controls(self):
        now=datetime.now(timezone.utc)
        valid={"paid_fallback":False,"zero_spend_enforced":True,"eligible":True,"free_remaining":10,"requested_units":1,"observed_utc":now.isoformat()}
        self.assertEqual(admission(valid,now),"REVIEW_ONLY")
        for k,v in (("free_remaining",None),("requested_units",11),("requested_units",True),("eligible",False),("zero_spend_enforced",False),("observed_utc",(now-timedelta(hours=1)).isoformat()),("observed_utc",(now+timedelta(minutes=1)).isoformat())):
            self.assertTrue(admission({**valid,k:v},now).startswith("HOLD"))
    def test_no_arbitrary_url(self):
        with self.assertRaises(ValueError): observe("https://example.com")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=["test","probe","auth-discovery"])
    p.add_argument("--out",default="resource-receipt.json")
    a=p.parse_args()
    if a.mode=="test":
        unittest.main(argv=[sys.argv[0]])
    else:
        result=report(a.mode=="auth-discovery")
        Path(a.out).write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
        print(json.dumps(result,indent=2))
