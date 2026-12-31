# Dungeon torch ironwork

The bracket, ash handle and wrapped head come from the original three mesh
levels in `../_build/bake/SM_Prop_Torch_Wall_01.blend`. Their atlas UVs and
the private baked material stay together, including the hot embers in the cloth.
The original asset remains available for other uses.

The flat smoke sheet was 3.5 mm thick in places. It disappeared into the wall
above the bracket. The new shield stands 12.2 mm out from the mount, with a
raised rim, an outward curl and four forged pins that reach 8.5 mm back into
the stone. The shield shares the hangers’ worn iron material. Its studs have
no collision. The mounting pivot, gameplay wall, and flame socket are unchanged.

## Rebuild from DinkRemasterUE

Use Blender 5.3 and Unreal 5.8. The source script exports each mesh at the
mounting pivot, then separates the three levels for inspection. The scripts
use the lantern kit’s portable metadata helper and existing material packages.

```bash
kit=SourceAssets/Art/PhotorealPass/Props/TorchIron
blender -b --factory-startup --python-exit-code 1 -P "$kit/build.py"
bash Scripts/build.sh
bash Scripts/import_torch_iron.sh
bash Scripts/import_wall_torch.sh
bash Scripts/check_torch_iron.sh
python3 -m unittest discover -s Scripts/tests -p test_wall_torch.py
```

The room light illuminates the masonry on channel 0. The torch receives the
room fill on channel 1 and a short shadowless reflection on channel 2. The
reflection has a radius of 148 cm and does not illuminate Dink or the walls.

The flame uses one translucent sheet that turns around its vertical axis in
the vertex shader. Local X points up. Its lowest 8% overlaps the charred
linen because the nominal socket sits about 1.5 cm above the ragged tip.
Phase varies by world position. The two smaller tongues lift independently.
Lanterns and candle holders retain their own flame material.

Run the [room checks](../../../../../Scripts/PhotorealQA/README.md#dungeon-wall-torches)
after importing. Inspect the studs against the stone and the foot of the fire
at all three detail levels. The numbered close-ups show how the flame changes
over time. The check in room 38 covers the existing hanging lantern.
