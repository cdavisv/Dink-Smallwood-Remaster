"""Collect the four existing snow-house bakes without duplicating the source FBXs."""
from pathlib import Path
import json

KIT = Path(__file__).resolve().parent
SOURCE = KIT.parent/'Unclaimed'
materials = {}
modules = []
for family in ('snow_house_lower', 'snow_house_timber', 'snow_house_roof', 'snow_house_door'):
    source, = (SOURCE/family).glob('*/manifest.json')
    row = json.loads(source.read_text())
    assert row['validation']['open_edges'] == 0 and family in row['families']
    modules.append({key: row[key] for key in ('name', 'fbx', 'source_blend', 'materials', 'class', 'families',
                                              'dimensions_m', 'lod0_triangles', 'material_exception')})
    mat, = row['materials']
    files = {Path(t['file']).stem.split('_')[-1]: t['file'] for t in row['textures']}
    assert set(files) == {'BC', 'N', 'ORM'}
    materials[mat] = {'files': files, 'baked': True}

modules.extend(json.loads((KIT/'guards.json').read_text()))
base = 'DinkRemasterUE/SourceAssets/Art/PhotorealPass/Unclaimed/npc_knight_blue/Knight/T_Knight_PR_'
materials['MI_LedgeGuard_Red'] = {'baked': True, 'files': {k: base+v+'.png' for k,v in
                                                         [('BC','Red_BC'), ('N','N'), ('ORM','ORM')]}}
modules.append(json.loads((KIT/'snow.json').read_text()))
materials['MI_Ledge_Snow'] = {'baked': True, 'files': {role: '/Game/Dink/Textures/Environment/T_Env_SnowFresh_'+role
                                                     for role in ('BC','N','ORM')}}
manifest = {'schema': 'dink-structures/1', 'modules': modules, 'integration': {'materials': materials}}
(KIT/'manifest.json').write_text(json.dumps(manifest, indent=1)+'\n')
