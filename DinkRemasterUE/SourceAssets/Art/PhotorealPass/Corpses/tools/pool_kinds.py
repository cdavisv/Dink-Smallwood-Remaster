"""After pool_finish.py: every pool is a stain that soaks into the ground (kind 'soak'), and the manifests state its measured area and
where the body's figure comes from. python3 pool_kinds.py, then make_kit_manifest.py"""
import json, pathlib, numpy as np
from PIL import Image
K = pathlib.Path(__file__).resolve().parents[1]
FIG = {'Corpse_Girl': 'NPC/Girl/SK_Girl_Photoreal', 'Corpse_Maiden': 'NPC/MaidenRed/SK_MaidenRed_Photoreal', 'Corpse_Merchant': 'NPC/Merchant/SK_Merchant_Photoreal',
       'Corpse_Merchant_Green': 'NPC/Merchant/SK_Merchant_Photoreal (MerchantGreen outfit)', 'Corpse_Peasant': 'NPC/Peasant/SK_Peasant_Photoreal', 'Corpse_Soldier': 'Milder/SK_Milder_Photoreal (Soldier outfit)'}
for p in sorted(K.glob('*/manifest.json')):
    m = json.loads(p.read_text()); name = p.parent.name; pool = p.parent / f'T_{name}_Pool_BC.png'
    if not pool.exists(): continue
    for r in m['kit_materials']:
        if r['name'].endswith('_Pool'): r['kind'] = 'soak'
    a = np.asarray(Image.open(pool).convert('RGBA'))[..., 3] > 127; side = m['pool_card_m'] / a.shape[0]
    m['pool_area_m2'] = round(float(a.sum() * side * side), 3); m['pool_extent_m'] = round(float(np.ptp(np.nonzero(a.any(0))[0]) * side), 3)
    if name in FIG:
        m['derived_from'] = f'Characters/{FIG[name]} (LOD0), posed dead, opened, bloodied and baked again'
        m['known_weaknesses'] = m.get('known_weaknesses', '').replace(' of PhotorealPass/Unclaimed', ' of PhotorealPass/Characters')
    p.write_text(json.dumps(m, indent=1)); print(name, m['pool_area_m2'], 'red in the picture', m.get('sprite_red_area_m2'), 'extent', m['pool_extent_m'], 'limit', round(1.6 * m.get('sprite_footprint_m', 0), 2))
