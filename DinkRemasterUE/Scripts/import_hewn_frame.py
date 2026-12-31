"""Import the three limewash bays in an isolated project, then check the saved packages."""
from pathlib import Path
import sys

import unreal

ROOT = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
sys.path.insert(0, str(ROOT / 'Scripts'))
from checked_oak_mesh import run

run(kit='HewnFrame', mode_key='DINK_FRAME_MODE',
    donor='/Game/Dink/Kits/Stonebrook/',
    destination='/Game/Dink/Kits/Stonebrook/Refinements/HewnFrame/',
    material_dir='/Game/Dink/Materials/Shared/', report_name='hewn_frame')
