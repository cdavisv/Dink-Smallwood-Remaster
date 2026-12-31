# Stonebrook and woodland shrubs

The four shrubs follow sequence 179. Large and small plants share the ovate leaf sprays. Medium and wide plants use lobed leaves. All four use the installed `MI_Veg_Shrub` and `MI_Veg_DarkBark` materials. Keep the original placement anchors, including the card anchor for the low medium plant.

| Frame | Family | Width × depth × height in metres | Triangles near / middle / far |
|---|---|---|---|
| 1 | bush_round_large | 2.59 × 2.30 × 1.82 | 7654 / 3582 / 922 |
| 2 | bush_round_medium | 2.21 × 2.00 × 0.89 | 3860 / 1776 / 514 |
| 3 | bush_wide | 3.52 × 2.72 × 1.43 | 7492 / 3440 / 914 |
| 4 | bush_small | 1.78 × 1.66 × 1.35 | 3816 / 1672 / 491 |

Each level uses the same outer dimensions and ground pivot. The closest level bends selected outer sprays and uses tapered forks on bare branches. At middle distance only the main dry shoots remain. The far level keeps the main stems, larger clusters and two bare shoots connected to surviving stems that mark the edge of the wide plant.

Both lower levels start with the same spray centres as the full mesh. The generator selects widely spaced centres first and favours crossed leaves over coincident planes. It enlarges each spray around its bent centre, with less growth at the bounds. This keeps open gaps between branches as the camera pulls away. The importer uses the standard kit distances of 10 and 20 metres at 90 degrees horizontal and 16:9.

## Rebuild and review

From DinkRemasterUE with the existing vegetation kit installed, close the editor before importing. The Blender script replaces just the twelve shrub meshes in the broadleaf file, exports the FBXs and updates the four manifest entries.

```sh
blender -b --factory-startup -t 3 --python-exit-code 1 -P SourceAssets/Art/PhotorealPass/Vegetation/src/refit_shrubs.py
blender -b --factory-startup -t 3 --python-exit-code 1 -P Scripts/PhotorealQA/check_shrub_exports.py
DINK_PHOTOREAL_ONLY=shrubs bash Scripts/import_photoreal_art.sh
python3 -I -m unittest discover -s Scripts/tests -p test_shrubs.py
bash Scripts/PhotorealQA/run_capture.sh "$PWD/Scripts/PhotorealQA/shrubs.txt" -ForceRes
python3 -I Scripts/PhotorealQA/check_shrubs.py
```

Repeat the import in a fresh process to check persisted geometry and materials. The report in `Saved/PhotorealPass/import_photoreal.json` should give four unchanged meshes, the triangle counts above and an empty `canopy_updated` list.

Review the hillside on 183 for ground contact at the visible shrub base. Screen 372 uses a dry approach from map pixel (132, 122). Screen 599 shows all four silhouettes. Keep the coincident actors on 427 and all three scripted bushes on 446. Camera fading is off during close inspection. On 299 the isolated views lift the plants 45 m and force each detail level from five fixed angles per plant. Inspect the gaps between sprays and the outer outline at each transition. Restore automatic detail and camera fading after the shots.


The capture produces 101 images at 1280 × 720. The checker compares 20 views at each reduced level with the corresponding near view. It measures the area of the dark plant against the sky and checks how much the coverage shifts in 8 × 8 pixel blocks. The front view excludes terrain below the base. Review any local gaps and visible jumps as well as the averages. Run at the standard resolution with the route’s fixed wind and weather.
