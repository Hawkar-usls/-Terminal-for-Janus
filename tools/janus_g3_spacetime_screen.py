"""Verify public CHIME event-level products for two known CHIME/DSA controls."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.request import Request, urlopen

try:
    import h5py
except ImportError:
    subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                    "--only-binary=:all:", "h5py==3.12.1"], check=True, timeout=90)
    import h5py

root = "https://ws-cadc.canfar.net/vault/files/AstroDataCitationDOI/CISTI.CANFAR/25.0066/data"
checks = []
for name in ("FRB20230307C", "FRB20230814C"):
    for product, rel in (
        ("localization", f"localizations/data/{name}_localization.h5"),
        ("dynamic_spectrum", f"dynamic_spectra/data/{name}_stokesi_dynamic_spectrum.h5"),
    ):
        url = f"{root}/{rel}"
        result = {"event": name, "product": product, "url": url}
        try:
            digest = hashlib.sha256()
            with tempfile.TemporaryFile() as tmp:
                with urlopen(Request(url, headers={"User-Agent": "JANUS-COSMOS/1.0 public-research"}),
                             timeout=45) as response:
                    if response.status != 200:
                        raise ValueError(f"expected a full HTTP 200 response, got {response.status}")
                    size = 0
                    while chunk := response.read(1024 * 1024):
                        size += len(chunk)
                        if size > 64 * 1024 * 1024:
                            raise ValueError("asset exceeds the 64 MiB limit")
                        digest.update(chunk)
                        tmp.write(chunk)
                tmp.seek(0)
                if tmp.read(8) != bytes.fromhex("894844460d0a1a0a"):
                    raise ValueError("not a standard HDF5 file")
                tmp.seek(0)
                with h5py.File(tmp, "r") as h5:
                    fields = {}
                    def describe(path, obj):
                        if isinstance(obj, h5py.Dataset):
                            fields[path] = {"shape": list(obj.shape), "dtype": str(obj.dtype)}
                    h5.visititems(describe)
                    if not fields:
                        raise ValueError("no datasets found")
                result.update(status="VERIFIED", bytes=size, sha256=digest.hexdigest(), datasets=fields)
        except (OSError, ValueError, RuntimeError) as exc:
            result.update(status="UNVERIFIED", reason=str(exc))
        checks.append(result)
out = {
    "schema": "janus.spacetime.chime_event_products.v1",
    "archive": "https://doi.org/10.11570/25.0066",
    "known_controls": checks,
    "classification": "KNOWN_FRB_POSITIVE_CONTROLS_NOT_NEW_CANDIDATES",
    "limitations": ["Published catalog localization products and intensity spectra, not voltage/baseband.",
                    "This validates source availability and format, not updated sky agreement or joint exposure.",
                    "No ranking thresholds changed, and no artificial-origin inference."],
}
directory = Path("spacetime-output")
directory.mkdir(exist_ok=True)
(directory / "chime-event-products.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
print(json.dumps(out, indent=2), flush=True)
if any(row["status"] != "VERIFIED" for row in checks):
    raise SystemExit("One or more archive files could not be verified")
