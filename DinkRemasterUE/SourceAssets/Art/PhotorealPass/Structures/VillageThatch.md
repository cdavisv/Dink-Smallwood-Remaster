# Village thatch

Seven small cottages, three long cottages and two houses with projecting wings share three roof meshes. The original layout, chimneys and separate doors are in the Stonebrook and Misc kits. The [roof builder](tools/village_thatch.py) reads those Blender files and replaces the old slopes and ridge bindings in memory. The checked-in FBXs contain the finished roofs. Opening the base scene alone shows the earlier slopes.

The fieldstone houses use the [Stonebrook 440](../../Stonebrook440/README.md) reed profile and material. The pitch is measured up from the lip in metres. UVs follow a two-metre repeat along the eaves and slope. The FBX keeps its old thatch slot name. The material override in the kit manifest binds that slot to `MI_S440_Thatch`. Keep the shader and its textures installed when refreshing the meshes.

## Generate and import

From the Unreal project directory, run the following after any export of the original house shells. Use a closed editor so the old mesh packages can be replaced.

```bash
set -e
kit=SourceAssets/Art/PhotorealPass/Structures
blender -b --factory-startup -t 3 --python-exit-code 1 -P "$kit/tools/village_thatch.py"
for pair in Stonebrook/Small Stonebrook/Large Misc/LShape; do
    DINK_KIT="Structures/${pair%/*}" DINK_KIT_FOLDER=Structures \
        DINK_KIT_MESH_ONLY=1 DINK_KIT_ONLY="SM_Cottage_Thatched_${pair#*/}_PR" \
        bash Scripts/import_town_exteriors.sh
done
bash Scripts/set_camera_bodies.sh
python3 -m unittest discover -s Scripts/tests -p 'test_village*.py'
```

All three meshes use the drawn triangles for the outdoor camera. The camera step restores this setting after import. Movement follows the original map. The three roof sections on the L-shaped house share the 60,000-triangle building target. Keep the rounded lip, forking ridge and chimney outline when adjusting the sampling rate.

## Verify at the play camera

Save any previous `Saved/Village` results outside that directory. Keep the earlier walk folders together for the optional `--before` comparison. From the same directory run

```bash
bash Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/village_cottages.txt" -ForceRes
python3 -I Scripts/PhotorealQA/check_village_cottages.py
```

Compare the rafter ends and door surround on 274, the joint between the lower slopes on 350 and 734, and the crossed hazel rods below the chimney on 409. Use the adjoining views on 437 and 469 to check that the silhouette holds at distance. Check all six indoor arrivals before signing off.

## Blender validation

The L-shaped entry in `Misc/validation.json` covers the mesh in memory after the roof pass. Its `postprocess` and `blender` fields identify the build step and validator version for that entry. The rest of that report covers the base kit. To check the L-shaped entry again, run this in Blender immediately after the export while the Misc file is still open. Use the repository’s `tools/blender` directory on the Python path.

```python
from dinkasset.validate import validate_scene
result = validate_scene(only=['SM_Cottage_Thatched_LShape_PR'])
entry, = result['assets']
print(entry['tris_per_lod'], entry['errors'], entry['warnings'])
```

Use the individual asset result when updating the kit report. Update the summary totals in both files and retain unrelated kit findings. The test checks each count against the triangles in the FBX.

## Dink’s home on screen 439

[The home builder](tools/home_thatch.py) reads the three Stonebrook Blender files. Run it after generating the intact, burning and burnt cottages. It replaces the stepped pitches in memory. The final meshes retain their original collision hulls, the broken roof timbers and the ember bed. The panels of the long walls use fewer triangles so the three houses fit the same 60,000 triangle budget as the village.

The home shares the 440 reed shader. Vertex alpha records the amount of surviving straw. Keep alpha at one on ordinary thatch. The front opening sits below the bindings and the three smaller scorch marks follow the other fires. The final state cuts the bindings with the slope, leaving the west end under a blackened comb. Keep the original slot names for all three detail levels. The kit maps the third slot to the shared material on import.

From DinkRemasterUE, run the following commands to rebuild just this set.

```bash
blender -b --factory-startup -t 3 --python-exit-code 1 -P SourceAssets/Art/PhotorealPass/Structures/tools/home_thatch.py
bash Scripts/import_thatch_weathering.sh
for suffix in '' _Burning _Burnt
do
    DINK_KIT_FOLDER=Structures DINK_KIT_MESH_ONLY=1 DINK_KIT=Structures/Stonebrook \
        DINK_KIT_ONLY="SM_Cottage_Stonebrook_PR${suffix}" bash Scripts/import_town_exteriors.sh
done
bash Scripts/set_camera_bodies.sh
python3 -m unittest discover -s Scripts/tests -p 'test_home_thatch.py'
bash Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/cottage_fire.txt" -ForceRes
python3 -I Scripts/PhotorealQA/check_cottage_fire.py
```

Review the three overhead views together. Check that the chimney stays seated, the opening shows burning rafters and the west remnant has a dark exposed edge. Check the porch from the yard, the fallen door and the return to the undamaged house. The same material also appears on the 440 farm and the village roofs.

### Front path on screen 439

The home builder replaces the six loose blocks with eight flagstones. Each outline
in `FLAGS` uses centimetres from the centre of the doorway, measured east and
out into the yard. Leave room for the grass on the west and the open door above
the first course. The earth skirt and threshold come from the original master.

The eight stones use the existing two-metre `MI_Struct_FieldBoulder` surface.
Keep its slot after the other materials, including the ember slot in vision 1.
The red vertex channel darkens the edges and carries ash out from the burnt door.
On the ruin, cut and cap the roof before changing the vertex count on the ground.
The roof cut is sensitive to mesh order.

The home tests read back the three exported detail levels for all three states.
Inspect the ground and overhead views in [the starting house checks](../../../../Scripts/PhotorealQA/README.md#starting-house).
