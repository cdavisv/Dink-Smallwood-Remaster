"""The blue gnome (1997 pictures 571-579, people/gnome/blue: the wizard of the Snow Castle, sc-end.c / sc-wiz.c): a twin of NPC/Gnome in his
own colours. His map NPC/GnomeBlue/Textures/T_GnomeBlue_PR_Outfit_BC.png is painted by robe_paint.py (LOOK 'Gnome', twin GnomeBlue) from the
same bake; this file only holds the row `GnomeBlue` of NPC/variants.json (npc_variants.py calls row() so a full run keeps it).

    python3 -I gnome_blue.py        writes the row; then  DINK_NPC_VARIANT=GnomeBlue DINK_PHOTOREAL_ONLY=npcs Scripts/import_photoreal_art.sh
"""
import json
from pathlib import Path

NPC = Path(__file__).resolve().parent.parent / 'NPC'; NAME = 'GnomeBlue'


def row():
    rel = f'{NAME}/Textures/T_{NAME}_PR_Outfit_BC.png'
    return {'base': 'NPC/Gnome', 'base_asset': 'SK_Gnome_Photoreal', 'animation_set': 'NpcM', 'families': [],
            'what': 'the blue gnome of pictures 571-579 (people/gnome/blue): the wizard of the Snow Castle, made by sc-end.c; steel-blue hat with gold stars, navy cloak, tan sleeves',
            'placement_scale': 0.536,
            'materials': {'MI_Gnome_PR_Outfit': {'textures': {'BC': rel}}, 'MI_Gnome_PR_Gear': {'textures': {'BC': rel}}},
            'walk_bases': [570], 'build': 'Characters/Tools/gnome_blue.py'}


if __name__ == '__main__':
    path = NPC / 'variants.json'; data = json.loads(path.read_text())      # read at the last moment: other tools write this file
    data['variants'][NAME] = row(); path.write_text(json.dumps(data, indent=1) + '\n'); print('variants', len(data['variants']))
