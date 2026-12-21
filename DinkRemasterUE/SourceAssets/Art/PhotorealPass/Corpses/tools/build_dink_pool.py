"""Rebuild the terrain-facing material under picture 436/16 with the shared outdoor palette."""
from pathlib import Path
import json
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import gore_sheets as sheets  # noqa: E402


def build():
    folder = HERE.parent/'Dink_Dead'
    path = folder/'manifest.json'
    row = json.loads(path.read_text())
    side = row['pool_card_m']
    px = 2048
    card = HERE.parents[4]/'ImportData/sprites/436_16.png'
    mask,w,h,_,area = sheets.sprite_red(card,2.6,2.25,fill=3)
    cx,cy = sheets.sprite_red.centroid
    # Keep the picture's red under the torso. Extend the thin perimeter into
    # the neighbouring gravel, with a rougher surface than the old mirror finish.
    sheet = sheets.blood_sheet(px,side,436,stamp=(mask,w,h,(-cx,-cy)),
        pools=[(.15,-.08,.78,.47,-.39,[(.12,.32,.13),(-1.62,.22,.16)])],
        n_drops=150,reach=.24,casts=5,mist=500,drop_r=(.004,.022),
        look='fresh',deep_m=.14,soak_rim=.12,wet=.26,**sheets.FRESH_1997)
    covered = sheet['cover']>.5
    extent = np.ptp(np.nonzero(covered.any(0))[0])*side/px
    actual = covered.sum()*(side/px)**2
    print('Area and extent',actual,extent,'picture',area)
    assert actual>=area and extent<=1.6*row['sprite_footprint_m']
    sheets.save(sheet,str(folder/'T_Dink_Dead_Pool'))
    row['pool_area_m2'] = round(float(actual),3)
    row['pool_extent_m'] = round(float(extent),3)
    row['pool_build'] = 'python3 -I tools/build_dink_pool.py'
    for mat in row['kit_materials']:
        if mat['name']=='MI_Dink_Dead_Pool':
            mat['kind']='soak'
    path.write_text(json.dumps(row,indent=1))


if __name__=='__main__':
    build()
