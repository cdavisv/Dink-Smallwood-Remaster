"""Import the dining table and chair in an isolated project, then check the saved packages."""
from pathlib import Path
import sys

import unreal

ROOT = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
sys.path.insert(0, str(ROOT / 'Scripts'))
from checked_oak_mesh import run

run(kit='DiningOak', mode_key='DINK_DINING_MODE',
    donor='/Game/Dink/Props/Stonebrook/PhotorealPropsV1/',
    destination='/Game/Dink/Props/Stonebrook/DiningOak/',
    material_dir='/Game/Dink/Materials/ShopShelves/', report_name='dining_oak')
