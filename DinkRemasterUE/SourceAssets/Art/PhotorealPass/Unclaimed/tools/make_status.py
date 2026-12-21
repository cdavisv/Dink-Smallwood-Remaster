"""Write Unclaimed/contact_sheet.png and Unclaimed/STATUS.md from the manifests and tools/status_notes.json.

    python3 -I tools/make_status.py [--no-sheet]
"""
import glob, json, os, re, sys
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__)); UNC = os.path.dirname(HERE)
REPO = os.path.abspath(os.path.join(UNC, '..', '..', '..', '..', '..'))
BACKLOG = os.path.join(REPO, 'doc', 'remaster', 'ALPHA_GATE2_BACKLOG.md')


FULL = {'SK_Merchant_PR', 'SK_Peasant_PR', 'SK_Old_Man_PR', 'SK_Girl_PR', 'SK_Gnome_Wizard_PR', 'SK_King_PR', 'SM_King_On_Throne_PR', 'SM_Corpse_Merchant_PR', 'SM_Corpse_Peasant_PR', 'SM_Corpse_Girl_PR', 'SM_Church_PR', 'SM_Snow_House_Lower_PR', 'SM_Snow_House_Timber_PR', 'SM_Snow_House_Roof_PR', 'SM_Castle_Drawbridge_PR', 'SK_Maiden_Blue_PR', 'SK_Maiden_Brown_PR', 'SK_Maiden_Red_PR', 'SK_Soldier_PR', 'SM_Corpse_Mother_PR', 'SM_Corpse_Maiden_PR', 'SM_Corpse_Soldier_PR', 'SM_Dink_Dead_PR', 'SM_Corpse_Knight_PR', 'SM_Dragon_Corpse_PR', 'FX_Hearth_Fire', 'FX_Fireball', 'FX_Explosion', 'FX_Fire_Burst', 'FX_Sparkle', 'FX_Fountain_Spray', 'SM_Log_Cabin_PR', 'SM_Catapult_PR', 'SM_Ballista_PR', 'SM_Arch_Stone_PR', 'SM_Shrine_Glass_PR', 'SM_Banner_Red_PR', 'SM_Notice_Hark_PR', 'SM_Notice_Wanted_PR', 'SM_Door_Church_PR', 'SM_Door_Castle_PR', 'SM_Door_Cabin_PR', 'SM_Door_Snow_House_PR', 'SM_Window_Church_Small_PR', 'SM_Window_Stained_Twin_PR', 'SM_Window_Stained_Lancet_PR', 'SM_Snake_Pillar_PR', 'SM_Teleport_Machine_PR', 'SM_Duck_Statue_Gold_PR', 'SM_Monument_Dink_PR', 'SM_Spinning_Wheel_PR', 'SM_Cave_Hole_PR', 'SM_Cellar_Hatch_PR', 'SM_Bookcase_PR', 'SM_Cabin_Window_PR', 'SM_Stairs_Wood_PR', 'SM_Sign_Healer_PR', 'SM_Spear_Island_PR', 'SM_Pitchfork_PR', 'SM_Rake_PR', 'SM_Scythe_PR'}      # framed tight already: show the whole render


def unclaimed():
    """The family list: tools/unclaimed_families.json (kept so a bound family stays listed), else the backlog."""
    snap = os.path.join(HERE, 'unclaimed_families.json')
    if os.path.exists(snap):
        return json.load(open(snap))['families']
    out = []
    for line in open(BACKLOG):
        m = re.match(r'\| (\d+) \| \[`([a-z0-9_]+)`\]\([^)]*\) \| (.*?) \| (.*?) \| (\d+) \| (\d+) \| (.*?) \|', line)
        if m and m.group(7).strip() == '-':
            out.append({'rank': int(m.group(1)), 'family': m.group(2), 'what': m.group(3).split(' (')[0], 'ids': int(m.group(5)), 'placements': int(m.group(6))})
    return out


def in_game(ms, note):
    """Import and binding state of a family's assets: the kit manifest (tools/make_kit_manifest.py) and bindings in families.json or structure_sets.json."""
    kit = os.path.join(UNC, 'manifest.json'); fam = os.path.join(REPO, 'DinkRemasterUE', 'Content', 'Dink', 'Data', 'Art', 'families.json')
    imported = {a['name'] for a in json.load(open(kit))['assets']} if os.path.exists(kit) else set()
    rows = json.load(open(fam))['families'] if os.path.exists(fam) else []
    paths = [r.get('mesh', '') for r in rows] + [v for r in rows for v in r.get('variants', [])]
    sets = os.path.join(os.path.dirname(fam), 'structure_sets.json')
    if os.path.isfile(sets):
        for row in json.load(open(sets))['screens'].values():
            for house in row['houses']:
                for module in house['modules']:
                    path = module['mesh']
                    paths.append(path + '.' + path.rsplit('/', 1)[-1])
    names = [m['name'] for m in ms]
    bound = [n for n in names if any(p.endswith('/Unclaimed/%s.%s' % (n, n)) for p in paths)]
    # The ledge kit imports these source FBXs directly into its own folder.
    for name in names:
        if name not in bound and f'/Game/Dink/Photoreal/SnowLedge/{name}.{name}' in paths:
            package = os.path.join(REPO, 'DinkRemasterUE', 'Content', 'Dink', 'Photoreal', 'SnowLedge', name+'.uasset')
            if os.path.isfile(package):
                bound.append(name)
    why = note.get('binding')
    if bound:
        return 'bound' + ('' if len(bound) == len(names) else ' (%d of %d meshes)' % (len(bound), len(names))) + ('; ' + why if why else '')
    if any(n in imported for n in names):
        return 'imported, not bound' + (': ' + why if why else '')
    return 'not imported' + (': ' + why if why else '')


