# Hanging vines and exposed roots

Sequence 80 frames 21 and 22 use forked canes with sparse leaves. Eleven actors grow down the masonry on screens 73, 105, 106, 137, 169 and 202. The four instances on the open ridge of screen 244 grow from the ground. Preserve the original card positions, collision and script records. The hanging_vines family in families.json stores the visual offsets in centimetres and the scale as a fourth value.

| Form | Outward direction in Unreal | Leaves | Near triangles | Middle | Far |
| --- | --- | ---: | ---: | ---: | ---: |
| 01 to 04 | +Y, −Y, +X, −X respectively | 72 | 4852 | 2022 | 858 |
| 05 and 06 | Up from the soil | 57 | 4472 | 1962 | 866 |

The bark section uses MI_Veg_DarkBark. The leaf section uses the two-sided MI_Veg_GroundCover atlas. The wood stays still. Each leaf bends from a pinned base and keeps its wind phase at all three detail levels.

## Rebuild

Run from DinkRemasterUE. The isolated Blender pass edits the vine objects in VEG_under.blend and their rows in the vegetation manifest. The full understory build uses the same geometry generator.

```bash
v=SourceAssets/Art/PhotorealPass/Vegetation
qa=Scripts/PhotorealQA
coord=Saved/Gate2Coord/unreal_turn.sh
blender -b --factory-startup -t 3 --python-exit-code 1 -P "$v/src/refit_vines.py"
python3 -I Scripts/scrub_private_paths.py --fix "$v"/Export/SM_Veg_HangingVines_*_LOD?.fbx "$v/Blend/VEG_under.blend"
DINK_GPU=0 DINK_PHOTOREAL_ONLY=vines "$coord" bash Scripts/import_photoreal_art.sh
OPENBLAS_NUM_THREADS=1 python3 -m unittest discover -s Scripts/tests -p 'test_vines.py'
```

## Field review

```bash
out=$(mktemp -d "$PWD/Saved/Vines-XXXXXX")
sed "s|<PROJECT>/Saved/Vines/|$out/|g" "$qa/vines.txt" > "$out/route.txt"
DINK_GPU=1 "$coord" bash "$qa/run_capture.sh" "$out/route.txt" -ForceRes "-LogCmds=LogDink Verbose"
cp Saved/PhotorealPass/lighting/tools/capture.log "$out/run.log"
python3 -I "$qa/check_vines.py" "$out" "$out/run.log"
```

Review the 58 captures in pairs from the front and side, at normal play distance, under wind on the ridge and at each forced detail level. Inspect the curve at S137_P15 closely. The checker intersects that corner’s stone mesh because the bounding box includes open air. Straight walls use their bounds. The outdoor check samples the landform at the central root and all four outer tips using Unreal’s Catmull-Rom interpolation. Keep each tip at least 2 cm under the slope across all three levels. S244_P57 needs a 20 cm downward offset to clear the downhill edge.

For the initial migration, add `--before` followed by the directory from the same route on the old two-mesh build. This also checks the original family, locations and surface elevations.
