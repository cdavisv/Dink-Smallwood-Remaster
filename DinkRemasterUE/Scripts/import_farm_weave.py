"""Import or verify both woven props in an isolated Unreal project."""
from pathlib import Path
import sys

import unreal

ROOT = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
sys.path.insert(0, str(ROOT / 'Scripts'))
from checked_oak_mesh import run

BASE = '/Game/Dink/Props/Stonebrook/'
run(kit='FarmWeave', mode_key='DINK_WEAVE_MODE',
    donor={'SM_Basket_Wicker_01': BASE + 'PhotorealBasketV1/',
           'SM_FeedSack_Jute_01': BASE + 'PhotorealFeedSackV1/'},
    destination=BASE + 'FarmWeave/', material_dir='/Game/Dink/Photoreal/Props/',
    report_name='farm_weave')
