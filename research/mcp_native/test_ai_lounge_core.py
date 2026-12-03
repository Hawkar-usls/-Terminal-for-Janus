import unittest, json, hashlib, io
from unittest.mock import patch
import ai_lounge_core as m

class CoreTests(unittest.TestCase):
    def test_origin(self):
        self.assertEqual(m.trusted(m.RESOURCE),m.RESOURCE)
        for url in ("http://mcp.lounge.ai/mcp","https://mcp.lounge.ai.evil.invalid/mcp",
                    "https://mcp.lounge.ai@evil.invalid/mcp","https://mcp.lounge.ai:443/mcp"):
            with self.assertRaises(m.Hold):m.trusted(url)
    def test_pkce(self):
        v,c=m.pkce()
        self.assertGreaterEqual(len(v),43)
        self.assertEqual(c,m.b64(hashlib.sha256(v.encode()).digest()))
    def test_call_blocked_before_network(self):
        with patch.object(m,"request") as req:
            with self.assertRaisesRegex(m.Hold,"METHOD_DENIED"):m.MCP("local-test").rpc("tools/call")
            req.assert_not_called()
    def test_session_gate(self):
        with patch.object(m,"request") as req:
            with self.assertRaisesRegex(m.Hold,"SESSION_NOT_INITIALIZED"):m.MCP("local-test").rpc("tools/list")
            req.assert_not_called()
    def test_budget(self):
        c=m.MCP("local-test");c.calls=8
        with patch.object(m,"request") as req:
            with self.assertRaisesRegex(m.Hold,"BUDGET"):c.rpc("initialize")
            req.assert_not_called()
    def test_discovery_and_pagination(self):
        def reply(i,result,header={}):return 200,header,{"jsonrpc":"2.0","id":i,"result":result}
        responses=[reply(1,{"protocolVersion":m.VERSION},{"mcp-session-id":"test-session"}),(202,{},None),
                   reply(3,{"tools":[{"name":"read_candidate","inputSchema":{"type":"object"},"annotations":{"readOnlyHint":True}}],"nextCursor":"p2"}),
                   reply(4,{"tools":[{"name":"write_candidate","inputSchema":{}}]})]
        with patch.object(m,"request",side_effect=responses) as req:
            r=m.MCP("local-test").discover()
            self.assertEqual(r["tool_count"],2);self.assertFalse(r["tool_execution_enabled"])
            self.assertEqual(r["llm_calls"],0)
            self.assertEqual(req.call_args_list[2].args[3]["Mcp-Session-Id"],"test-session")
            self.assertEqual(json.loads(req.call_args_list[3].args[2])["params"],{"cursor":"p2"})
    def test_protocol_hold(self):
        with patch.object(m,"request",return_value=(200,{},{"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"unknown"}})):
            with self.assertRaisesRegex(m.Hold,"PROTOCOL_VERSION"):m.MCP("local-test").discover()
    def test_wrong_id(self):
        with patch.object(m,"request",return_value=(200,{},{"jsonrpc":"2.0","id":999,"result":{}})):
            with self.assertRaisesRegex(m.Hold,"RPC_RESPONSE"):m.MCP("local-test").discover()
    def test_sse(self):
        r=io.BytesIO(b'data: {"jsonrpc":"2.0","id":1,"result":{}}\n\n');r.headers={"Content-Type":"text/event-stream"}
        self.assertEqual(m.response_body(r,1)["id"],1)
    def test_metadata_rejects_untrusted_issuer(self):
        with patch.object(m,"request",side_effect=[(200,{},{"resource":m.RESOURCE,"authorization_servers":["https://evil.invalid"]}),(200,{},{"issuer":m.ORIGIN})]):
            with self.assertRaisesRegex(m.Hold,"RESOURCE_OR_ISSUER"):m.metadata()
    def test_metadata_positive_fixture(self):
        with patch.object(m,"request",side_effect=[(200,{},{"resource":m.RESOURCE,"authorization_servers":[m.ORIGIN]}),(200,{},{"issuer":m.ORIGIN,"authorization_endpoint":m.ORIGIN+"/authorize","token_endpoint":m.ORIGIN+"/token","registration_endpoint":m.ORIGIN+"/register","code_challenge_methods_supported":["S256"]})]):
            self.assertEqual(m.metadata()[1]["issuer"],m.ORIGIN)
    def test_probe_unauthenticated_fixture(self):
        with patch.object(m,"request",side_effect=[(401,{"www-authenticate":"Bearer resource_metadata=x"},None),(200,{},{"resource":m.RESOURCE,"authorization_servers":[m.ORIGIN]}),(200,{},{"issuer":m.ORIGIN,"authorization_endpoint":m.ORIGIN+"/authorize","token_endpoint":m.ORIGIN+"/token","registration_endpoint":m.ORIGIN+"/register","code_challenge_methods_supported":["S256"]})]):
            self.assertEqual(m.probe()["live_transport_gate"],"PASS")
if __name__=="__main__":unittest.main(verbosity=2)
