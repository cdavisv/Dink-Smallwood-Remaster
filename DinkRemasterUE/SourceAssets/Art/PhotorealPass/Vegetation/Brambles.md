# Thorn hedges

Sequence 90 uses the dense bush for frames 7 and 8 and the open bush for frames 9 and 10. The game repeats the meshes over the original damage rectangles. Keep the dimensions, ground pivot, bare branch asset, dark bark material and scripted contact behaviour intact.

| Variant | Canes | Thorns near / middle / far | Triangles near / middle / far |
|---|---:|---:|---:|
| Dense | 46 | 188 / 94 / 0 | 7936 / 4032 / 2276 |
| Open | 14 | 104 / 51 / 0 | 4656 / 1596 / 724 |

Rings cluster around bends and always pass through the crown. Each cane ends in two flat feet. A thorn starts inside the wood and curls back to a point. The middle mesh keeps alternating thorns. The far mesh spends more triangles on continuous loops and drops individual points. The dense far mesh grew from 1491 to 2276 triangles while its near mesh fell from 19056 to 7936.

## Rebuild and verify

Run from DinkRemasterUE. The Blender script replaces only the six hedge objects in the understory scene, writes their FBXs and updates the vegetation manifest.

```sh
v=SourceAssets/Art/PhotorealPass/Vegetation
blender -b --factory-startup --python-exit-code 1 -P "$v/src/refit_thorns.py"
python3 -I Scripts/PhotorealQA/check_bramble_exports.py
DINK_PHOTOREAL_ONLY=thorns bash Scripts/import_photoreal_art.sh
bash Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/thorn_bushes.txt" -ForceRes "-LogCmds=LogDink Verbose"
python3 -I Scripts/PhotorealQA/check_thorn_bushes.py Saved/ThornBushes
```

The export check tests each closed surface, both feet and each thorn base against its parent cane. It projects all three levels from eight headings at two elevations. Middle and far projected areas must stay within 6% of near. The absolute difference in local coverage divided by total coverage must stay below 10%.

Review the three forced levels on 58 for changes in the skyline and the openings through the hedge. Check the backlit hooks on 190. Compare the 44 sections on screens 58, 122, 124 and 190 with a prior run of the same route using `--before <folder>`. Only the previous or current near counts are accepted for the reference. Placement IDs, mesh paths, bounds and materials must agree. The walk on 58 must stop at the hedge and take damage.
