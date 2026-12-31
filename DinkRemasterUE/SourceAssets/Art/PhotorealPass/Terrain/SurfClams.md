# Surf clams

The two beach frames in sequence 92 resolve to three patches of surf clams. They use the original scatter material, both halves of the pearl interior bake and the complete exterior on the right of the atlas. The closed shells have a raised shoulder and a narrow seam. Each open valve has a continuous nacre floor and rounded lip. Extra segments on the lip taper down to a smaller ring on the underside. The foot lies at the base of the patch. Keep the placement scale at 1.5.

| Patch | Closed shells | Open pairs | Near triangles | Far triangles |
|---|---:|---:|---:|---:|
| A | 3 | 1 | 1392 | 796 |
| B | 2 | 2 | 1440 | 872 |
| C | 2 | 1 | 1056 | 616 |

## Rebuild

Run from DinkRemasterUE with the source scene and all three shell FBXs hydrated. The targeted Blender pass keeps the original single shells and both sea stars in the scene. The importer uses the existing MI_Scatter_Clam. Ordinary scatter imports cover the pebble meshes.

```sh
blender -b --factory-startup --python-exit-code 1 -P SourceAssets/Art/PhotorealPass/Terrain/tools/scatter_clusters.py -- --clams
python3 -I Scripts/PhotorealQA/check_surf_clams.py
DINK_PHOTOREAL_ONLY=clams bash Scripts/import_photoreal_art.sh
python3 -m unittest discover -s Scripts/tests -p test_surf_clams.py
```

The generator checks nonadjacent triangles for intersections before export. The FBX checks cover closed surfaces, outward winding, the sand contacts, pearl depth, UVs, patch bounds and silhouette overlap at two levels. The importer checks triangle counts, a single material section and no collision.

## Inspect in Unreal

```sh
qa=Scripts/PhotorealQA
bash "$qa/run_capture.sh" "$PWD/$qa/surf_clams.txt" -ForceRes "-LogCmds=LogDink Verbose"
python3 -I "$qa/check_surf_clams.py" Saved/SurfClams
```

Inspect the paired valves from above and at sand level. Check that the bowl has a pearl floor, the two halves sit separately and the rim stays rounded. Compare both forced detail levels with the automatic play view. The 16:9 capture checker samples the seven closed shells and rejects a change in mean brightness of 10% or more at the detail switch. On screens 483 and 727 the tide can cover part of the patch. The foot is flat, so each valve can sit at a slightly different depth on a slope. Add `--before <reference folder>` to compare the eleven patches with a previous capture on these four screens.

To cover all 66 placements, including the two individual actors on 688 and 720, run the longer survey. It starts with the same detail views.

```sh
python3 -I "$qa/check_surf_clams.py" --write-survey Saved/SurfClamSurvey.txt
bash "$qa/run_capture.sh" "$PWD/Saved/SurfClamSurvey.txt" -ForceRes "-LogCmds=LogDink Verbose"
python3 -I "$qa/check_surf_clams.py" Saved/SurfClams --survey
```
