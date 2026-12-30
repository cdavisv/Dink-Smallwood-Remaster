"""Colour variants of imported characters: writes the recoloured base colour maps and Characters/NPC/variants.json,
which Scripts/import_photoreal_art.py (DINK_PHOTOREAL_ONLY=npcs) turns into copies of the base mesh with instances of
the base's materials. A variant is the base's twin in another dress: same body, face, hair shape and skin weights.

    python3 -I npc_variants.py        (after the Mother or Milder textures change: their outfit maps are the input)
    python3 -I npc_variants.py KnightRed,KnightGold,KnightSilver      only these twins' maps are written again (variants.json always is, in full)"""
import json, sys
import numpy as np
from pathlib import Path
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
CHARS = Path(__file__).resolve().parent.parent; NPC = CHARS / 'NPC'; UNC = '../../Unclaimed'
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fill_gutter import gutter      # no grey between the pieces of a colour map
LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)
PICK = set(sys.argv[1].split(',')) if len(sys.argv) > 1 else None
def want(name): return PICK is None or name in PICK


def recolour(src, dst, target, pick, keep=0.12, gain=2.4, size=2048):
    """tint the pixels chosen by pick(rgb) -> 0..1 towards target, keeping their light and dark (as Unclaimed/tools/build_npcs.py)"""
    a = np.asarray(Image.open(src).convert('RGB').resize((size, size), Image.LANCZOS), np.float32) / 255.0
    m = np.clip(pick(a), 0, 1)[..., None]; lum = (a @ LUMA)[..., None]
    out = a * (1 - m) + m * (a * keep + (1 - keep) * np.clip(lum * gain, 0, 1.2) * np.array(target, np.float32))
    dst.parent.mkdir(parents=True, exist_ok=True); Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)).save(dst, optimize=True)
    gutter(dst)


def trim(dst, linen=(0.80, 0.77, 0.70), stripe=(0.30, 0.62, 0.74), size=2048):
    """The maidens' trim over a recoloured dress map (1997 pictures 221-259): white linen on the sleeve bands and the neckline's
    edge, two light stripes round the skirt. Where it lies is NPC/Maiden/Textures/T_Maiden_PR_Outfit_Trim.png (maiden_trim.py:
    red = linen, green = stripes), in the UVs of the Mother's dress; the cloth's own light and dark stay under the paint."""
    mask = np.asarray(Image.open(NPC / 'Maiden/Textures/T_Maiden_PR_Outfit_Trim.png').convert('RGB').resize((size, size), Image.LANCZOS), np.float32) / 255.0
    a = np.asarray(Image.open(dst).convert('RGB'), np.float32) / 255.0
    src = np.asarray(Image.open(CHARS / 'Mother/Textures/T_Mother_PR_Outfit_BC.png').convert('RGB').resize((size, size), Image.LANCZOS), np.float32) / 255.0
    lum = (src @ LUMA)[..., None]; cloth = lum[mask[..., 0] > 0.5]; shade = np.clip(lum / max(float(cloth.mean()) if cloth.size else 0.2, 1e-3), 0.35, 1.25)      # folds and occlusion of the bake
    m = mask[..., 0:1]; a = a * (1 - m) + m * np.array(linen, np.float32) * shade
    m = mask[..., 1:2] * 0.85; a = a * (1 - m) + m * np.array(stripe, np.float32) * np.clip(shade, 0.5, 1.2)
    Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)).save(dst, optimize=True)


def is_red(a): return (a[..., 0] - np.maximum(a[..., 1], a[..., 2]) - 0.06) * 8.0
def is_blue(a): return (a[..., 2] - np.maximum(a[..., 0], a[..., 1]) - 0.03) * 8.0


# 1997 walk bases (dink.ini sequences base+1..base+9) each figure stands for: scripts dress their people with
# sp_base_walk, so Scripts/bind_npc_characters.py writes characters.json `walk_base_profiles` and `script_profiles` from these.
WALK_BASE = {'MaidenRed': [220], 'MaidenBrown': [240], 'MaidenBlue': [250], 'Soldier': [400], 'KnightRed': [270], 'KnightSilver': [290], 'KnightGold': [300],
             'MerchantGreen': [380], 'MerchantRed': [340], 'MerchantPurple': [390], 'MatronGreen': [360]}