def main():
    fams = unclaimed(); notes = json.load(open(os.path.join(HERE, 'status_notes.json'))); vnotes = notes.pop('_validator', {})
    mans = sorted(glob.glob(os.path.join(UNC, '*', '*', 'manifest.json'))); by = {}
    for p in mans:
        m = json.load(open(p)); m['_dir'] = os.path.dirname(p)
        for f in m['families']:
            by.setdefault(f, []).append(m)
    # ---- contact sheet: every delivered asset's final render, cropped to the middle
    tiles = []; font = ImageFont.load_default(size=15)
    order = {f['family']: f['rank'] for f in fams}
    for p in sorted(mans, key=lambda p: (order.get(os.path.basename(os.path.dirname(os.path.dirname(p))), 999), p)):
        d = os.path.dirname(p); r = os.path.join(d, 'render_beauty.png')
        if not os.path.exists(r):
            continue
        m = json.load(open(p)); im = Image.open(r).convert('RGB'); w, h = im.size; k = m.get('contact_crop', 1.0 if m['name'] in FULL else 0.62)
        im = im.crop((int(w * (1 - k) / 2), int(h * (1 - k) / 2), int(w * (1 + k) / 2), int(h * (1 + k) / 2)))
        f = min(384 / im.width, 288 / im.height); im = im.resize((max(1, int(im.width * f)), max(1, int(im.height * f))), Image.LANCZOS)          # whole render, aspect kept
        t = Image.new('RGB', (384, 326), (24, 24, 24)); t.paste(im, ((384 - im.width) // 2, (288 - im.height) // 2)); dr = ImageDraw.Draw(t)
        dr.text((6, 290), m['name'], fill=(240, 240, 240), font=font); dr.text((6, 307), os.path.basename(os.path.dirname(d)), fill=(150, 170, 150), font=font); tiles.append(t)
    cols = 6; rows = (len(tiles) + cols - 1) // cols; sheet = Image.new('RGB', (cols * 384, max(1, rows) * 326), (24, 24, 24))
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % cols) * 384, (i // cols) * 326))
    if '--no-sheet' not in sys.argv:
        sheet.save(os.path.join(UNC, 'contact_sheet.png'), optimize=True)
    # ---- STATUS.md
    rows_ = []; tot = {'delivered': [0, 0], 'partial': [0, 0], 'built elsewhere': [0, 0], 'not started': [0, 0]}
    for f in fams:
        n = notes.get(f['family'], {}); ms = by.get(f['family'], [])
        st = n.get('status') or ('delivered' if ms else 'not started')
        why = n.get('why') or ('%d asset(s): %s' % (len(ms), ', '.join(m['name'] for m in ms)) if ms else 'not reached yet')
        tot[st][0] += 1; tot[st][1] += f['placements']
        rows_.append('| %d | `%s` | %s | %d | %s | %s | %s | %s |' % (f['rank'], f['family'], f['what'], f['placements'], st, ', '.join('`%s`' % m['name'] for m in ms) or '-', in_game(ms, n), why))
    L = ['# Unclaimed families: photoreal sources, status', '',
         'Generated by `tools/make_status.py` from the manifests in this folder, `tools/status_notes.json` and the family list `tools/unclaimed_families.json`. Do not edit by hand.', '',
         'The **in game** column includes the SnowLedge kit as well as meshes imported through `manifest.json`. A bound mesh appears in `families.json` or `structure_sets.json`. See `Scripts/art_coverage.py` for the state of individual placements.', '',
         '| | families | placements |', '|---|---:|---:|'] + ['| %s | %d | %d |' % (k, v[0], v[1]) for k, v in tot.items()] + \
        ['| total unclaimed | %d | %d |' % (len(fams), sum(f['placements'] for f in fams)), '',
         '**delivered**: game mesh or decal set, textures, FBX, source .blend, manifest and final renders are in the folder, and the last review round found nothing left that could still be fixed in this pass (each manifest lists `known_weaknesses`). ',
         '**partial**: something the task asks for is missing or the last review round still faulted the look; the line says what. ',
         '**built elsewhere**: another stream built the family; what this folder holds for it is an alternate, not the chosen asset.', '',
         'Contact sheet of every final render: `contact_sheet.png` (%d assets).' % len(tiles), '',
         '| # | family | original shows | placements | status | assets | in game | note |', '|---:|---|---|---:|---|---|---|---|'] + rows_ + ['']
    vp = os.path.join(UNC, 'validation_summary.json')
    if os.path.exists(vp):
        v = json.load(open(vp)); ok = sum(1 for x in v.values() if x.get('passed'))
        L += ['## Validator (`tools/blender/dinkasset/validate.py`)', '',
              'Run by `tools/validate_all.py` on every mesh asset .blend (decal sets have no mesh). %d of %d pass with no error; warnings are not failures. Full output: `validation_summary.json`.' % (ok, len(v)), '',
              '| asset | class | result | errors | warnings | note |', '|---|---|---|---|---|---|']
        for k in sorted(v):
            x = v[k]; L.append('| `%s` | %s | %s | %s | %s | %s |' % (x.get('asset', k), x.get('class', '?'), 'pass' if x.get('passed') else 'FAIL', ', '.join(x.get('errors', [])) or '-', ', '.join(x.get('warnings', [])) or '-', (vnotes.get(x.get('asset'), '') if not x.get('passed') else '')))
        L.append('')
    open(os.path.join(UNC, 'STATUS.md'), 'w').write('\n'.join(L)); print({k: tuple(v) for k, v in tot.items()}, len(tiles), 'tiles')


main()
