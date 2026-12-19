"""Local Windows OAuth session. DPAPI current-user protection; no plaintext files.
Discovery only. Provider-wide quota/approved read tool contract not established."""
import argparse, ctypes, ctypes.wintypes as wt, json, os, sys, time, tempfile
from pathlib import Path
import urllib.parse
import ai_lounge_core as core

class Blob(ctypes.Structure):
    _fields_=[("cbData",wt.DWORD),("pbData",ctypes.POINTER(ctypes.c_ubyte))]
def dpapi(raw,protect):
    if os.name!="nt":raise core.Hold("WINDOWS_DPAPI_REQUIRED")
    if not raw or len(raw)>65536:raise core.Hold("VAULT_SIZE")
    arr=(ctypes.c_ubyte*len(raw)).from_buffer_copy(raw)
    source=Blob(len(raw),ctypes.cast(arr,ctypes.POINTER(ctypes.c_ubyte)));dest=Blob()
    lib=ctypes.WinDLL("crypt32",use_last_error=True)
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.LocalFree.argtypes=[ctypes.c_void_p];kernel.LocalFree.restype=ctypes.c_void_p
    fn=lib.CryptProtectData if protect else lib.CryptUnprotectData
    fn.argtypes=[ctypes.POINTER(Blob),ctypes.c_wchar_p if protect else ctypes.c_void_p,ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.c_void_p,wt.DWORD,ctypes.POINTER(Blob)]
    fn.restype=wt.BOOL
    if not fn(ctypes.byref(source),None,None,None,None,1,ctypes.byref(dest)):
        raise core.Hold("DPAPI_OPERATION_FAILED")
    try:return ctypes.string_at(dest.pbData,dest.cbData)
    finally:
        if dest.pbData:
            ctypes.memset(dest.pbData,0,dest.cbData);kernel.LocalFree(ctypes.cast(dest.pbData,ctypes.c_void_p))
        ctypes.memset(arr,0,len(raw))

def location():
    if os.name!="nt" or not os.environ.get("LOCALAPPDATA"):raise core.Hold("LOCAL_VAULT_REQUIRED")
    root=Path(os.environ["LOCALAPPDATA"])/"JANUS"/"ai-lounge-r21";root.mkdir(parents=True,exist_ok=True)
    return root

def atomic(path,data):
    fd,name=tempfile.mkstemp(dir=path.parent,prefix=".janus-")
    try:
        with os.fdopen(fd,"wb") as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name):os.unlink(name)

def normalize(bundle,old=None):
    token=bundle["token"];cid=bundle["client_id"]
    if not isinstance(cid,str) or not cid or len(cid)>1024:raise core.Hold("CLIENT_ID_INVALID")
    if not isinstance(token,dict) or str(token.get("token_type","")).lower()!="bearer":raise core.Hold("TOKEN_TYPE_INVALID")
    access=token.get("access_token");refresh=token.get("refresh_token",old.get("refresh_token") if old else None)
    if not isinstance(access,str) or not access or len(access)>16384 or any(c in access for c in "\r\n"):raise core.Hold("ACCESS_INVALID")
    if refresh is not None and (not isinstance(refresh,str) or not refresh or len(refresh)>16384):raise core.Hold("REFRESH_INVALID")
    ttl=token.get("expires_in")
    if type(ttl) is not int or not 0<ttl<=31536000:ttl=None
    return {"schema":"janus.lounge.dpapi.v1","resource":core.RESOURCE,"client_id":cid,"access_token":access,
            "refresh_token":refresh,"expires_at":int(time.time())+ttl if ttl else None}

def store(root,record):
    encrypted=dpapi(core.canonical(record),True)
    atomic(root/"session.dpapi",encrypted)
    assert read(root)==record
def read(root):
    path=root/"session.dpapi"
    if not path.is_file() or path.stat().st_size>65536:raise core.Hold("NO_LOCAL_SESSION")
    r=json.loads(dpapi(path.read_bytes(),False))
    if r.get("schema")!="janus.lounge.dpapi.v1" or r.get("resource")!=core.RESOURCE:raise core.Hold("VAULT_BINDING_INVALID")
    return r
def refresh(root,r):
    if not r.get("refresh_token"):raise core.Hold("REAUTHORIZATION_REQUIRED")
    _,o=core.metadata()
    form=urllib.parse.urlencode({"grant_type":"refresh_token","refresh_token":r["refresh_token"],
        "client_id":r["client_id"],"resource":core.RESOURCE}).encode()
    s,_,t=core.request(o["token_endpoint"],"POST",form,{"Content-Type":"application/x-www-form-urlencoded","Accept":"application/json"})
    if s!=200:raise core.Hold("REFRESH_HOLD_NO_RETRY")
    new=normalize({"client_id":r["client_id"],"token":t},r);store(root,new);return new

def main():
    p=argparse.ArgumentParser();p.add_argument("mode",choices=("authorize","discover","vault-check"));a=p.parse_args()
    try:
        root=location()
        # Serialize local session changes including refresh-token rotation; no automatic retry.
        import msvcrt
        with open(root/"session.lock","a+b") as lock:
            lock.seek(0,2)
            if lock.tell()==0:lock.write(b"0");lock.flush()
            lock.seek(0)
            try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:raise core.Hold("LOCAL_SESSION_BUSY") from None
            if a.mode=="vault-check":
                sample=b"non-secret DPAPI control";enc=dpapi(sample,True)
                report={"schema":"janus.lounge.vault.control.v1","dpapi_roundtrip":enc!=sample and dpapi(enc,False)==sample,"real_tokens_used":False}
            else:
                if a.mode=="authorize":
                    if (root/"session.dpapi").exists():raise core.Hold("SESSION_EXISTS_USE_DISCOVER")
                    r=normalize(core.login(persistent=True));store(root,r)
                else:
                    r=read(root)
                    if r["expires_at"] is None or r["expires_at"]<=time.time()+60:r=refresh(root,r)
                report=core.MCP(r["access_token"]).discover()
                report.update(oauth_authorized=True,encrypted_vault_readback=True,refresh_available=bool(r["refresh_token"]),
                              expiry_known=r["expires_at"] is not None,provider_wide_quota_verified=False,
                              data_calls_blocked=True,host="local Windows",active_cortex_write=False)
            report["receipt_sha256"]=core.digest(report)
            atomic(root/("vault-check.json" if a.mode=="vault-check" else "discovery-receipt.json"),core.canonical(report))
            # Only structural receipt; never print tokens, client id, identity or tool results.
            print(json.dumps({k:v for k,v in report.items() if k!="tools"},ensure_ascii=True),flush=True)
    except (core.Hold,OSError,ValueError,KeyError,TypeError) as e:
        print(json.dumps({"status":"HOLD","reason":str(e) if isinstance(e,core.Hold) else "LOCAL_SESSION_ERROR"}),flush=True);raise SystemExit(2)
if __name__=="__main__":main()
