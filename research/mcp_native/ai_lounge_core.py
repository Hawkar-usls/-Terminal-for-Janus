"""JANUS MCP CORE R2.0: independent AI Lounge transport and interactive OAuth.
Only metadata, initialize, initialized and tools/list. No tool execution, LLM, payment,
refresh or persistent tokens. Explicit user consent is required for login.
"""
import argparse, base64, hashlib, http.server, json, secrets, ssl, time
import urllib.request, urllib.parse, urllib.error, webbrowser
from pathlib import Path

ORIGIN="https://mcp.lounge.ai"
RESOURCE=ORIGIN+"/mcp"
VERSION="2025-11-25"
MAX_BYTES=2_000_000
SUPPORTED={"2025-11-25","2025-06-18"}
REDIRECT="http://127.0.0.1:8765/callback"
ALLOWED_METHODS={"initialize","notifications/initialized","tools/list"}

class Hold(Exception):pass
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):return None
OPENER=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))

def trusted(url):
    p=urllib.parse.urlsplit(url)
    if p.scheme!="https" or p.netloc!="mcp.lounge.ai" or p.fragment or p.username or p.password or not p.path.startswith("/"):
        raise Hold("UNTRUSTED_ENDPOINT")
    return url

def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
def digest(x):return hashlib.sha256(canonical(x)).hexdigest()
def b64(x):return base64.urlsafe_b64encode(x).decode().rstrip("=")
def pkce():
    verifier=b64(secrets.token_bytes(48))
    return verifier,b64(hashlib.sha256(verifier.encode()).digest())

def response_body(r,request_id):
    if "text/event-stream" not in r.headers.get("Content-Type","").lower():
        b=r.read(MAX_BYTES+1)
        if len(b)>MAX_BYTES:raise Hold("RESPONSE_LIMIT")
        return json.loads(b) if b else None
    used=0;lines=[];started=time.monotonic()
    while time.monotonic()-started<25:
        b=r.readline(MAX_BYTES-used+1)
        used+=len(b)
        if used>MAX_BYTES:raise Hold("RESPONSE_LIMIT")
        if not b:break
        if b.startswith(b"data:"):lines.append(b[5:].strip())
        elif not b.strip() and lines:
            msg=json.loads(b"\n".join(lines));lines=[]
            if isinstance(msg,dict) and msg.get("id")==request_id:return msg
    raise Hold("SSE_RESPONSE_MISSING")

def request(url,method="GET",data=None,headers=None,request_id=None):
    req=urllib.request.Request(trusted(url),data=data,headers=headers or {},method=method)
    try:
        with OPENER.open(req,timeout=15) as r:
            return r.status,dict((k.lower(),v) for k,v in r.headers.items()),response_body(r,request_id)
    except urllib.error.HTTPError as e:
        # Do not print remote error bodies, tokens, or challenges.
        return e.code,{k.lower():v for k,v in e.headers.items()},None
    except (urllib.error.URLError,TimeoutError,OSError,ValueError):
        raise Hold("TRANSPORT_OR_RESPONSE_HOLD") from None

def metadata():
    ps,_,p=request(ORIGIN+"/.well-known/oauth-protected-resource")
    os_,_,o=request(ORIGIN+"/.well-known/oauth-authorization-server")
    if ps!=200 or os_!=200 or not isinstance(p,dict) or not isinstance(o,dict):
        raise Hold("METADATA_UNAVAILABLE")
    if p.get("resource")!=RESOURCE or p.get("authorization_servers") not in ([ORIGIN],[ORIGIN+"/"]):
        raise Hold("RESOURCE_OR_ISSUER_MISMATCH")
    if o.get("issuer") not in (ORIGIN,ORIGIN+"/"):
        raise Hold("ISSUER_MISMATCH")
    for k in ("authorization_endpoint","token_endpoint","registration_endpoint"):
        if not isinstance(o.get(k),str):raise Hold("OAUTH_ENDPOINT_MISSING")
        trusted(o[k])
    if "S256" not in o.get("code_challenge_methods_supported",[]):raise Hold("PKCE_S256_UNCONFIRMED")
    return p,o

