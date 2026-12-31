"""Import the cottage bed into an isolated project or check the saved package."""
from pathlib import Path
import sys

import unreal

ROOT = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
sys.path.insert(0, str(ROOT / 'Scripts'))
from checked_oak_mesh import run

run(kit='CottageBeds', mode_key='DINK_BEDS_MODE',
    donor='/Game/Dink/Props/Stonebrook/PhotorealPropsV1/',
    destination='/Game/Dink/Props/Stonebrook/CottageBeds/',
    material_dir={'MI_Joinery_Oak': '/Game/Dink/Materials/ShopShelves/',
                  'MI_Prop_Linen': '/Game/Dink/Photoreal/Props/',
                  'MI_Stonebrook_Linen': '/Game/Dink/Materials/Stonebrook/'},
    report_name='cottage_beds')
