"""Restore the stream after a base field or exterior kit reimport."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT/'SourceAssets/Art/StonebrookFields/WaterPlants'
ART = ROOT/'Content/Dink/Data/Art'


def fit(field, yard):
    if field['screen'] != 471 or yard['screen'] != 439:
        raise ValueError('Expected Stonebrook stream and farmhouse')
    plants = json.loads((KIT/'art_manifest.json').read_text())['assets']
    track = json.loads((KIT/'track_manifest.json').read_text())
    for name, record in plants.items():
        row, = [p for p in field['elements'] if p['name']==record['origin']+'_Grass']
        if row['collision'] or row['world_cm'][2] != -80 or row['mesh'].split('.')[-1] not in ('SM_Grass_Meadow_01',name):
            raise ValueError('Unexpected stream plant '+row['name'])
        row.update(mesh=record['content_path']+'.'+name,scale=[1,1,1],can_affect_navigation=False)
    path = track['content_path']+'.'+track['name']
    old = 'SM_Path_Earth_8m_01'
    sections = [row for row in yard['elements'] if row['name'].startswith('DirtPath')]
    labels = [p['name'] for p in sections]
    if labels not in (['DirtPath0','DirtPath1'],['DirtPath0']):
        raise ValueError('Expected the two original sections or one fitted track')
    for row in sections:
        if row['collision'] or row['rotation_deg'] != [0,90,0] or row['mesh'].split('.')[-1] not in (old,track['name']):
            raise ValueError('Unexpected gate section')
    if len(sections)==2:
        yard['elements'].remove(sections[1])
    sections[0].update(mesh=path,scale=[1,1,1],can_affect_navigation=False)
    asset, = [row for row in yard['assets'] if row['mesh'].split('.')[-1] in (old,track['name'])]
    asset.update(mesh=path,expected_size_cm=[round(v*100,4) for v in track['dimensions_m']],expected_lods=1)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    args=parser.parse_args()
    paths=[ART/'stonebrook_fields_471.json', ART/'stonebrook_exterior.json']
    rows=[json.loads(p.read_text()) for p in paths]
    fit(*rows)
    for path, data in zip(paths,rows):
        if data!=json.loads(path.read_text()):
            if not args.write:
                raise ValueError('Stream refit required for '+path.name)
            path.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
