#!/usr/bin/env python3
"""Acquire source FITS cutouts from the AllWISE Atlas and verify WCS coverage."""
import hashlib, io, json, re, sys
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
from astropy.io import ascii, fits
from astropy.wcs import WCS
import numpy as np

BASE = "https://irsa.ipac.caltech.edu/ibe"
TABLE = "wise/allwise/p3am_cdd"
doc = json.loads(Path(sys.argv[1]).read_text())
out = Path(sys.argv[2])
out.mkdir(exist_ok=True, parents=True)
def download(url, limit):
    with urlopen(url, timeout=12) as r:
        b = r.read(limit+1)
    if not b or len(b)>limit:
        raise ValueError("invalid source byte count")
    return b
def digest(b):
    return hashlib.sha256(b).hexdigest()
report = []
for t in doc["targets"]:
    obj = t["gaia_dr3_direct"]
    ra, dec = obj["ra_deg"],obj["dec_deg"]
    pos = f"{ra:.9f},{dec:.9f}"
    query = BASE + "/search/" + TABLE + "?" + urlencode({"POS":pos})
    try:
        meta = download(query, 1000000)
        (out/(t["label"]+"-atlas-metadata.tbl")).write_bytes(meta)
        tab = ascii.read(meta.decode().splitlines(),format="ipac",guess=False)
    except Exception as ex:
        report.append({"target":t["label"],"query":query,"status":"METADATA_NOT_ACQUIRED","error":str(ex)})
        continue
    names = {x.lower():x for x in tab.colnames}
    for band in (3,4):
        record={"target":t["label"],"band":band,"query":query,"metadata_sha256":digest(meta)}
        try:
            choices = sorted({str(r[names["coadd_id"]]).strip() for r in tab if int(r[names["band"]])==band})
            c = next(c for c in choices if re.fullmatch(r"[0-9]{4}[pm][0-9]{3}_[a-z0-9]+",c))
            url = f"{BASE}/data/{TABLE}/{c[:2]}/{c[:4]}/{c}/{c}-w{band}-int-3.fits"
            cutout = url + "?" + urlencode({"center":pos,"size":"80pix"})
            record.update({"cutout_url":cutout,"atlas_url":url,"coadd_id":c})
            b=download(cutout,2000000)
            with fits.open(io.BytesIO(b)) as h:
                data=np.asarray(h[0].data)
                w=WCS(h[0].header).celestial
                x,y=w.all_world2pix([[ra,dec]],0)[0]
                assert data.ndim==2 and np.isfinite(data).any()
                assert 0<=x<data.shape[1] and 0<=y<data.shape[0]
                name=f"{t['label']}-W{band}.fits"
                (out/name).write_bytes(b)
                record.update({"status":"FITS_WCS_PASS","file":name,"sha256":digest(b),"bytes":len(b),
                               "shape":list(data.shape),"gaia_x_y_pixel_zero_based":[float(x),float(y)]})
        except Exception as ex:
            record.update({"status":"CUTOUT_NOT_VERIFIED","error":str(ex)})
        report.append(record)
(out/"atlas-receipt.json").write_text(json.dumps(report,indent=2)+"\n")
print("JANUS_ATLAS_RESULT "+json.dumps(report),flush=True)
