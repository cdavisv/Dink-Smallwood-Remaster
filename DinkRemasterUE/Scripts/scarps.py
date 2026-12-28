"""Fit ribbed sandstone, dark basalt and broken granite on the larger cliff sheets."""
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'Scripts'))
from PhotorealQA.ground_mask_seams import weights
from export_landforms import installed_grids
from low_cliffs import fit, mean_field, read, sites

REGIONS = {
    'rise': ((6,7),('mainland',),'MI_Escarpment_Sandstone',(36.,22.,11.,5.)),
    'snow': ((29,30),('mainland','snow_isle'),'MI_Outcrop_Granite',(21.,13.,7.,4.)),
    'dark': ((24,25),('darklands',),'MI_Hellfire_Basalt',(22.,14.,8.,4.)),
}


def chasm_ground(profile,n):
    """Keep clear of all triangles displaced by DinkChasm::Split at the 5 px lattice."""
    j,i = divmod(n-25,32)
    if not (0<=i<8 and 0<=j<8 and profile.shape==(641,961)):
        raise ValueError(f'Invalid Darklands grid on screen {n}')
    lip = profile[80*j:80*j+81,120*i:120*i+121]!=0
    # Even one displaced vertex makes a face part of the chasm.
    cells = lip[:-1,:-1] | lip[1:,:-1] | lip[:-1,1:] | lip[1:,1:]
    return ~cells.repeat(5,axis=0).repeat(5,axis=1)


def contour_angle(gx, gy):
    """Return the contour tangent in radians at the height field's precision."""
    # NumPy's float32 atan2 can differ by one bit between CPU vector paths.
    # Round a double-precision result before adding the quarter turn. Otherwise
    # the five-decimal stone angles and survey hashes can depend on the CPU.
    azimuth = np.arctan2(gy, gx, dtype=np.float64).astype(np.float32)
    return azimuth + np.float32(np.pi / 2)


def profiles(root=ROOT):
    grids = installed_grids(root/'Content/Dink/Data/Environment')
    y,x = np.indices((400,600))
    with Image.open(root/"Content/Dink/Data/Environment/chasm.png") as image:
        profile = np.asarray(image)
    for key,(tiles,sheets,material,scales) in REGIONS.items():
        for n,s,paint,mineral,free,pocket in sites(root,tiles,sheets):
            layers,_ = weights(root/'ImportData',s)
            def band(name):
                if name not in layers:
                    return np.zeros_like(x,float)
                return np.asarray(Image.fromarray(layers[name].astype('float32')).resize((600,400),Image.Resampling.BILINEAR))
            # On 252, 275 and 276 the original stone shares the fourth
            # material channel with other scenery. Follow the tile drawing.
            rock = band('CliffRock') if 'CliffRock' in layers else mineral
            # Do not bridge a cutout, the lake ice, the snow or its shoreline.
            free &= (band('Ice')<.08) & (band('CaveRock')<.08) & (band('Snow')<.73)
            if key=='dark':
                free &= chasm_ground(profile,n)
            if key=='rise':
                # Do not overlap the smaller ridges on mixed sheets.
                free &= mean_field(paint,3)>.98
            z = grids.get(n,np.zeros((41,61)))
            bed = np.asarray(Image.fromarray(z.astype('float32')).resize((600,400),Image.Resampling.BILINEAR))
            free &= bed>-.08
            gy,gx = np.gradient(bed)
            # Grain follows contour lines where the slope is legible.
            slope = np.hypot(gx,gy)
            grain = np.where(slope>.009,contour_angle(gx,gy),.18*np.sin(.021*x-.009*y+n))
            grain += .13*np.cos(.039*x+.021*y+n)
            seam = .54+.76*np.clip(38*slope,0.,1.)
            if key!='rise':
                seam += .24
            yield n,s,key,material,scales,z,paint,rock,free,pocket,grain,seam


def survey(root=ROOT):
    rows = {}
    for n,s,key,material,scales,z,paint,rock,free,pocket,grain,seam in profiles(root):
        stones = fit(n,paint,rock,free,pocket,scales=scales,grain=grain,seam=seam)
        if not stones:
            raise ValueError(f"No clear area on {n} in {key}")
        rows[n] = dict(corners=s['corners'],bed_mm=np.rint(1000*z).astype(int).tolist(),
                       stones=stones,region=key,material=material)
    return rows


if __name__=='__main__':
    rows = survey()
    target = ROOT/'Saved/Scarps/fit.json'
    target.parent.mkdir(exist_ok=True,parents=True)
    target.write_text(json.dumps(rows,separators=(',',':'))+'\n')
    for key in REGIONS:
        group = [r for r in rows.values() if r['region']==key]
        stones = [p for r in group for p in r['stones']]
        print(key,len(group),'screens,',len(stones),'stones,',sum(p[5]>.052 for p in stones),'raised')