def probe():
    data=canonical({"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":VERSION,"capabilities":{},"clientInfo":{"name":"JANUS MCP CORE","version":"2.0"}}})
    status,h,_=request(RESOURCE,"POST",data,{"Content-Type":"application/json","Accept":"application/json, text/event-stream"},1)
    result={"schema":"janus.mcp.lounge.probe.v1","resource":RESOURCE,"initialize_http":status,
            "bearer_challenge":h.get("www-authenticate","").lower().startswith("bearer"),
            "authenticated":False,"data_calls":0,"llm_calls":0,"paid_provider_calls":0}
    try:
        p,o=metadata()
        result.update(metadata_verified=True,issuer=o["issuer"],pkce_s256=True,dynamic_registration=True)
    except Hold as e:result.update(metadata_verified=False,metadata_hold=str(e))
    result["live_transport_gate"]="PASS" if status==401 and result["bearer_challenge"] and result["metadata_verified"] else "HOLD"
    return result

def login(persistent=False):
    # Registration only on explicit local login; no CI registration or stored secrets.
    _,o=metadata()
    status,_,client=request(o["registration_endpoint"],"POST",canonical({
        "client_name":"JANUS MCP CORE local","redirect_uris":[REDIRECT],
        "grant_types":["authorization_code","refresh_token"] if persistent else ["authorization_code"],"response_types":["code"],
        "token_endpoint_auth_method":"none"
    }),{"Content-Type":"application/json","Accept":"application/json"})
    if status not in (200,201) or not isinstance(client,dict) or not isinstance(client.get("client_id"),str) or client.get("client_secret"):
        raise Hold("PUBLIC_CLIENT_REGISTRATION_HOLD")
    verifier,challenge=pkce();state=secrets.token_urlsafe(32);received={}
    class Callback(http.server.BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            p=urllib.parse.urlsplit(self.path);q=urllib.parse.parse_qs(p.query)
            valid=(p.path=="/callback" and q.get("state")==[state] and len(q.get("code",[]))==1 and bool(q["code"][0]) and "error" not in q and q.get("iss",[o["issuer"]])==[o["issuer"]])
            if valid and not received:received["code"]=q["code"][0]
            self.send_response(200 if valid else 400);self.send_header("Content-Type","text/plain; charset=utf-8");self.send_header("Cache-Control","no-store");self.send_header("Referrer-Policy","no-referrer")
            self.end_headers();self.wfile.write(b"JANUS callback received. Return to terminal." if valid else b"Authorization not accepted.")
    with http.server.HTTPServer(("127.0.0.1",8765),Callback) as server:
        query=urllib.parse.urlencode({"response_type":"code","client_id":client["client_id"],
            "redirect_uri":REDIRECT,"code_challenge":challenge,"code_challenge_method":"S256",
            "state":state,"resource":RESOURCE,"scope":"email profile offline_access" if persistent else "email profile"})
        print("Open AI Lounge consent in your browser. Do not share the authorization code.")
        url=o["authorization_endpoint"]+("&" if "?" in o["authorization_endpoint"] else "?")+query
        if not webbrowser.open(url):raise Hold("BROWSER_OPEN_HOLD")
        server.timeout=1;deadline=time.monotonic()+180
        while not received and time.monotonic()<deadline:server.handle_request()
    if not received:raise Hold("USER_CONSENT_TIMEOUT")
    form=urllib.parse.urlencode({"grant_type":"authorization_code","code":received["code"],
        "redirect_uri":REDIRECT,"client_id":client["client_id"],"code_verifier":verifier,"resource":RESOURCE}).encode()
    s,_,token=request(o["token_endpoint"],"POST",form,{"Content-Type":"application/x-www-form-urlencoded","Accept":"application/json"})
    if s!=200 or not isinstance(token,dict) or token.get("token_type","").lower()!="bearer" or not isinstance(token.get("access_token"),str) or not token["access_token"]:
        raise Hold("TOKEN_EXCHANGE_HOLD")
    if persistent:return {"client_id":client["client_id"],"token":token}
    return token["access_token"]

class MCP:
    def __init__(self,token):
        if not isinstance(token,str) or not token or any(c in token for c in "\r\n"):raise Hold("TOKEN_INVALID")
        self.token=token;self.session=None;self.version=None;self.seq=0;self.calls=0
    def rpc(self,method,params=None):
        if method not in ALLOWED_METHODS:raise Hold("METHOD_DENIED")
        if self.calls>=8:raise Hold("DISCOVERY_BUDGET_EXHAUSTED")
        if method!="initialize" and self.version not in SUPPORTED:raise Hold("SESSION_NOT_INITIALIZED")
        self.calls+=1;self.seq+=1;notify=method=="notifications/initialized"
        body={"jsonrpc":"2.0","method":method}
        if not notify:body["id"]=self.seq
        if params is not None:body["params"]=params
        h={"Authorization":"Bearer "+self.token,"Content-Type":"application/json","Accept":"application/json, text/event-stream"}
        if self.session:h["Mcp-Session-Id"]=self.session
        if self.version:h["MCP-Protocol-Version"]=self.version
        s,r,p=request(RESOURCE,"POST",canonical(body),h,None if notify else self.seq)
        if notify:
            if s!=202:raise Hold("NOTIFICATION_HOLD")
            return None
        if s!=200 or not isinstance(p,dict) or p.get("jsonrpc")!="2.0" or p.get("id")!=self.seq or "error" in p or not isinstance(p.get("result"),dict):
            raise Hold("RPC_RESPONSE_HOLD")
        if method=="initialize":
            self.version=p["result"].get("protocolVersion")
            if self.version not in SUPPORTED:raise Hold("PROTOCOL_VERSION_HOLD")
            self.session=r.get("mcp-session-id")
            if self.session and (len(self.session)>512 or any(ord(c)<33 or ord(c)>126 for c in self.session)):raise Hold("SESSION_INVALID")
        return p["result"]
    def discover(self):
        self.rpc("initialize",{"protocolVersion":VERSION,"capabilities":{},"clientInfo":{"name":"JANUS MCP CORE","version":"2.0"}})
        self.rpc("notifications/initialized")
        tools=[];seen=set();cursors=set();params={}
        for _ in range(6):
            page=self.rpc("tools/list",params)
            if not isinstance(page.get("tools"),list):raise Hold("TOOLS_SCHEMA_HOLD")
            for t in page["tools"]:
                n=t.get("name") if isinstance(t,dict) else None
                if not isinstance(n,str) or not n or n in seen or len(tools)>=256 or not isinstance(t.get("inputSchema"),dict):raise Hold("TOOLS_SCHEMA_HOLD")
                seen.add(n);tools.append({"name":n,"input_schema_sha256":digest(t["inputSchema"]),
                   "read_only_hint":t.get("annotations",{}).get("readOnlyHint") is True if isinstance(t.get("annotations",{}),dict) else False})
            cursor=page.get("nextCursor")
            if not cursor:break
            if not isinstance(cursor,str) or cursor in cursors or len(cursor)>2048:raise Hold("CURSOR_HOLD")
            cursors.add(cursor);params={"cursor":cursor}
        else:raise Hold("PAGINATION_LIMIT")
        return {"schema":"janus.mcp.lounge.discovery.v1","resource":RESOURCE,"protocol":self.version,
                "tool_count":len(tools),"tools":tools,"catalog_sha256":digest(tools),"http_calls":self.calls,
                "data_calls":0,"llm_calls":0,"paid_provider_calls":0,"tool_execution_enabled":False}
def main():
    p=argparse.ArgumentParser();p.add_argument("mode",choices=("probe","discover"));a=p.parse_args()
    try:
        report=probe() if a.mode=="probe" else MCP(login()).discover()
        report["receipt_sha256"]=digest(report)
        print(json.dumps(report,ensure_ascii=False,indent=2))
    except Hold as e:
        print(json.dumps({"status":"HOLD","reason":str(e)}));raise SystemExit(2)
if __name__=="__main__":main()
