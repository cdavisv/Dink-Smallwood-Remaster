# Sawn stumps

The original sequence 32 frames 11, 12 and 13 resolve through the existing tree_stump family. Its two variants retain their original footprint, top elevation, pivot and yaw. Roots reach 52 cm below the trunk pivot on slopes. The extra depth changes the height of the full mesh bounds. Keep `ground` set to `pivot`.

Both trunks share vertices with the cut face at the lip. The annual rings follow the same disc at all three detail levels. The six or five main roots each taper into the ground. Three forked roots and the clusters of bracket fungi keep their places in every model. The moss comes from the bark texture. The two existing deadwood materials also serve the fallen log.

## Rebuild from DinkRemasterUE

The focused Blender export replaces only the six stump objects in VEG_deadwood.blend and updates the corresponding manifest records. Keep the generated FBXs and the Blender file together. Scrub machine paths before importing, then write the manifest last so the vegetation importer recognises the completed export.

```bash
v=SourceAssets/Art/PhotorealPass/Vegetation
qa=Scripts/PhotorealQA
coord=Saved/Gate2Coord/unreal_turn.sh
blender -b --factory-startup -t 3 --python-exit-code 1 -P "$v/src/refit_stumps.py"
python3 -I Scripts/scrub_private_paths.py --fix "$v"/Export/SM_Veg_Stump_0?_LOD?.fbx "$v/Blend/VEG_deadwood.blend"
touch "$v/manifest.json"
python3 -I "$qa/check_stump_exports.py"
DINK_GPU=0 DINK_PHOTOREAL_ONLY=stumps "$coord" bash Scripts/import_photoreal_art.sh
python3 -m unittest discover -s Scripts/tests -p 'test_tree_stumps.py'
```

The export check tests closed surfaces, placement of every fork and fungus, the length and depth of the buried tips, and the silhouette above level ground from eight directions at three elevations. Keep each distance model within 6% of the projected area of the near mesh and 10% summed local coverage difference. The importer checks the material slots, all three triangle counts and the absence of simple collision.

## In-game survey

Use a fresh directory for each capture because the scene audit appends rows. The optional `--before` argument takes a previous survey directory. It compares each assignment, XY bounds, pivot elevation and top, accounting for the earlier 18 cm root depth.

```bash
out=$(mktemp -d "$PWD/Saved/Stumps-XXXXXX")
sed "s|<PROJECT>/Saved/Stumps|$out|g" "$qa/tree_stumps.txt" > "$out/route.txt"
DINK_GPU=1 "$coord" bash "$qa/run_capture.sh" "$out/route.txt" -ForceRes "-LogCmds=LogDink Verbose"
python3 -I "$qa/check_tree_stumps.py" "$out" Saved/PhotorealPass/lighting/tools/capture.log
```

The route visits 25 screens with 41 placement actors and five instances. An additional record S215_P10 is outside the map at x = 694. The instances on 184, 523 and 654 use measured offsets from the player. Inspect the bare ground on 181 and 184 first. Look for detached shadows in the two low views on each of six slopes. The terrain test samples a disc containing the root ends at every heading from the landform grid. Review the three forced levels on 11 stumps and check the rim from above on 180.