DRESS = {   # name: (base, slot stem, colour, pick, gain, hair tint, animation set, family, what it is)
    # hair as the 1997 pictures have it (221 and 251: yellow blonde; 241: orange auburn). The atlas is dark: a blonde needs a tint above 1
    # (the hero's is 2.4, 1.5, 1.1); at 0.86 the blue maiden's hair was dark brown in the game.
    'MaidenBlue': ('Mother', (0.15, 0.21, 0.45), is_red, 3.4, (1.45, 1.15, 0.62), 'NpcF', 'npc_maiden_blue', 'woman in a long blue dress, blonde hair'),
    'MaidenBrown': ('Mother', (0.34, 0.23, 0.13), is_red, 3.6, (1.00, 0.52, 0.24), 'NpcF', 'npc_maiden_brown', 'woman in a long brown dress, auburn hair'),
    'MaidenRed': ('Mother', (0.50, 0.03, 0.10), is_red, 3.4, (1.45, 1.15, 0.62), 'NpcF', 'npc_maiden_red', 'woman in a long crimson dress, blonde hair'),
    # the stout woman in the green dress (pictures 361-369: Nadine of Terris, the mother of Joppa): the Mother herself, her own aged skin
    'MatronGreen': ('Mother', (0.17, 0.24, 0.08), is_red, 3.4, (0.43, 0.36, 0.33), 'NpcF', None, 'older woman in a long green dress, greying brown hair'),
    # pictures 401-409: a dark slate-blue cloth round the neck over the brown jerkin (brown, 0.22/0.13/0.07, until 30 Nov 2026: it read as a second piece of leather)
    'Soldier': ('Milder', (0.075, 0.10, 0.21), is_blue, 2.4, (0.40, 0.34, 0.28), 'NpcM', 'npc_soldier', 'soldier: Milder\'s harness with a dark blue neck cloth, dark hair'),
}
# hair of the maidens as the 1997 pictures have it (221 and 251: bright yellow; 241: orange auburn), as the Tint of the twin's hair material (the maiden's atlas is yellow; HAIR_LOOK 'Maiden' in the importer has the base's)
MAIDEN_HAIR = {'MaidenBlue': (1.32, 1.08, 1.08), 'MaidenRed': (1.36, 0.98, 0.85), 'MaidenBrown': (1.0, 0.54, 0.40)}      # 28 Dec 2026: more blue in all three, without it fair hair is green in the shade
# 23 Dec 2026: each of the three her own trim of the hair material (darker roots, lighter ends, more difference from strand to
# strand; CardShadow is how much the cards shade one another) and her own skin tint: flaxen and fair, auburn and ruddy, honey and pale
MAIDEN_HAIR_TRIM = {'MaidenBlue': {'RootShade': 0.82, 'TipLight': 1.1, 'StrandVariation': 0.1, 'CardShadow': 0.0},
                    'MaidenBrown': {'RootShade': 0.8, 'TipLight': 1.1, 'StrandVariation': 0.12, 'CardShadow': 0.0},
                    'MaidenRed': {'RootShade': 0.8, 'TipLight': 1.12, 'StrandVariation': 0.1, 'CardShadow': 0.0}}
MAIDEN_SKIN = {'MaidenBlue': (0.80, 0.75, 0.72), 'MaidenBrown': (0.78, 0.70, 0.64), 'MaidenRed': (0.83, 0.77, 0.75)}
variants = {}
for name, (base, colour, pick, gain, hair, aset, fam, what) in DRESS.items():
    out = NPC / name / 'Textures' / f'T_{name}_PR_Outfit_BC.png'
    if want(name): recolour(CHARS / base / 'Textures' / f'T_{base}_PR_Outfit_BC.png', out, colour, pick, gain=gain)
    variants[name] = {'base': base, 'base_asset': f'SK_{base}_Photoreal', 'animation_set': aset, 'families': [fam] if fam else [], 'what': what, 'placement_scale': 0.9 if base == 'Mother' else 1.0,
                      'materials': {f'MI_{base}_PR_Outfit': {'textures': {'BC': f'{name}/Textures/{out.name}'}}, f'MI_{base}_PR_Hair': {'tint': list(hair)}}}
    if name.startswith('Maiden'):
        if want(name): trim(out)
        # The three young women are twins of NPC/Maiden (Tools/maiden_manifest.py): the Mother's body and dress with a
        # younger head, the young skin set and long loose hair. The dress map is the Mother's recoloured (same UVs);
        # the hair tint is relative to the maiden's own yellow atlas.
        variants[name].update(base='NPC/Maiden', base_asset='SK_Maiden_Photoreal', placement_scale=0.9,
                              materials={'MI_Maiden_PR_Outfit': {'textures': {'BC': f'{name}/Textures/{out.name}'}}, 'MI_Maiden_PR_Hair': {'tint': list(MAIDEN_HAIR[name]), 'scalars': MAIDEN_HAIR_TRIM[name]},
                                         'MI_Maiden_PR_Skin': {'tint': list(MAIDEN_SKIN[name])}})
        # each of the three has a face and a fringe of her own (maiden_looks.py): the importer gives the twin these levels
        if (NPC / name / 'Export' / f'SK_{name}_Photoreal_LOD0.fbx').is_file():
            variants[name]['geometry'] = {'fbx': [f'{name}/Export/SK_{name}_Photoreal_LOD{i}.fbx' for i in range(4)], 'source_blend': f'NPC/{name}/SK_{name}_Photoreal.blend',
                                          'build': 'Characters/Tools/run_maiden.sh looks'}
    print('recoloured', out.name)
