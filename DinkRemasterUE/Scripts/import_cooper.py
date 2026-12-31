"""Install the smashed oak barrel in a clean project, or check it on disk."""
import sys
from pathlib import Path

import unreal

ROOT = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
sys.path.insert(0,str(ROOT/'Scripts'))
from checked_oak_mesh import run

YARD = '/Game/Dink/Materials/Stonebrook440/'
run(kit='Cooper', mode_key='DINK_COOPER_MODE',
    donor='/Game/Dink/Photoreal/Unclaimed/', destination='/Game/Dink/Props/Stonebrook/Cooper/',
    material_dir=YARD,
    report_name='cooper')
