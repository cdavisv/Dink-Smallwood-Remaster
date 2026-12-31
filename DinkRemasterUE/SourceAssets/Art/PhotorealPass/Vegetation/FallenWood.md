# Fallen wood

Sequence 91 frames 2 and 3 share a hollow log. Frame 4 uses the forked branch. Frames 1 and 5 share a five-stick cluster. Keep the current family mapping, including the log's hardbox anchor. The game centres these models by their bounding box and seats the lowest point at ground level. All three detail levels use the original near bounds.

The log is a closed shell from the back of the rot pocket to the torn end. The stripped sections sink into the same bark surface. The bark and the grain at a break share a rim with separate UVs. Collars overlap their parents. The standing stumps share the two materials and the Blender file. Their export is described in [Stumps.md](Stumps.md).

## Rebuild from DinkRemasterUE

The focused export replaces nine objects and three manifest records. Check that other vegetation exports have finished before touching the shared manifest.

```bash
v=SourceAssets/Art/PhotorealPass/Vegetation
qa=Scripts/PhotorealQA
coord=Saved/Gate2Coord/unreal_turn.sh
blender -b --factory-startup -t 3 --python-exit-code 1 -P "$v/src/refit_deadwood.py"
python3 -I Scripts/scrub_private_paths.py --fix "$v"/Export/SM_Veg_{FallenLog_01,FallenBranch_Forked_01,TwigCluster_01}_LOD?.fbx "$v/Blend/VEG_deadwood.blend"
touch "$v/manifest.json"
python3 -I "$qa/check_fallen_wood_exports.py"
DINK_GPU=0 DINK_PHOTOREAL_ONLY=deadwood "$coord" bash Scripts/import_photoreal_art.sh
python3 -m unittest discover -s Scripts/tests -p 'test_fallen_wood.py'
```

The geometry check verifies closed surfaces, the log cavity, connected offshoots and five points of support in the twig cluster. It compares area and local coverage at eight headings and three elevations. The importer checks all three triangle counts, bark and end-grain slots, and absence of simple collision.

## Game review

Use a fresh folder because the scene audit appends to its files. Pass `--before` with a previous capture directory to compare all 22 placement bounds.

```bash
out=$(mktemp -d "$PWD/Saved/Deadwood-XXXXXX")
sed "s|<PROJECT>/Saved/Deadwood|$out|g" "$qa/fallen_wood.txt" > "$out/route.txt"
DINK_GPU=1 "$coord" bash "$qa/run_capture.sh" "$out/route.txt" -ForceRes "-LogCmds=LogDink Verbose"
python3 -I "$qa/check_fallen_wood.py" "$out" Saved/PhotorealPass/lighting/tools/capture.log
```

The route includes seven actors and fifteen individually placed instances. S470_P04 lies at map Y 433 and appears across the boundary on 502. S671_P64 sits entirely underwater. Screen 320 also uses the branch and twig meshes in 21 scatter instances. The cameras use offsets measured from the player after each teleport. Check the open terrain on 618, the grass on 244 and the waterline on 752. Compare all three detail levels for the eight sites with L0, L1 and L2 captures.