# The silver knight (291-299) is dark gunmetal in 1997, not bright: his own map is the blue one with the paint turned to a dark
# neutral steel (the kit's silver map kept half of the blue, and a tint of 2.5 made him polished aluminium in daylight). Polished
# metal mirrors the blue of the sky, so his ORM map is the knight's with the roughness raised: a duller, oil-blackened harness.
def silver_knight():
    src = (NPC / UNC).resolve() / 'npc_knight_blue/Knight'; out = NPC / 'KnightSilver/Textures'; out.mkdir(parents=True, exist_ok=True)
    if want('KnightSilver'): recolour(src / 'T_Knight_PR_BC.png', out / 'T_KnightSilver_PR_Outfit_BC.png', (0.33, 0.325, 0.315), is_blue, gain=3.2, size=4096)
    orm = np.asarray(Image.open(src / 'T_Knight_PR_ORM.png').convert('RGB'), np.float32) / 255.0
    metal = orm[..., 2] > 0.5; orm[..., 1] = np.where(metal, np.clip(orm[..., 1] * 0.55 + 0.30, 0, 1), orm[..., 1])
    if want('KnightSilver'): Image.fromarray((orm * 255 + 0.5).astype(np.uint8)).save(out / 'T_KnightSilver_PR_Outfit_ORM.png', optimize=True)
    return {'base': 'NPC/Knight', 'base_asset': 'SK_Knight_Photoreal', 'animation_set': 'NpcM', 'families': ['npc_knight_silver'], 'what': 'the knight in dark steel harness',
            'materials': {'MI_Knight_PR_Outfit': {'textures': {'BC': 'KnightSilver/Textures/T_KnightSilver_PR_Outfit_BC.png', 'ORM': 'KnightSilver/Textures/T_KnightSilver_PR_Outfit_ORM.png'}}}}


