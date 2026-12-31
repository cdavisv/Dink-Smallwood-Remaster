# Shop shelves

The original pictures in `ImportData/sprites` distinguish a stocked cupboard from four views of unstocked shelving. The 24 visible placements use four meshes.

| Sequence and frame | Model | Count |
| --- | --- | ---: |
| 64/1 | Paneled cupboard with 21 corked vessels | 12 |
| 459/1 | Backed case with a 102 cm display board | 1 |
| 459/2 and 459/3 | Short case facing into the aisle at opposite angles | 4 |
| 459/4 | Open rack with diagonal bracing | 7 |

The two additional 64/1 records on screens 408 and 533 only control collision. They must stay invisible even with vision 1 active.

## Construction

`build.py` uses millimetres, with the front facing Blender −Y. It emits three detail levels and one convex query hull per case. The long grain follows the length of each member. The ends, fittings and glazed vessels use separate parts of the same 2048 px material. `joinery.py` builds all three maps from a fixed seed. The nearest mesh has at most 18,984 triangles and the tallest trim reaches 258 cm, below the 264 cm beams.

Keep both shelf class rows in `families.json`. The frame rows use `class_blocker` to preserve the original walking footprint. Keep the script allowance for the three talk or hit targets in rooms 2 and 3. The visual offsets in rooms 33, 34, 195, 225 and 226 leave space for other furniture.

## Display items

The shelves contain no built-in weapons. Screens 228 and 229 use the original placed tools and bombs. The fourth value in a tool offset scales the model so its turned handle fits on the board. The 420/1 row remains limited to placements so dropping a bomb still uses the normal sprite.

| Screen | Board height | Origins |
| --- | --- | --- |
| 228 | 14.3 cm | P28 and P29, hammers |
| 228 | 102 cm | P40 through P42, bombs |
| 228 | 156 cm | P27, axe |
| 228 | 209 cm | P25 and P26, axes |
| 229 | 77.2 cm | P14, axe |

## Rebuild and check

Run from `DinkRemasterUE` with the editor closed. The importer only writes the kit packages. The frame bindings live in the existing art data.

```sh
src=SourceAssets/Art/ShopShelves
blender -b --factory-startup --python-exit-code 1 -P "$src/build.py"
python3 -I Scripts/scrub_private_paths.py --fix "$src"/ShopShelves.blend "$src"/Export/*.fbx "$src"/Textures/*.png
bash Scripts/build.sh
bash Scripts/import_shop_shelves.sh
python3 -I Scripts/scrub_private_paths.py --fix Content/Dink/{Materials,Textures,Kits}/ShopShelves/*.uasset
python3 -m unittest discover -s Scripts/tests -p test_shop_shelves.py
bash Scripts/test.sh 'Dink.Art.Family.+Dink.Gameplay.AuthoredGeometry+Dink.Art.Context+Dink.Movement.Goto+Dink.Movement.PlayerBlockers'
```

Use a fresh `Saved/Shop` directory. Check its log before running a different capture. Pass `--before PATH` to the checker to compare all 21 walk masks and player polygons against an earlier run of the same route.

```sh
qa=Scripts/PhotorealQA
bash "$qa/run_capture.sh" "$PWD/$qa/shop_shelves.txt" -ForceRes
python3 -I "$qa/check_shop_shelves.py" Saved/Shop Saved/PhotorealPass/lighting/tools/capture.log
python3 Scripts/check_player_blockers.py Saved/Shop
```
