# Meadow grass

The three grass clumps dress dry ground for sequence 65 frame 1 and appear in scattered vegetation. The 35 water placements retain their stream plant. The new meshes use the same pivots, bounds and GroundCover material. The `grass_tall` family applies 16 visual height corrections. Ten clumps sat above the soil and six were deeply buried. The exposed sand at S602_P01 lies 24.3 cm below zero. Sample the signed landform grid there because the scene survey clamps negative heights to zero. Preserve their original gameplay positions, horizontal coordinates and collision.

| Clump | Height | Main blades | Near triangles | Middle | Far |
| --- | ---: | ---: | ---: | ---: | ---: |
| Upright 01 | 41.3 cm | 18 | 668 | 192 | 63 |
| Seeding 02 | 101.7 cm | 18 | 982 | 234 | 93 |
| Low 03 | 27.0 cm | 20 | 764 | 218 | 72 |

Each group has a folded central blade and shorter neighbours. A single curved ribbon represents the group at far detail. Each of the six tall stems carries nine grains with fine awns up close. The coarser meshes combine them into a pointed ear. Dry litter stays still at the base. The screen size thresholds correspond to about 4.7 m and 9.5 m for an unscaled mesh at 90° horizontal FOV and 16:9.

## Rebuild

Run from DinkRemasterUE. The focused Blender script replaces just the nine clump objects in the shared VEG_ground file. Wait for other vegetation exports to finish before updating the manifest timestamp.

```bash
v=SourceAssets/Art/PhotorealPass/Vegetation
qa=Scripts/PhotorealQA
coord=Saved/Gate2Coord/unreal_turn.sh
blender -b --factory-startup -t 3 --python-exit-code 1 -P "$v/src/refit_tufts.py"
python3 -I Scripts/scrub_private_paths.py --fix "$v"/Export/SM_Veg_Grass_Meadow_*_LOD?.fbx "$v/Blend/VEG_ground.blend"
touch "$v/manifest.json"
OPENBLAS_NUM_THREADS=1 python3 -I "$qa/check_tuft_exports.py"
DINK_GPU=0 DINK_PHOTOREAL_ONLY=tufts "$coord" bash Scripts/import_photoreal_art.sh
OPENBLAS_NUM_THREADS=1 python3 -m unittest discover -s Scripts/tests -p 'test_tufts.py'
```

The FBX check covers all nine meshes. It checks the padded UV strips, pinned roots, blade counts, phase groups, seed heads and alignment of the main tips. It measures the sum of projected triangle areas before self-occlusion from eight angles at three elevations. Keep that change below 18% from the near mesh. Inspect the actual silhouettes and shadows in the game.

## Field review

Use a fresh directory for 39 scene surveys and 94 images. Check all 59 dry grass placements, including the four placed as instances. The route adds 14 game views, three wind views and six comparisons at all three detail levels. Screen 244 includes a short rosette against stone and a tall clump behind a ledge. Check the exposed seed heads for disconnected grains in the breeze. Screen 604 repeats the comparisons on a second set of plants.

```bash
out=$(mktemp -d "$PWD/Saved/Tufts-XXXXXX")
sed "s|<PROJECT>/Saved/Tufts/|$out/|g" "$qa/tufts.txt" > "$out/route.txt"
DINK_GPU=1 "$coord" bash "$qa/run_capture.sh" "$out/route.txt" -ForceRes "-LogCmds=LogDink Verbose"
cp Saved/PhotorealPass/lighting/tools/capture.log "$out/run.log"
python3 -I "$qa/check_tufts.py" "$out" "$out/run.log"
```

For the initial migration add `--before` with the directory captured using the previous meshes before the height adjustments. The comparison checks variants, materials, locations, bounds and the 16 recorded vertical shifts. Neighbouring screens may see the same scatter, so the total counts observations.