variants['KnightSilver'] = silver_knight()
# the townsmen in red and purple (pictures 341-349 Jack and the men of Terris, 391-399 the barkeep) and the gold knights (301-309, the Cast):
# the merchant's and the knight's own maps, blue turned to the 1997 colour
for name, src, colour, gain, base, slot, what in (
        # the merchant's own map (merchant_outfit.py: the source's map with the fur mantle), its blue coat turned to the twin's colour
        ('MerchantGreen', 'Merchant/Textures/T_Merchant_PR_Outfit_BC.png', (0.12, 0.34, 0.11), 3.0, 'Merchant', 'Outfit', 'the merchant in green'),
        ('MerchantRed', 'Merchant/Textures/T_Merchant_PR_Outfit_BC.png', (0.50, 0.07, 0.06), 3.0, 'Merchant', 'Outfit', 'the townsman in red'),
        ('MerchantPurple', 'Merchant/Textures/T_Merchant_PR_Outfit_BC.png', (0.30, 0.12, 0.42), 3.0, 'Merchant', 'Outfit', 'the townsman in purple'),
        ('KnightGold', f'{UNC}/npc_knight_blue/Knight/T_Knight_PR_BC.png', (0.62, 0.43, 0.12), 3.2, 'Knight', 'Outfit', 'the knight in gilded harness'),
        # the red knights (271-279, 711-719) are a dark maroon in 1997; the kit's own red map was magenta pink in daylight
        ('KnightRed', f'{UNC}/npc_knight_blue/Knight/T_Knight_PR_BC.png', (0.30, 0.085, 0.09), 3.0, 'Knight', 'Outfit', 'the knight in dark red harness')):
    out = NPC / name / 'Textures' / f'T_{name}_PR_Outfit_BC.png'
    if want(name): recolour((NPC / src).resolve(), out, colour, is_blue, gain=gain, size=4096 if base == 'Knight' else 2048)
    variants[name] = {'base': f'NPC/{base}', 'base_asset': f'SK_{base}_Photoreal', 'animation_set': 'NpcM', 'what': what,
                      'families': ['npc_knight_red', 'npc_knight_red_attacking'] if name == 'KnightRed' else ['npc_merchant_green'] if name == 'MerchantGreen' else [],
                      'materials': {f'MI_{base}_PR_{slot}': {'textures': {'BC': f'{name}/Textures/{out.name}'}}}}
    if base == 'Merchant': variants[name]['materials']['MI_Merchant_PR_Gear'] = {'textures': {'BC': f'{name}/Textures/{out.name}'}}      # his boots and pouch show the same map through the Gear slot
    if name == 'MerchantRed':
        # 1997: the man in red (341-349) is bare-headed, the others wear a cap of the coat's colour (townsfolk_cap.py: faces of the
        # Gear slot that show a disc of the coat's cloth). His Gear map is his outfit map with alpha 0 everywhere but on the boots
        # and the pouch (NPC/Merchant/cfg/gear_uv.json, merchant_outfit.py); the Gear material is masked.
        from PIL import ImageDraw, ImageFilter
        rgb = Image.open(out).convert('RGB'); S = rgb.size[0]; keep = Image.new('L', (S, S), 0); d = ImageDraw.Draw(keep)
        for poly in json.loads((NPC / 'Merchant/cfg/gear_uv.json').read_text()): d.polygon([(u * S, (1 - v) * S) for u, v in poly], fill=255, outline=255)
        gear = out.with_name(f'T_{name}_PR_Gear_BC.png'); rgb.putalpha(keep.filter(ImageFilter.MaxFilter(9)))
        if want(name): rgb.save(gear, optimize=True)
        variants[name]['materials']['MI_Merchant_PR_Gear'] = {'textures': {'BC': f'{name}/Textures/{gear.name}'}, 'masked': True}
    print('recoloured', out.name)


def recolour_parts(src, dst, parts, keep=0.12, size=2048):
    """recolour() for several parts of one map in one pass: parts = [(pick, target, gain)], picked on the source colours"""
    a = np.asarray(Image.open(src).convert('RGB').resize((size, size), Image.LANCZOS), np.float32) / 255.0
    lum = (a @ LUMA)[..., None]; out = a.copy()
    for pick, target, gain in parts:
        m = np.clip(pick(a), 0, 1)[..., None]
        out = out * (1 - m) + m * (a * keep + (1 - keep) * np.clip(lum * gain, 0, 1.2) * np.array(target, np.float32))
    dst.parent.mkdir(parents=True, exist_ok=True); Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)).save(dst, optimize=True)
    gutter(dst)


def is_leather(a): return (a[..., 0] - a[..., 2] - 0.06) * 10.0 * (a[..., 0] > a[..., 1] + 0.015)       # the hero's brown vest
def is_olive(a): return (np.minimum(a[..., 0], a[..., 1]) - a[..., 2] - 0.05) * 10.0 * (a[..., 1] > a[..., 0] - 0.05)   # his trousers (red and green above blue, green not far below red)
def is_shirt(a): return (a[..., 2] - a[..., 0] - 0.04) * 10.0                                          # his blue shirt


# Seth (NPC/Seth) is no twin: he has a head, a skin and a groom of his own, and Tools/seth_outfit.py makes his outfit maps.
for name, bases in WALK_BASE.items():
    variants[name]['walk_bases'] = bases
# the blue gnome of the Snow Castle (pictures 571-579) has a tool of its own: gnome_blue.py paints his map and owns his row
import sys; sys.path.insert(0, str(Path(__file__).resolve().parent))
import gnome_blue
if (NPC / 'GnomeBlue/Textures/T_GnomeBlue_PR_Outfit_BC.png').is_file(): variants['GnomeBlue'] = gnome_blue.row()
(NPC / 'variants.json').write_text(json.dumps({'schema': 'dink-photoreal-npc-variants/1', 'variants': variants}, indent=1) + '\n')
print('variants', len(variants))
