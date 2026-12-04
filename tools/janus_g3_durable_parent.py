#!/usr/bin/env python3
"""Save the exact previously trained research parent, never promote a model."""
import argparse,hashlib,json,zipfile
from pathlib import Path
ZIP="880686f57303e4d6589f8285dd522603718907e22f28113df67e0f24f9155f76"
SHA="55382c144fea189c84725022caf85d09b7ec8f80938dfc5a58bb6e625734389d"
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument("--archive",type=Path,required=True);p.add_argument("--root",type=Path,required=True);a=p.parse_args()
    assert a.archive.stat().st_size<10_000_000 and sha(a.archive.read_bytes())==ZIP
    target=a.root/SHA;target.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(a.archive) as z:
        def read(s,cap):
            ns=[n for n in z.namelist() if n==s or n.endswith("/"+s)]
            assert len(ns)==1 and z.getinfo(ns[0]).file_size<=cap
            return z.read(ns[0])
        weight=read("adapter/adapter_model.safetensors",8_000_000);assert sha(weight)==SHA
        config=read("adapter/adapter_config.json",100_000)
        cfg=json.loads(config);assert cfg["base_model_name_or_path"]=="Qwen/Qwen2.5-1.5B-Instruct" and cfg["peft_type"]=="LORA"
        report=json.loads(read("report.json",1_000_000));assert report["adapter_file_sha256"]==SHA and report["base_revision"]=="989aa7980e4cf806f80c7fef2b1adb7bc71aa306" and report["production_admission"] is False
        files={"adapter_model.safetensors":weight,"adapter_config.json":config,"BASE_LICENSE":read("BASE_LICENSE",100_000),
            "MODEL_CARD.md":read("MODEL_CARD.md",100_000)}
    receipt={"schema":"janus.g3.durable_research_parent.v1","source_run":47368875543,"artifact":15858377141,"archive_sha256":ZIP,
        "adapter_sha256":SHA,"base_revision":report["base_revision"],"source_transfer_gate":report["candidate_gate"],
        "files":{n:sha(b) for n,b in files.items()},"production_admission":False,"authority_delta":0}
    files["lineage.json"]=(json.dumps(receipt,sort_keys=True,indent=2)+"\n").encode()
    for n,b in files.items():
        f=target/n
        if f.exists():assert f.read_bytes()==b
        else:f.write_bytes(b)
    print("JANUS_G3_DURABLE_PARENT "+json.dumps(receipt,sort_keys=True),flush=True)
if __name__=="__main__":main()
