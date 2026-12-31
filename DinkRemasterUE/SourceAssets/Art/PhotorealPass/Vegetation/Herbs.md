# Roadside herbs

Sequence 65 frame 2 uses the three nettle stems. Frames 4–6 use the seed-bearing plantain or broad-leaved dock. The three family meshes also appear as environment scatter and as replacements in authored scenes. All nine models keep the original near bounds, the GroundCover atlas and the original wind channel layout.

The two seed heads, eleven plantain leaves, eight dock leaves and eighteen pairs of nettle leaves stay in place at all three detail levels. Young and weathered plantain leaves use different atlas tiles. Leaf bases share the flutter and phase of their stalk. The two-sided alpha mask carries the holes and leaf teeth. The foliage importer applies the ground-cover distance thresholds, 4.7 and 9.5 metres at 90° horizontal field of view and 16:9.

S244_P35 uses a placement offset of 19 cm east and 50 cm north in families.json to clear the fork of S244_P07. This moves the visible plant alone. Keep both scripted family bindings enabled.

## Rebuild from DinkRemasterUE

The focused export updates only the nine weed objects in VEG_ground.blend and three manifest records. The shared file also references Terrain/TransitionDirt. Finish other vegetation exports before updating the timestamp on the shared manifest.

```bash
v=SourceAssets/Art/PhotorealPass/Vegetation
qa=Scripts/PhotorealQA
coord=Saved/Gate2Coord/unreal_turn.sh
blender -b --factory-startup -t 3 --python-exit-code 1 -P "$v/src/refit_herbs.py"
python3 -I Scripts/scrub_private_paths.py --fix "$v"/Export/SM_Veg_Weed_*_LOD?.fbx "$v/Blend/VEG_ground.blend"
touch "$v/manifest.json"
python3 -I "$qa/check_herb_exports.py"
DINK_GPU=0 DINK_PHOTOREAL_ONLY=herbs "$coord" bash Scripts/import_photoreal_art.sh
python3 -m unittest discover -s Scripts/tests -p 'test_roadside_herbs.py'
```

The export test samples each surface through the BC alpha mask and projects it in eight directions at three elevations. Its area and local coverage limits are both 8%. This measures the model with the source mask. Check mip filtering and wind in the game. The near and distant budgets are 1,600 and 300 triangles per plant.

## In-game review

Use a fresh directory so the appending scene audits each contain one record. Join the survey and detail scripts in order. The survey sets up the camera, lighting and wind. The detail script exits after the last view.

```bash
out=$(mktemp -d "$PWD/Saved/Herbs-XXXXXX")
cat "$qa/roadside_herbs.txt" "$qa/roadside_details.txt" | sed "s|<PROJECT>/Saved/Herbs|$out|g" > "$out/route.txt"
DINK_GPU=1 "$coord" bash "$qa/run_capture.sh" "$out/route.txt" -ForceRes "-LogCmds=LogDink Verbose"
python3 -I "$qa/check_roadside_herbs.py" "$out" Saved/PhotorealPass/lighting/tools/capture.log
```

The 113 screens have 428 source records. Expect 402 regular plants and eight more after changing vision on 378, 379, 477, 478 and 666. The pigpen, town exterior and fields replace sixteen records on 407, 439 and 471. S440_P05 and S469_P24 lie beyond their source screens. The checker counts environment observations separately because one scatter instance may be visible from several screens.

For the initial migration use `--before` with the previous meshes and previous site of S244_P35. For later comparisons use a baseline with the current placement. Inspect the fixed cameras `fork` and `roots` at the waterline. The close camera follows the dock, so its framing relative to the branch changes. Check six forced detail sequences and the three gust views. Grass or water may obscure low leaves. If the environment counts differ, check for the screen-entry event before the scene audit. Screen 695 uses four separate waits to give the streaming system several frames to settle under heavy disk load.
