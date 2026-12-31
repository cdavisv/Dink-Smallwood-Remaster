# Common brick hearth

Sequence 64 frame 5 shows a brown brick fireplace. The shared model serves
S038_P16, S129_P24 and S163_P23. The starting house has its own scripted
assembly and firebox. Keep that placement out of this family.

The model retains the bounds, hardbox anchor, footprint scaling, navigation,
collision and screen thresholds of SM_Fireplace_Fieldstone_PR. The hidden upper
stack sets the projection height. A low mantel clears the crossbeams in both
room scales. The arch, mortar bed, grate and fuel remain present at every level.

The face uses fired clay with lime joints. The Wear UV layer controls surface
tone including soot and variation between bricks. Logs and ash sample the
Embers atlas without emission. The iron reuses the Stonebrook yard material.
There are no additional texture packages.

Indoor light follows the separate hearth_fire sprite. Only S163_P24 has the
local position and scale correction for the new opening. Rooms 38 and 129
have no fire sprite. Check the light on the floor and the logs together.

## Rebuild and verify

From DinkRemasterUE with Blender 5.3, Unreal 5.8 and the project dependencies
installed, rebuild into a clean working copy. The importer writes the mesh
and three material packages and uses a temporary empty layout.

```bash
kit=SourceAssets/Art/Stonebrook/Refinements/BrickHearth
blender -b --factory-startup --python-exit-code 1 -P "$kit/build.py"
bash Scripts/import_brick_hearth.sh
python3 -I Scripts/tests/test_brick_hearth.py
bash Scripts/check_brick_hearth.sh
qa=Scripts/PhotorealQA
bash "$qa/run_capture.sh" "$PWD/$qa/brick_hearth.txt" -ForceRes
python3 -I "$qa/check_brick_hearth_scene.py" Saved/BrickHearth
bash "$qa/run_capture.sh" "$PWD/$qa/cottage_hearth.txt" -ForceRes
python3 -I "$qa/check_cottage_hearth.py" Saved/CottageHearth
```

Use the player view to judge the silhouette under the beams. Inspect the
underside of the arch from both sides, the iron dogs under the split logs
and the light on the back wall. Compare the three forced distances in rooms
38 and 163. The flame moves during the captures.
