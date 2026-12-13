"""Known CHIME/DSA controls: test published positions against all contour lobes."""
import hashlib
import math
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
# Known positives only, never used to tune the blind filter.
cases = [
    ("FRB20230814C", "FRB20230814B", (330.7468870998838, 73.0446497681323),
     (15*(22+23/60+53.94/3600), 73+1/60+33.26/3600),
     "56cc30ac1f91e758aa9ca9f8eca874d5b0b234b84c2f3c6c4a320e751c59eedd"),
]

def wrap(ra):
    return (ra + 180) % 360 - 180

def membership(poly, query):
    # Continuous RA unwrapping along the polygon before selecting the test meridian.
    x = [wrap(poly[0][0]-query[0])]
    for i in range(1, len(poly)):
        x.append(x[-1] + wrap(poly[i][0]-poly[i-1][0]))
    shift = round(sum(x) / len(x) / 360) * 360
    p = [(u-shift, row[1]-query[1]) for u, row in zip(x, poly)]
    if max(u for u,v in p)-min(u for u,v in p) >= 180:
        raise ValueError("invalid local contour extent")
    inside = False
    for (x0,y0),(x1,y1) in zip(p, p[1:]+p[:1]):
        if abs(x0*y1-y0*x1) < 1e-11 and min(x0,x1)-1e-8 <= 0 <= max(x0,x1)+1e-8 and min(y0,y1)-1e-8 <= 0 <= max(y0,y1)+1e-8:
            return "BOUNDARY"
        if (y0>0)!=(y1>0) and x0+(x1-x0)*(-y0)/(y1-y0)>0:
            inside=not inside
    return "INSIDE" if inside else "OUTSIDE"

assert membership([(359,70),(1,70),(1,72),(359,72)],(0,71))=="INSIDE"
assert membership([(359,70),(1,70),(1,72),(359,72)],(180,71))=="OUTSIDE"
assert membership([(359,70),(1,70),(1,72),(359,72)],(0,70))=="BOUNDARY"

def transform(raw, swapped, scale):
    a,b=raw
    if swapped:
        a,b=b,a
    out=[(float(x)*scale,float(y)*scale) for x,y in zip(a,b)]
    if len(out)<3 or any(not math.isfinite(x) or not math.isfinite(y) or not -360<=x<=360 or not -90<=y<=90 for x,y in out):
        raise ValueError("not valid equatorial coordinates")
    return out

try:
    import healpy as hp
except ImportError:
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                        "--only-binary=:all:", "healpy==1.19.0"], check=True, timeout=90)
        import healpy as hp
    except (ImportError, subprocess.SubprocessError):
        hp = None

results=[]
for chime,dsa,centre,query,want in cases:
    url=f"{root}/localizations/data/{chime}_localization.h5"
    with urlopen(Request(url, headers={"User-Agent": "JANUS-COSMOS/1.0 public-research"}), timeout=45) as resp:
        raw=resp.read(16*1024*1024+1)
    assert len(raw)<=16*1024*1024 and hashlib.sha256(raw).hexdigest()==want
    with tempfile.TemporaryFile() as tmp:
        tmp.write(raw)
        tmp.seek(0)
        with h5py.File(tmp, "r") as h:
            contours = {level: {name: ds[:].tolist() for name,ds in grp.items()
                                if ds.ndim==2 and ds.shape[0]==2}
                        for level,grp in h["contours"].items()}
            attrs={path:{key:str(val)[:500] for key,val in h[path].attrs.items()}
                   for path in ("/","contours","contours/50/A","healpix","projection")}
            grid_meta = h["healpix"].attrs
            nside = int(grid_meta["nside"])
            ordering = str(grid_meta["ordering"]).strip("b'").lower()
            cl_field = h["healpix/CL"][:]
            pix_field = h["healpix/ipix"][:]
    assert attrs["/"]["frame"].strip("b'").upper()=="ICRS"
    assert attrs["/"]["units"].strip("b'").lower()=="degrees"
    assert "(R.A., Dec.)" in attrs["contours"]["comments"]
    assert set(contours)=={"50","68","90","95"} and all(contours.values())
    ref={level:{n:transform(coords,False,1) for n,coords in group.items()} for level,group in contours.items()}
    row=dict(chime=chime,dsa=dsa,url=url,sha256=want,dsa_ra_dec_deg=query,
             chime_catalog_centre_deg=centre,archive_attributes=attrs,
             status="CHECKED",input_order="ra_dec",input_units="degrees",
             dsa_point_membership={level:{n:membership(poly,query) for n,poly in group.items()}
                                   for level,group in ref.items()})
    grid=dict(nside=nside,ordering=ordering,status="LIBRARY_UNAVAILABLE")
    if hp is not None:
        assert hp.isnsideok(nside,nest=ordering=="nested") and ordering in {"nested","ring"}
        px=int(hp.ang2pix(nside,*query,nest=ordering=="nested",lonlat=True))
        matches=cl_field[pix_field==px]
        assert len(matches)<=1
        if len(matches):
            cl=float(matches[0]); assert 0<=cl<=1
            grid.update(status="VERIFIED",pixel=px,credible_level=cl,inside_95=cl<.95)
        else:
            grid.update(status="PIXEL_ABSENT_FROM_SPARSE_MAP",pixel=px,credible_level=None)
    row["healpix_crosscheck"]=grid
    results.append(row)
out=dict(schema="janus.spacetime.chime_contour_audit.v1",known_controls=results,
         contour_format_source="https://chime-frb-open-data.github.io/localization/",
         dsa_source="https://arxiv.org/html/2611.28250v1#S2.T1",
         caveats=["Known published positives only, not new candidates.",
                  "Test is for nominal positions; no joint confidence or observational exposure is inferred.",
                  "An absent contour match is not evidence of artificial origin. No blind threshold changes."])
p=Path("spacetime-output"); p.mkdir(exist_ok=True)
(p/"chime-contour-audit.json").write_text(json.dumps(out,indent=2,allow_nan=False)+"\n",encoding="utf-8")
print("JANUS_CHIME_CONTOURS",json.dumps(out,allow_nan=False),flush=True)
