# Wildflowers and planted beds

Sequence 66 uses two small wildflower clumps and a separate bed for frame 1. The first clump has nine daisies. The mixed clump has four buttercups and four daisies. Each head and its stem tip share a wind weight. All three detail levels keep the same flower count, base pivot and near bounds. The petals sample an opaque ray from T_Veg_GroundCover so the edges follow the geometry.

The bed keeps its sprite yaw. Each of two ridges carries twelve seedlings with six leaves each. The soil uses the tiling TransitionDirt material in the second slot. Keep the first slot for GroundCover. Only the foliage moves in wind.

The ground on screens 306, 309, 396 and 523 slopes away from the original anchor. The offsets in families.json lower the visual models by 3, 16, 5 and 4 cm respectively. Inspect the downhill side of S309_P02 after terrain changes.

Three more visible clumps stood in open water after shoreline smoothing. They now stand near the first grass along the bank. The art offsets in centimetres are (+552, +220) at S347_P09, (−1350, −245) at S507_P09 and (−625, −134) at S628_P01. The original placements and collision stay in place. The close-up cameras follow these clumps. Review their position again if the banks change.

## Rebuild from DinkRemasterUE

Finish other vegetation exports first. This operation updates three records in the shared manifest and nine objects in VEG_ground.blend. The focused import uses the installed materials.

```bash
v=SourceAssets/Art/PhotorealPass/Vegetation
qa=Scripts/PhotorealQA
coord=Saved/Gate2Coord/unreal_turn.sh
blender -b --factory-startup -t 3 --python-exit-code 1 -P "$v/src/refit_flowers.py"
python3 -I Scripts/scrub_private_paths.py --fix "$v"/Export/SM_Veg_Flower*_LOD?.fbx "$v/Blend/VEG_ground.blend"
touch "$v/manifest.json"
python3 -I "$qa/check_flower_exports.py"
DINK_GPU=0 DINK_PHOTOREAL_ONLY=flowers "$coord" bash Scripts/import_photoreal_art.sh
python3 -m unittest discover -s Scripts/tests -p 'test_wildflowers.py'
```

| Model | Near triangles | Middle | Far | Switch distances |
| --- | ---: | ---: | ---: | --- |
| Daisies | 2,574 | 1,044 | 522 | 4.7 and 9.5 m |
| Mixed | 1,904 | 800 | 400 | 4.7 and 9.5 m |
| Planted bed | 4,992 | 2,112 | 768 | 10 and 20 m |

Distances assume a 90 degree horizontal field of view at 16∶9. The export check compares projected foliage at eight headings and three elevations through the source alpha mask. For the bed it excludes soil and compresses horizontal coordinates by six to fit both rows. The area and local coverage tolerances are 8%. A second check samples soil height under each seedling in the exported triangles.

## In-game review

Use a fresh output directory because the audit appends scene records. Pass a previous survey directory with `--before` to compare bounds, assignments and scatter totals.

```bash
out=$(mktemp -d "$PWD/Saved/Flowers-XXXXXX")
sed "s|<PROJECT>/Saved/Flowers|$out|g" "$qa/wildflowers.txt" > "$out/route.txt"
DINK_GPU=1 "$coord" bash "$qa/run_capture.sh" "$out/route.txt" -ForceRes "-LogCmds=LogDink Verbose"
python3 -I "$qa/check_wildflowers.py" "$out" Saved/PhotorealPass/lighting/tools/capture.log
```

Expect 18 gameplay cameras, 25 placement views, 18 fixed-camera detail comparisons and three wind views. Check the mixed and white clumps together on screen 320, the six neighbouring beds on 437 and the single bed on 683. Screens 396, 520 and 563 have extra waits for the outer patches to load. The scatter count includes repeated observations as the route streams adjacent terrain.
